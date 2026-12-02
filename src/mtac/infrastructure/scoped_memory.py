"""Scoped memory store (WP-P04-05; blueprint §5, §8; INT-10, MAC-008; MEM-01; SEC-14; ADV-09). Not to be
confused with `memory_store.py`, the in-memory StorePort used by tests.

SQLite schema v5, behind `MemoryStorePort`, in the trusted store's own transactions. The domain rules live in
`mtac.domain.memory`. This layer applies them to every read and write, and adds:

- **Project isolation in SQL:** every query filters to one project plus the shared ORGANIZATION scope, before any
  visibility rule runs. There is no API that reads across projects.
- **Integrity:** each row's content hash is recomputed on read. A row changed outside MTAC is refused, not
  returned.
- **Deletion:** removes the row and its index entry, with secure delete on, and writes a tombstone (hash, scope,
  reason, actor, time). The text is not kept. A hold blocks deletion; the hold is the only mutable column.
- **Search:** one quoted FTS5 phrase (trigram, so Thai works), length 3–200, limit 1–100. The rules above apply to
  every hit.

Each public method can run inside a caller's transaction (`tx=`), so the facade can commit a memory change with
its receipt and events atomically.
"""
import sqlite3
from datetime import datetime, timezone

from mtac.domain.common import ActorKind, DataClass, DomainError, check_aware, check_id, check_ref
from mtac.domain.lessons import check_lesson_record
from mtac.domain.memory import (DeletionReason, MemoryRecord, Reader, Scope, check_delete, check_write, visible)
from mtac.ports.messages import ContractError

MAX_QUERY = 200
MAX_RESULTS = 100
_COLS = ('id, scope, project_id, text, data_class, author_kind, author_id, created_at, expires_at, run_id, '
         'consent_ref, approval_ref, source_ref, content_hash, hold_ref')


def _ts(dt):
    return None if dt is None else dt.astimezone(timezone.utc).isoformat()


def _dt(text):
    return None if text is None else datetime.fromisoformat(text)


def _contract(fn):
    def wrapped(*a, **kw):
        try:
            return fn(*a, **kw)
        except DomainError as exc:
            raise ContractError(exc.reason, exc.subject) from None
    wrapped.__name__, wrapped.__doc__ = fn.__name__, fn.__doc__
    return wrapped


