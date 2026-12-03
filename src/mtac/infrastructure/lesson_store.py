"""Lesson store (WP-P04-06; blueprint §5 lessons and poisoning defense; INT-11; MEM-02; SEC-15).

SQLite schema v7, behind `LessonStorePort`, in the trusted store's own transactions. The rules live in
`mtac.domain.lessons`; this layer applies them and keeps the provenance chain.

- **Candidates, events and promotions are write-once.** A candidate's state is its latest event.
- **Proposal** screens the text (`initial_state`): a flagged candidate is stored QUARANTINED, with the first
  screening reason, in the same transaction.
- **Promotion** runs in one transaction: the promotion row, the PROMOTED event and the LESSONS memory record
  (`SQLiteMemoryStore.put_lesson`). If the text fails the screen at promotion time, the candidate is quarantined
  instead, that is committed, and the promotion is refused (`malicious_content`).
- **Database triggers** back the rules: no promotion of a quarantined, rejected or already promoted candidate, or of
  a candidate whose content hash differs; no LESSONS memory record without a matching promotion.
- **Integrity:** a candidate's content hash is re-checked on read.
- **Project isolation:** every query names its project.
"""
from datetime import datetime, timezone

from mtac.domain.common import ActorKind, DataClass, DomainError, check_id
from mtac.domain.lessons import (Evidence, EvidenceKind, LessonCandidate, LessonEvent, LessonPromotion, LessonState,
                                 check_change, check_proposer, initial_state, promote, screen)
from mtac.infrastructure import txn
from mtac.ports.messages import ContractError, RecordedRefusal


def _ts(dt):
    return dt.astimezone(timezone.utc).isoformat()


def _dt(text):
    return datetime.fromisoformat(text)


def _contract(fn):
    def wrapped(*a, **kw):
        try:
            return fn(*a, **kw)
        except ContractError:
            raise                                     # kept as raised (a RecordedRefusal stays one)
        except DomainError as exc:
            raise ContractError(exc.reason, exc.subject) from None
    wrapped.__name__, wrapped.__doc__ = fn.__name__, fn.__doc__
    return wrapped