class SQLiteMemoryStore:
    """`store` is the trusted SQLiteStore (schema v5)."""

    def __init__(self, store):
        self._store = store

    def _tx(self, tx, write):
        if tx is not None:
            return _Given(tx)
        return self._store.transaction() if write else self._store.read()

    # --- writes ------------------------------------------------------------------------------------------------------
    @_contract
    def put(self, record, *, actor_kind, actor_id, project_id, run_id=None, tx=None):
        """Store a new, immutable record after the write rules (`check_write`) pass."""
        check_write(record, actor_kind=actor_kind, actor_id=actor_id, project_id=project_id, run_id=run_id)
        with self._tx(tx, True) as w:
            if not w.project_exists(project_id):
                raise ContractError('unknown_project', 'project_id')
            self._insert(w, record)
        return record

    @_contract
    def put_lesson(self, record, *, candidate, promotion, tx):
        """Write a promoted lesson (WP-P04-06), only inside the lesson store's promotion transaction. The record must
        be exactly the promoted candidate (`check_lesson_record`); a database trigger checks the same link."""
        check_lesson_record(record, candidate, promotion)
        with self._tx(tx, True) as w:
            self._insert(w, record)
        return record

    @staticmethod
    def _insert(w, record):
        try:
            w._c.execute('INSERT INTO memory_record (%s) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)' % _COLS, (
                record.id, record.scope.value, record.project_id, record.text, record.data_class.value,
                record.author_kind.value, record.author_id, _ts(record.created_at), _ts(record.expires_at),
                record.run_id, record.consent_ref, record.approval_ref, record.source_ref, record.content_hash))
        except sqlite3.IntegrityError as exc:
            if 'UNIQUE' in str(exc) or 'PRIMARY KEY' in str(exc):
                raise ContractError('duplicate_record', 'id') from None
            raise ContractError('integrity:' + str(exc).split(':')[0].strip().replace(' ', '_')[:60],
                                'row') from None
        w._c.execute('INSERT INTO memory_fts(body, record_id) VALUES (?,?)', (record.text, record.id))

    @_contract
    def set_hold(self, project_id, record_id, hold_ref, *, actor_kind, tx=None):
        """The owner places (`hold_ref`) or lifts (`None`) a hold on a record of this project (or ORGANIZATION)."""
        if actor_kind is not ActorKind.OWNER:
            raise ContractError('owner_required', 'memory.hold')
        if hold_ref is not None:
            check_ref(hold_ref, 'hold_ref')
        with self._tx(tx, True) as w:
            row = self._row(w, project_id, record_id)
            if row is None:
                raise ContractError('unknown_record', 'record_id')
            w._c.execute('UPDATE memory_record SET hold_ref=? WHERE id=?', (hold_ref, record_id))

    @_contract
    def delete(self, project_id, record_id, *, actor_kind, actor_id, reason, now, tx=None):
        """Delete one record of this project (or ORGANIZATION). Returns the tombstone (record_id, content_hash)."""
        check_ref(actor_id, 'actor_id')
        with self._tx(tx, True) as w:
            row = self._row(w, project_id, record_id)
            if row is None:
                raise ContractError('unknown_record', 'record_id')
            rec = self._record(row)
            check_delete(rec, actor_kind=actor_kind, reason=reason, now=now, hold_ref=row[14])
            self._remove(w, rec, reason, actor_id, now)
        return rec.id, rec.content_hash

    @_contract
    def sweep(self, now, *, actor_id, tx=None):
        """Retention: the trusted core deletes every expired record that is not on hold. Returns the tombstones."""
        check_aware(now, 'now')
        out = []
        with self._tx(tx, True) as w:
            rows = w._c.execute('SELECT %s FROM memory_record WHERE expires_at IS NOT NULL AND hold_ref IS NULL '
                                'ORDER BY id' % _COLS).fetchall()
            for row in rows:
                rec = self._record(row)
                if rec.expired(now):
                    check_delete(rec, actor_kind=ActorKind.SYSTEM, reason=DeletionReason.RETENTION_EXPIRED, now=now)
                    self._remove(w, rec, DeletionReason.RETENTION_EXPIRED, actor_id, now)
                    out.append((rec.id, rec.content_hash))
        return tuple(out)

    @staticmethod
    def _remove(w, rec, reason, actor_id, now):
        w._c.execute('DELETE FROM memory_fts WHERE record_id=?', (rec.id,))
        w._c.execute('DELETE FROM memory_record WHERE id=?', (rec.id,))
        w._c.execute('INSERT INTO memory_deletion VALUES (?,?,?,?,?,?,?)',
                     (rec.id, rec.project_id, rec.scope.value, rec.content_hash, reason.value, actor_id, _ts(now)))

    # --- reads -------------------------------------------------------------------------------------------------------
    @_contract
    def get(self, project_id, record_id, *, reader, now, run_id=None, tx=None):
        """One record, if the reader may see it now in this project; otherwise None (existence is not revealed)."""
        with self._tx(tx, False) as r:
            row = self._row(r, project_id, record_id)
        if row is None:
            return None
        rec = self._record(row)
        return rec if visible(rec, reader=reader, project_id=project_id, now=now, run_id=run_id) else None

    @_contract
    def search(self, project_id, *, reader, now, run_id=None, scopes=None, text=None, limit=20, tx=None):
        """Visible records of this project (and ORGANIZATION), optionally by scope and one text phrase."""
        check_id(project_id, 'project_id')
        if scopes is not None and (not isinstance(scopes, tuple) or not scopes or
                                   not all(isinstance(s, Scope) for s in scopes)):
            raise ContractError('invalid_scopes', 'scopes')
        if type(limit) is not int or not 0 < limit <= MAX_RESULTS:
            raise ContractError('invalid_limit', 'limit')
        sql = 'SELECT %s FROM memory_record m WHERE (m.project_id=? OR m.scope=\'ORGANIZATION\')' % _COLS
        args = [project_id]
        if text is not None:
            if not isinstance(text, str) or not 3 <= len(text.strip()) <= MAX_QUERY:
                raise ContractError('invalid_query', 'text')
            sql += ' AND m.id IN (SELECT record_id FROM memory_fts WHERE memory_fts MATCH ?)'
            args.append('"' + text.strip().replace('"', '""') + '"')
        with self._tx(tx, False) as r:
            rows = r._c.execute(sql + ' ORDER BY m.created_at, m.id', args).fetchall()
        out = []
        for row in rows:
            rec = self._record(row)
            if scopes is not None and rec.scope not in scopes:
                continue
            if visible(rec, reader=reader, project_id=project_id, now=now, run_id=run_id):
                out.append(rec)
                if len(out) == limit:
                    break
        return tuple(out)

    @_contract
    def hold(self, project_id, record_id, tx=None):
        with self._tx(tx, False) as r:
            row = self._row(r, project_id, record_id)
        if row is None:
            raise ContractError('unknown_record', 'record_id')
        return row[14]

    @_contract
    def deletions(self, project_id, tx=None):
        """Tombstones of this project's records (ORGANIZATION ones are listed under no project: use None)."""
        with self._tx(tx, False) as r:
            if project_id is None:
                rows = r._c.execute('SELECT * FROM memory_deletion WHERE project_id IS NULL ORDER BY record_id')
            else:
                rows = r._c.execute('SELECT * FROM memory_deletion WHERE project_id=? ORDER BY record_id',
                                    (check_id(project_id, 'project_id'),))
            return tuple(tuple(x) for x in rows.fetchall())

    # --- helpers -----------------------------------------------------------------------------------------------------
    @staticmethod
    def _row(r, project_id, record_id):
        return r._c.execute('SELECT %s FROM memory_record WHERE id=? AND (project_id=? OR scope=\'ORGANIZATION\')'
                            % _COLS, (check_id(record_id, 'record_id'),
                                      check_id(project_id, 'project_id'))).fetchone()

    @staticmethod
    def _record(row):
        rec = MemoryRecord(row[0], Scope(row[1]), row[2], row[3], DataClass(row[4]), ActorKind(row[5]), row[6],
                           _dt(row[7]), _dt(row[8]), row[9], row[10], row[11], row[12])
        if rec.content_hash != row[13]:
            raise ContractError('memory_hash_mismatch', 'record')
        return rec


class _Given:
    """Use the caller's open transaction as a context manager without committing or rolling it back."""

    def __init__(self, tx):
        self._tx = tx

    def __enter__(self):
        return self._tx

    def __exit__(self, *exc):
        return False