class SQLiteLessonStore:
    """`store` is the trusted SQLiteStore (schema v7); `memory` the SQLiteMemoryStore on the same store."""

    def __init__(self, store, memory):
        self._store, self._memory = store, memory

    # --- writes ------------------------------------------------------------------------------------------------------
    @_contract
    def propose(self, candidate, *, actor_kind, actor_id, project_id, tx=None):
        """Store a candidate and its first event: PROPOSED, or QUARANTINED when the screen finds anything."""
        check_proposer(candidate, actor_kind=actor_kind, actor_id=actor_id, project_id=project_id)
        state, reason = initial_state(candidate)
        event = LessonEvent(candidate.project_id, candidate.id, 1, state, actor_kind, actor_id, candidate.proposed_at,
                            reason=reason)
        with txn.scope(self._store, tx, True) as tx:
            if not tx.project_exists(candidate.project_id):
                raise ContractError('unknown_project', 'project_id')
            if self._row(tx, candidate.project_id, candidate.id) is not None:
                raise ContractError('duplicate_candidate', 'id')
            tx._c.execute('INSERT INTO lesson_candidate VALUES (?,?,?,?,?,?,?,?,?)', (
                candidate.project_id, candidate.id, candidate.text, candidate.data_class.value,
                candidate.origin_kind.value, candidate.origin_id, candidate.origin_ref, _ts(candidate.proposed_at),
                candidate.content_hash))
            self._event(tx, event)
        return event

    @_contract
    def promote(self, project_id, candidate_id, *, actor_kind, actor_id, evidence, memory_id, now, support=None,
                knowledge_trusted=False, flagged=False, tx=None):
        """Promote a PROPOSED candidate with evidence. Returns (memory record, promotion)."""
        refused = None
        with txn.scope(self._store, tx, True) as tx:
            cand, events = self._load(tx, project_id, candidate_id)
            try:
                record, promotion = promote(cand, events[-1].state, actor_kind=actor_kind, actor_id=actor_id,
                                            evidence=evidence, memory_id=memory_id, now=now, support=support,
                                            knowledge_trusted=knowledge_trusted, flagged=flagged)
            except DomainError as exc:
                if exc.reason != 'malicious_content':
                    raise
                self._event(tx, LessonEvent(project_id, candidate_id, len(events) + 1, LessonState.QUARANTINED,
                                            actor_kind, actor_id, now, reason=screen(cand.text)[0]))
                refused = exc
            else:
                tx._c.execute('INSERT INTO lesson_promotion VALUES (?,?,?,?,?,?,?,?,?)', (
                    project_id, candidate_id, memory_id, promotion.candidate_hash, evidence.kind.value, evidence.ref,
                    actor_kind.value, actor_id, _ts(now)))
                self._event(tx, LessonEvent(project_id, candidate_id, len(events) + 1, LessonState.PROMOTED,
                                            actor_kind, actor_id, now, evidence=evidence))
                self._memory.put_lesson(record, candidate=cand, promotion=promotion, tx=tx)
        if refused is not None:                     # the quarantine is kept (committed); the promotion is not
            raise RecordedRefusal(refused.reason, refused.subject)
        return record, promotion

    @_contract
    def quarantine(self, project_id, candidate_id, *, actor_kind, actor_id, reason, now, tx=None):
        return self._change(project_id, candidate_id, LessonState.QUARANTINED, actor_kind, actor_id, reason, now,
                            tx)

    @_contract
    def reject(self, project_id, candidate_id, *, actor_kind, actor_id, reason, now, tx=None):
        return self._change(project_id, candidate_id, LessonState.REJECTED, actor_kind, actor_id, reason, now, tx)

    def _change(self, project_id, candidate_id, to, actor_kind, actor_id, reason, now, tx):
        with txn.scope(self._store, tx, True) as tx:
            _, events = self._load(tx, project_id, candidate_id)
            check_change(events[-1].state, to, actor_kind=actor_kind)
            event = LessonEvent(project_id, candidate_id, len(events) + 1, to, actor_kind, actor_id, now, reason=reason)
            self._event(tx, event)
        return event

    # --- reads -------------------------------------------------------------------------------------------------------
    @_contract
    def candidate(self, project_id, candidate_id, *, tx=None):
        with txn.scope(self._store, tx, False) as r:
            row = self._row(r, project_id, candidate_id)
        return None if row is None else self._candidate(row)

    @_contract
    def events(self, project_id, candidate_id, *, tx=None):
        with txn.scope(self._store, tx, False) as r:
            return self._events(r, project_id, candidate_id)

    @_contract
    def state(self, project_id, candidate_id, *, tx=None):
        events = self.events(project_id, candidate_id, tx=tx)
        if not events:
            raise ContractError('unknown_candidate', 'candidate_id')
        return events[-1].state

    @_contract
    def provenance(self, project_id, memory_record_id, *, tx=None):
        """The chain behind a LESSONS record: (candidate, events, promotion), or None."""
        with txn.scope(self._store, tx, False) as r:
            row = r._c.execute('SELECT * FROM lesson_promotion WHERE project_id=? AND memory_record_id=?',
                               (check_id(project_id, 'project_id'),
                                check_id(memory_record_id, 'memory_record_id'))).fetchone()
            if row is None:
                return None
            cand, events = self._load(r, project_id, row[1])
        promotion = LessonPromotion(row[0], row[1], row[2], row[3], Evidence(EvidenceKind(row[4]), row[5]),
                                    ActorKind(row[6]), row[7], _dt(row[8]))
        return cand, events, promotion

    # --- helpers -----------------------------------------------------------------------------------------------------
    @staticmethod
    def _row(c, project_id, candidate_id):
        return c._c.execute('SELECT * FROM lesson_candidate WHERE project_id=? AND id=?',
                            (check_id(project_id, 'project_id'), check_id(candidate_id, 'candidate_id'))).fetchone()

    @staticmethod
    def _candidate(row):
        cand = LessonCandidate(row[0], row[1], row[2], DataClass(row[3]), ActorKind(row[4]), row[5], row[6],
                               _dt(row[7]))
        if cand.content_hash != row[8]:
            raise ContractError('candidate_hash_mismatch', 'lesson')
        return cand

    def _load(self, c, project_id, candidate_id):
        row = self._row(c, project_id, candidate_id)
        if row is None:
            raise ContractError('unknown_candidate', 'candidate_id')
        return self._candidate(row), self._events(c, project_id, candidate_id)

    @staticmethod
    def _events(c, project_id, candidate_id):
        rows = c._c.execute('SELECT * FROM lesson_event WHERE project_id=? AND candidate_id=? ORDER BY seq',
                            (check_id(project_id, 'project_id'), check_id(candidate_id, 'candidate_id'))).fetchall()
        return tuple(LessonEvent(p, cid, seq, LessonState(st), ActorKind(ak), aid, _dt(at), reason=reason,
                                 evidence=Evidence(EvidenceKind(ek), er) if ek else None)
                     for p, cid, seq, st, ak, aid, at, reason, ek, er in rows)

    @staticmethod
    def _event(tx, e):
        tx._c.execute('INSERT INTO lesson_event VALUES (?,?,?,?,?,?,?,?,?,?)', (
            e.project_id, e.candidate_id, e.seq, e.state.value, e.actor_kind.value, e.actor_id, _ts(e.at), e.reason,
            e.evidence.kind.value if e.evidence else None, e.evidence.ref if e.evidence else None))
