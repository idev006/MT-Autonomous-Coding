"""WP-P04-05 scoped memory (INT-10, MAC-008; MEM-01 project isolation and expiry; SEC-14; ADV-09 cross-project
access → deny).

Covers:
- the six scopes and their write and read rules (domain);
- the SQLite store (schema v5): project isolation in every read, with a cross-project leak count of 0 over a
  seeded mix; expiry and retention sweep; holds; deletion that leaves no text in the database file; tamper
  detection;
- the agent path through MemoryService (bound to one project and run);
- the facade topics with role authorization.

Temporary databases only; synthetic data."""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mtac.domain.common import ActorKind as AK, DataClass as DC, DomainError                # noqa: E402
from mtac.domain import memory as m                                                          # noqa: E402
from mtac.domain.memory import DeletionReason as DR, MemoryRecord, Reader, Scope as S        # noqa: E402

WINDOWS = os.name == 'nt'
NOW = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
DAY = timedelta(days=1)
MARKER = 'NIGHTJAR-ERASE-ME-7731'                       # synthetic text that must vanish on deletion


def rec(rid='m-1', scope=S.PROJECT_SSOT, project='alpha', text='Use SQLite WAL with synchronous FULL', data=DC.INTERNAL,
        kind=AK.SYSTEM, author='core.memory', created=NOW, expires='auto', run=None, **kw):
    defaults = {S.ORGANIZATION: {'approval_ref': 'MAC-APP-001'}, S.PROJECT_SSOT: {'approval_ref': 'MAC-APP-002'},
                S.OWNER_PREFERENCES: {'consent_ref': 'consent-1'}, S.RESEARCH: {'source_ref': 'src-1'}}
    args = dict(defaults.get(scope, {}))
    args.update(kw)
    if expires == 'auto':
        expires = None if m.RETENTION[scope] is None else created + m.RETENTION[scope]
    if scope is S.EXECUTION and run is None:
        run = 'run-1'
    return MemoryRecord(rid, scope, None if scope is S.ORGANIZATION else project, text, data, kind, author, created,
                        expires, run_id=run, **args)


def dreason(test, fn, *a, **kw):
    with test.assertRaises(DomainError) as cm:
        fn(*a, **kw)
    return cm.exception.reason


class RecordRuleTests(unittest.TestCase):                                         # §5 six scopes
    def test_six_scopes_and_their_retention(self):
        self.assertEqual([s.value for s in S], ['ORGANIZATION', 'OWNER_PREFERENCES', 'PROJECT_SSOT', 'EXECUTION',
                                                'RESEARCH', 'LESSONS'])
        self.assertEqual(m.RETENTION[S.EXECUTION], timedelta(days=30))
        for s in (S.RESEARCH, S.LESSONS, S.OWNER_PREFERENCES):
            self.assertEqual(m.RETENTION[s], timedelta(days=365))
        self.assertIsNone(m.RETENTION[S.PROJECT_SSOT])
        self.assertIsNone(m.RETENTION[S.ORGANIZATION])
        self.assertEqual(m.SHARED_SCOPES, (S.ORGANIZATION,))
        from mtac.infrastructure.research_store import SCOPES
        self.assertEqual(SCOPES, tuple(s.value for s in S))                      # one definition

    def test_record_shape_rules(self):
        self.assertEqual(dreason(self, MemoryRecord, 'm', S.ORGANIZATION, 'alpha', 't', DC.PUBLIC, AK.OWNER, 'o',
                                 NOW, approval_ref='a'), 'organization_scope_has_no_project')
        self.assertEqual(dreason(self, rec, scope=S.PROJECT_SSOT, project=None), 'project_required')
        self.assertEqual(dreason(self, rec, scope=S.EXECUTION, expires=None), 'expiry_required')
        self.assertEqual(dreason(self, rec, scope=S.EXECUTION, expires=NOW + timedelta(days=31)),
                         'retention_exceeded')
        self.assertEqual(dreason(self, rec, expires=NOW), 'expires_before_created')
        self.assertEqual(dreason(self, rec, scope=S.OWNER_PREFERENCES, consent_ref=None), 'consent_required')
        self.assertEqual(dreason(self, rec, scope=S.ORGANIZATION, approval_ref=None), 'approval_required')
        self.assertEqual(dreason(self, rec, scope=S.PROJECT_SSOT, approval_ref=None), 'approval_required')
        self.assertEqual(dreason(self, rec, scope=S.RESEARCH, source_ref=None), 'source_required')
        self.assertEqual(dreason(self, rec, scope=S.PROJECT_SSOT, run='run-1'), 'run_scope_mismatch')
        self.assertEqual(dreason(self, MemoryRecord, 'm', S.EXECUTION, 'alpha', 't', DC.PUBLIC, AK.SYSTEM, 's', NOW,
                                 NOW + DAY), 'run_scope_mismatch')
        self.assertEqual(dreason(self, rec, created=datetime(2026, 12, 2)), 'naive_or_missing_time')
        self.assertEqual(dreason(self, rec, text='x' * (m.MAX_TEXT + 1)), 'invalid_text')
        self.assertTrue(rec().trusted)
        self.assertFalse(rec(scope=S.EXECUTION, kind=AK.AGENT, author='agent-1').trusted)
        self.assertNotEqual(rec().content_hash, rec(text='other').content_hash)


class WriteRuleTests(unittest.TestCase):
    ALLOWED = {(S.ORGANIZATION, AK.OWNER), (S.OWNER_PREFERENCES, AK.OWNER), (S.PROJECT_SSOT, AK.SYSTEM),
               (S.EXECUTION, AK.SYSTEM), (S.EXECUTION, AK.AGENT), (S.RESEARCH, AK.SYSTEM)}

    def test_write_matrix(self):
        """Every scope × actor pair: only the six allowed pairs pass; LESSONS has no writer here."""
        checked = 0
        for scope in S:
            for kind in AK:
                r = rec(scope=scope, kind=kind, author='who')
                with self.subTest(scope=scope, kind=kind):
                    if (scope, kind) in self.ALLOWED:
                        m.check_write(r, actor_kind=kind, actor_id='who', project_id='alpha', run_id='run-1')
                    else:
                        self.assertEqual(dreason(self, m.check_write, r, actor_kind=kind, actor_id='who',
                                                 project_id='alpha', run_id='run-1'),
                                         'lessons_require_promotion' if scope is S.LESSONS else 'scope_write_denied')
                checked += 1
        self.assertEqual(checked, 18)

    def test_agent_writes_only_its_own_run_with_internal_data(self):
        note = rec(scope=S.EXECUTION, kind=AK.AGENT, author='agent-1', run='run-1')
        kw = dict(actor_kind=AK.AGENT, actor_id='agent-1', project_id='alpha')
        self.assertIs(m.check_write(note, run_id='run-1', **kw), note)
        self.assertEqual(dreason(self, m.check_write, note, run_id='run-2', **kw), 'other_run_denied')
        self.assertEqual(dreason(self, m.check_write, note, run_id=None, **kw), 'invalid_id')
        self.assertEqual(dreason(self, m.check_write, replace(note, data_class=DC.CONFIDENTIAL), run_id='run-1', **kw),
                         'agent_data_class_denied')
        self.assertEqual(dreason(self, m.check_write, note, run_id='run-1', actor_kind=AK.AGENT, actor_id='agent-2',
                                 project_id='alpha'), 'author_mismatch')
        self.assertEqual(dreason(self, m.check_write, note, run_id='run-1', actor_kind=AK.AGENT, actor_id='agent-1',
                                 project_id='beta'), 'cross_project_denied')                 # ADV-09

    def test_author_must_be_the_writer(self):
        self.assertEqual(dreason(self, m.check_write, rec(kind=AK.OWNER, author='o', scope=S.ORGANIZATION),
                                 actor_kind=AK.OWNER, actor_id='someone-else', project_id='alpha'), 'author_mismatch')
        self.assertEqual(dreason(self, m.check_write, rec(), actor_kind='SYSTEM', actor_id='core.memory',
                                 project_id='alpha'), 'invalid_actor')


class ReadRuleTests(unittest.TestCase):
    def test_visibility(self):
        v = m.visible
        r = rec()
        self.assertTrue(v(r, reader=Reader.TRUSTED, project_id='alpha', now=NOW))
        self.assertFalse(v(r, reader=Reader.TRUSTED, project_id='beta', now=NOW))            # project isolation
        org = rec('m-org', scope=S.ORGANIZATION, kind=AK.OWNER, author='owner')
        self.assertTrue(v(org, reader=Reader.AGENT, project_id='beta', now=NOW, run_id='run-9'))   # shared scope
        conf = rec(data=DC.CONFIDENTIAL)
        self.assertTrue(v(conf, reader=Reader.TRUSTED, project_id='alpha', now=NOW))
        self.assertFalse(v(conf, reader=Reader.AGENT, project_id='alpha', now=NOW, run_id='run-1'))
        note = rec(scope=S.EXECUTION, run='run-1')
        self.assertTrue(v(note, reader=Reader.AGENT, project_id='alpha', now=NOW, run_id='run-1'))
        self.assertFalse(v(note, reader=Reader.AGENT, project_id='alpha', now=NOW, run_id='run-2'))
        self.assertFalse(v(note, reader=Reader.AGENT, project_id='alpha', now=NOW))
        self.assertTrue(v(note, reader=Reader.TRUSTED, project_id='alpha', now=NOW))
        self.assertFalse(v(note, reader=Reader.TRUSTED, project_id='alpha', now=note.expires_at))   # expiry
        self.assertTrue(v(note, reader=Reader.TRUSTED, project_id='alpha', now=note.expires_at - timedelta(seconds=1)))
        self.assertEqual(dreason(self, v, r, reader='AGENT', project_id='alpha', now=NOW), 'invalid_reader')

    def test_deletion_rules(self):
        note = rec(scope=S.EXECUTION)
        later = note.expires_at
        self.assertTrue(m.check_delete(note, actor_kind=AK.OWNER, reason=DR.OWNER_REQUEST, now=NOW))
        self.assertEqual(dreason(self, m.check_delete, note, actor_kind=AK.AGENT, reason=DR.OWNER_REQUEST, now=NOW),
                         'owner_required')
        self.assertEqual(dreason(self, m.check_delete, note, actor_kind=AK.OWNER, reason=DR.OWNER_REQUEST, now=NOW,
                                 hold_ref='legal-1'), 'record_on_hold')
        self.assertEqual(dreason(self, m.check_delete, note, actor_kind=AK.SYSTEM, reason=DR.RETENTION_EXPIRED,
                                 now=NOW), 'not_expired')
        self.assertTrue(m.check_delete(note, actor_kind=AK.SYSTEM, reason=DR.RETENTION_EXPIRED, now=later))
        self.assertEqual(dreason(self, m.check_delete, note, actor_kind=AK.OWNER, reason=DR.RETENTION_EXPIRED,
                                 now=later), 'system_required')
        self.assertEqual(dreason(self, m.check_delete, note, actor_kind=AK.SYSTEM, reason=DR.RETENTION_EXPIRED,
                                 now=later, hold_ref='legal-1'), 'record_on_hold')


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class StoreBase(unittest.TestCase):
    def setUp(self):
        from mtac.infrastructure import sqlite_store as ss
        from mtac.infrastructure.scoped_memory import SQLiteMemoryStore
        from mtac.ports.messages import ContractError
        self.ContractError = ContractError
        self.dir = Path(tempfile.mkdtemp(prefix='mtac memory ทดสอบ '))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = self.dir / 'state.sqlite3'
        self.db = ss.SQLiteStore(self.path)
        self.addCleanup(self.db.close)
        for p in ('alpha', 'beta'):
            self.db.register_project(p)
        self.ms = SQLiteMemoryStore(self.db)

    def put(self, r, kind=None, author=None, project=None, run=None):
        return self.ms.put(r, actor_kind=kind or r.author_kind, actor_id=author or r.author_id,
                           project_id=project or r.project_id or 'alpha', run_id=run or r.run_id)

    def creason(self, fn, *a, **kw):
        with self.assertRaises(self.ContractError) as cm:
            fn(*a, **kw)
        return cm.exception.reason

    def raw(self):
        c = sqlite3.connect(str(self.path), isolation_level=None)       # autocommit: no lingering lock
        self.addCleanup(c.close)
        return c


class StoreTests(StoreBase):                                                      # MEM-01
    def test_round_trip_port_and_immutability(self):
        from mtac.ports.scoped_memory import MemoryStorePort
        self.assertIsInstance(self.ms, MemoryStorePort)
        r = self.put(rec())
        self.assertEqual(self.ms.get('alpha', 'm-1', reader=Reader.TRUSTED, now=NOW), r)
        self.assertEqual(self.creason(self.put, rec()), 'duplicate_record')
        c = self.raw()
        with self.assertRaises(sqlite3.DatabaseError):
            c.execute("UPDATE memory_record SET text='changed' WHERE id='m-1'")
        with self.assertRaises(sqlite3.DatabaseError):
            c.execute("UPDATE memory_record SET scope='RESEARCH' WHERE id='m-1'")
        self.ms.set_hold('alpha', 'm-1', 'legal-1', actor_kind=AK.OWNER)         # the hold is the only mutable column
        self.assertEqual(self.ms.hold('alpha', 'm-1'), 'legal-1')
        self.assertEqual(self.creason(self.ms.set_hold, 'alpha', 'm-1', None, actor_kind=AK.SYSTEM),
                         'owner_required')
        self.assertEqual(self.creason(self.ms.set_hold, 'beta', 'm-1', None, actor_kind=AK.OWNER), 'unknown_record')
        self.assertEqual(self.creason(self.put, rec('m-9', project='gamma'), project='gamma'), 'unknown_project')

    def test_database_checks_back_the_domain_rules(self):
        c = self.raw()
        base = "INSERT INTO memory_record (id, project_id, scope, text, data_class, author_kind, author_id, " \
               "created_at, run_id, approval_ref, consent_ref, content_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)"
        h = 'a' * 64
        for row in (('x1', 'alpha', 'PROJECT_SSOT', 't', 'INTERNAL', 'AGENT', 'a', 'n', None, 'apr', None, h),
                    ('x2', None, 'PROJECT_SSOT', 't', 'INTERNAL', 'SYSTEM', 's', 'n', None, 'apr', None, h),
                    ('x3', 'alpha', 'ORGANIZATION', 't', 'INTERNAL', 'OWNER', 'o', 'n', None, 'apr', None, h),
                    ('x4', 'alpha', 'OWNER_PREFERENCES', 't', 'INTERNAL', 'OWNER', 'o', 'n', None, None, None, h),
                    ('x5', 'alpha', 'PROJECT_SSOT', 't', 'INTERNAL', 'SYSTEM', 's', 'n', None, None, None, h),
                    ('x6', 'alpha', 'EXECUTION', 't', 'INTERNAL', 'SYSTEM', 's', 'n', None, None, None, h),
                    ('x7', 'alpha', 'EXECUTION', 't', 'CONFIDENTIAL', 'AGENT', 'a', 'n', 'run-1', None, None, h)):
            with self.subTest(row[0]):
                with self.assertRaises(sqlite3.IntegrityError):
                    c.execute(base, row)

    def test_cross_project_leak_is_zero(self):
        """ADV-09: a seeded mix of 5 scopes × 2 projects × 2 data classes; every read from each project, by each
        reader and run, returns only that project's records plus ORGANIZATION. Leaks counted, expected 0."""
        n = 0
        for p in ('alpha', 'beta'):
            for scope in (S.PROJECT_SSOT, S.EXECUTION, S.RESEARCH, S.OWNER_PREFERENCES):
                for data in (DC.INTERNAL, DC.CONFIDENTIAL):
                    n += 1
                    kind = AK.OWNER if scope is S.OWNER_PREFERENCES else AK.SYSTEM
                    self.put(rec('m-%d' % n, scope=scope, project=p, data=data, kind=kind, author='w',
                                 text='%s secret of %s number %d' % (scope.value.lower(), p, n)))
        self.put(rec('m-org', scope=S.ORGANIZATION, kind=AK.OWNER, author='owner', text='org standard: use WAL'))
        reads, leaks = 0, 0
        for p in ('alpha', 'beta'):
            other = 'beta' if p == 'alpha' else 'alpha'
            for reader, run in ((Reader.TRUSTED, None), (Reader.AGENT, 'run-1'), (Reader.AGENT, 'run-2')):
                for text in (None, 'secret', other, 'number'):
                    got = self.ms.search(p, reader=reader, now=NOW, run_id=run, text=text, limit=100)
                    reads += 1
                    leaks += sum(1 for r in got if r.project_id not in (p, None))
                    leaks += sum(1 for r in got if other in r.text)
                for i in range(1, n + 1):
                    r = self.ms.get(p, 'm-%d' % i, reader=reader, now=NOW, run_id=run)
                    reads += 1
                    leaks += r is not None and r.project_id != p
        self.assertEqual(leaks, 0)
        self.assertEqual(reads, 2 * 3 * (4 + n))
        alpha = self.ms.search('alpha', reader=Reader.TRUSTED, now=NOW, limit=100)
        self.assertEqual(len(alpha), 9)                                       # 8 own + 1 organization
        agent = self.ms.search('alpha', reader=Reader.AGENT, now=NOW, run_id='run-1', limit=100)
        self.assertEqual({r.data_class for r in agent}, {DC.INTERNAL})
        self.assertEqual(len(agent), 5)                                       # 4 INTERNAL own + organization

    def test_expiry_retention_sweep_and_hold(self):
        a = self.put(rec('m-a', scope=S.EXECUTION, expires=NOW + DAY))
        b = self.put(rec('m-b', scope=S.EXECUTION, expires=NOW + DAY))
        self.put(rec('m-c', scope=S.EXECUTION, expires=NOW + 3 * DAY))
        self.put(rec('m-ssot'))                                               # no expiry: project lifetime
        self.ms.set_hold('alpha', 'm-b', 'legal-7', actor_kind=AK.OWNER)
        later = NOW + 2 * DAY
        self.assertIsNone(self.ms.get('alpha', 'm-a', reader=Reader.TRUSTED, now=later))          # expired: hidden
        self.assertEqual(self.ms.sweep(later, actor_id='core.memory'), (('m-a', a.content_hash),))
        self.assertEqual(self.ms.hold('alpha', 'm-b'), 'legal-7')             # held: kept past expiry
        self.assertEqual(self.creason(self.ms.hold, 'alpha', 'm-a'), 'unknown_record')
        self.assertIsNone(self.ms.get('alpha', 'm-b', reader=Reader.TRUSTED, now=later))          # but still hidden
        self.ms.set_hold('alpha', 'm-b', None, actor_kind=AK.OWNER)
        self.assertEqual(self.ms.sweep(later, actor_id='core.memory'), (('m-b', b.content_hash),))
        self.assertEqual(self.ms.sweep(later, actor_id='core.memory'), ())
        self.assertEqual([d[0] for d in self.ms.deletions('alpha')], ['m-a', 'm-b'])
        self.assertEqual({d[4] for d in self.ms.deletions('alpha')}, {'RETENTION_EXPIRED'})
        self.assertIsNotNone(self.ms.get('alpha', 'm-c', reader=Reader.TRUSTED, now=later))
        self.assertIsNotNone(self.ms.get('alpha', 'm-ssot', reader=Reader.TRUSTED, now=NOW + 3650 * DAY))

    def test_deletion_leaves_no_text_in_the_database(self):
        r = self.put(rec('m-x', text='Customer note ' + MARKER + ' to forget'))
        self.put(rec('m-keep', text='kept record'))
        self.assertEqual(len(self.ms.search('alpha', reader=Reader.TRUSTED, now=NOW, text=MARKER)), 1)
        self.assertEqual(self.creason(self.ms.delete, 'alpha', 'm-x', actor_kind=AK.AGENT, actor_id='a',
                                      reason=DR.OWNER_REQUEST, now=NOW), 'owner_required')
        self.assertEqual(self.creason(self.ms.delete, 'alpha', 'm-x', actor_kind=AK.SYSTEM, actor_id='core.memory',
                                      reason=DR.RETENTION_EXPIRED, now=NOW), 'not_expired')
        self.ms.set_hold('alpha', 'm-x', 'legal-1', actor_kind=AK.OWNER)
        self.assertEqual(self.creason(self.ms.delete, 'alpha', 'm-x', actor_kind=AK.OWNER, actor_id='owner',
                                      reason=DR.OWNER_REQUEST, now=NOW), 'record_on_hold')
        self.ms.set_hold('alpha', 'm-x', None, actor_kind=AK.OWNER)
        self.assertEqual(self.creason(self.ms.delete, 'beta', 'm-x', actor_kind=AK.OWNER, actor_id='owner',
                                      reason=DR.OWNER_REQUEST, now=NOW), 'unknown_record')     # not from another project
        self.assertEqual(self.ms.delete('alpha', 'm-x', actor_kind=AK.OWNER, actor_id='owner',
                                        reason=DR.OWNER_REQUEST, now=NOW), ('m-x', r.content_hash))
        self.assertIsNone(self.ms.get('alpha', 'm-x', reader=Reader.TRUSTED, now=NOW))
        self.assertEqual(self.ms.search('alpha', reader=Reader.TRUSTED, now=NOW, text=MARKER), ())
        (tomb,) = self.ms.deletions('alpha')
        self.assertEqual(tomb[:5], ('m-x', 'alpha', 'PROJECT_SSOT', r.content_hash, 'OWNER_REQUEST'))
        c = self.raw()
        with self.assertRaises(sqlite3.DatabaseError):
            c.execute('DELETE FROM memory_deletion')
        c.close()
        self.db._conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        data = b''.join(p.read_bytes() for p in self.dir.iterdir()
                        if p.name in ('state.sqlite3', 'state.sqlite3-wal', 'state.sqlite3-shm'))
        self.assertNotIn(MARKER.encode('utf-8'), data)                        # gone from the file, WAL and index
        self.assertIn(b'kept record', data)                                   # the probe does see stored text

    def test_index_secure_delete_is_configured(self):
        """A configuration pin, not a behavioural proof: the trigram index stores 3-character fragments, which the
        file probe above cannot observe, so this checks that the FTS5 secure-delete option is set."""
        c = self.raw()
        self.assertEqual(c.execute("SELECT v FROM memory_fts_config WHERE k='secure-delete'").fetchone(), (1,))
        self.assertEqual(self.db._conn.execute('PRAGMA secure_delete').fetchone(), (1,))

    def test_tampered_row_is_refused(self):
        self.put(rec())
        c = self.raw()
        c.execute('DROP TRIGGER memory_record_immutable')
        c.execute("UPDATE memory_record SET text='Use DELETE journal mode' WHERE id='m-1'")
        self.assertEqual(self.creason(self.ms.get, 'alpha', 'm-1', reader=Reader.TRUSTED, now=NOW),
                         'memory_hash_mismatch')
        self.assertEqual(self.creason(self.ms.search, 'alpha', reader=Reader.TRUSTED, now=NOW), 'memory_hash_mismatch')

    def test_sql_filter_never_reads_another_projects_rows(self):
        """Project isolation is in SQL, not only in the visibility rule: a tampered beta row would raise if an alpha
        read ever loaded it. Alpha reads succeed; the beta read fails closed."""
        self.put(rec('m-a'))
        self.put(rec('m-b', project='beta', text='beta only'))
        c = self.raw()
        c.execute('DROP TRIGGER memory_record_immutable')
        c.execute("UPDATE memory_record SET text='tampered' WHERE id='m-b'")
        self.assertEqual([r.id for r in self.ms.search('alpha', reader=Reader.TRUSTED, now=NOW)], ['m-a'])
        self.assertIsNone(self.ms.get('alpha', 'm-b', reader=Reader.TRUSTED, now=NOW))
        self.assertEqual(self.creason(self.ms.get, 'beta', 'm-b', reader=Reader.TRUSTED, now=NOW),
                         'memory_hash_mismatch')

    def test_search_input(self):
        self.put(rec('m-th', text='มาตรฐานองค์กร: ใช้ WAL และ synchronous FULL'))
        self.put(rec('m-en', text='Prefer explicit timeouts'))
        self.assertEqual([r.id for r in self.ms.search('alpha', reader=Reader.TRUSTED, now=NOW, text='มาตรฐาน')],
                         ['m-th'])
        for inert in ('WAL OR timeouts', 'text:WAL', 'time*', 'NEAR(WAL timeouts)'):
            self.assertEqual(self.ms.search('alpha', reader=Reader.TRUSTED, now=NOW, text=inert), ())
        self.assertEqual(self.creason(self.ms.search, 'alpha', reader=Reader.TRUSTED, now=NOW, text='ab'),
                         'invalid_query')
        self.assertEqual(self.creason(self.ms.search, 'alpha', reader=Reader.TRUSTED, now=NOW, limit=101),
                         'invalid_limit')
        self.assertEqual(self.creason(self.ms.search, 'alpha', reader=Reader.TRUSTED, now=NOW, scopes=[S.RESEARCH]),
                         'invalid_scopes')
        self.assertEqual([r.id for r in self.ms.search('alpha', reader=Reader.TRUSTED, now=NOW,
                                                       scopes=(S.PROJECT_SSOT,), limit=1)], ['m-en'])


class AgentServiceTests(StoreBase):                                               # MAC-008, ADV-09
    def setUp(self):
        super().setUp()
        from mtac.core.memory_service import AgentBinding, MemoryService
        self.svc = MemoryService(self.ms, lambda: NOW)
        self.bind = AgentBinding('alpha', 'run-1', 'agent-1')
        self.AgentBinding = AgentBinding
        self.svc.system_put(rec('m-ssot', text='approved: use WAL'), 'alpha')
        self.svc.system_put(rec('m-conf', data=DC.CONFIDENTIAL, text='confidential budget'), 'alpha')
        self.svc.system_put(rec('m-beta', project='beta', text='beta design'), 'beta')
        self.svc.system_put(rec('m-run2', scope=S.EXECUTION, run='run-2', text='run two context'), 'alpha', 'run-2')

    def test_agent_reads_only_its_project_run_and_allowed_data(self):
        note = self.svc.agent_note(self.bind, 'm-note', 'tried WAL; tests pass')
        self.assertEqual((note.scope, note.run_id, note.trusted, note.data_class),
                         (S.EXECUTION, 'run-1', False, DC.INTERNAL))
        self.assertEqual(note.expires_at - note.created_at, timedelta(days=30))
        seen = {r.id for r in self.svc.agent_context(self.bind, 'alpha', limit=100)}
        self.assertEqual(seen, {'m-ssot', 'm-note'})                          # not CONFIDENTIAL, not run-2, not beta
        self.assertEqual(self.creason(self.svc.agent_context, self.bind, 'beta'), 'cross_project_denied')
        other = self.AgentBinding('alpha', 'run-2', 'agent-2')
        self.assertEqual({r.id for r in self.svc.agent_context(other, 'alpha', limit=100)}, {'m-ssot', 'm-run2'})
        self.assertEqual(self.creason(self.svc.agent_context, ('alpha', 'run-1'), 'alpha'), 'binding_required')

    def test_agent_cannot_write_trusted_scopes(self):
        for scope in (S.PROJECT_SSOT, S.RESEARCH, S.OWNER_PREFERENCES, S.ORGANIZATION, S.LESSONS):
            with self.subTest(scope):
                r = rec('m-w', scope=scope, kind=AK.AGENT, author='agent-1')
                self.assertEqual(self.creason(self.svc.agent_write, self.bind, r),
                                 'lessons_require_promotion' if scope is S.LESSONS else 'scope_write_denied')
        stolen = rec('m-w', scope=S.EXECUTION, kind=AK.AGENT, author='agent-1', run='run-2')
        self.assertEqual(self.creason(self.svc.agent_write, self.bind, stolen), 'other_run_denied')
        forged = rec('m-w', scope=S.EXECUTION, kind=AK.SYSTEM, author='core.memory', run='run-1')
        self.assertEqual(self.creason(self.svc.agent_write, self.bind, forged), 'author_mismatch')
        self.assertEqual(self.creason(self.svc.agent_note, self.bind, 'm-x', 'n', expires_in=timedelta(days=31)),
                         'invalid_expiry')
        self.assertEqual(self.creason(self.svc.agent_note, self.bind, 'm-x', 'n', expires_in=timedelta(0)),
                         'invalid_expiry')
        self.assertEqual(self.creason(self.AgentBinding, 'Alpha', 'run-1', 'a'), 'invalid_id')

    def test_sweep_through_the_service(self):
        self.svc.agent_note(self.bind, 'm-short', 'short lived', expires_in=timedelta(hours=1))
        from mtac.core.memory_service import MemoryService
        later = MemoryService(self.ms, lambda: NOW + timedelta(hours=2))
        self.assertEqual([t[0] for t in later.sweep()], ['m-short'])


class FacadeTests(StoreBase):                                                     # role authorization
    def setUp(self):
        super().setUp()
        from mtac.communication.topics import core_registry
        from mtac.core.facade import CoreFacade
        from mtac.infrastructure.scoped_memory import SQLiteMemoryStore
        from mtac.ports.messages import Caller, Command, Query, ResultStatus, Role
        self.Command, self.Query, self.RS, self.Role, self.Caller = Command, Query, ResultStatus, Role, Caller
        self.n = 0
        state = Caller('core.state', frozenset({Role.STATE_MANAGER}), frozenset({'alpha', 'beta'}))
        self.core = CoreFacade(core_registry(), self.db, lambda: NOW, self.uuid, state, lambda: 'c' * 64,
                               memory=SQLiteMemoryStore(self.db))
        self.owner = Caller('owner', frozenset({Role.APPROVER, Role.OPERATOR, Role.SCOPED_READER}),
                            frozenset({'alpha'}))
        self.reader = Caller('reader', frozenset({Role.SCOPED_READER}), frozenset({'alpha'}))
        self.agent = Caller('dev-agent', frozenset({Role.AGENT}), frozenset({'alpha'}))
        self.beta_owner = Caller('owner-b', frozenset({Role.APPROVER, Role.SCOPED_READER}), frozenset({'beta'}))
        self.rev = {'alpha': 0, 'beta': 0}

    def uuid(self):
        self.n += 1
        return '00000000-0000-4000-8000-%012d' % self.n

    def cmd(self, topic, caller, project='alpha', **payload):
        key = 'k-%d' % self.n
        payload.update({'expected_revision': self.rev[project], 'idempotency_key': key})
        res = self.core.dispatch(self.Command(topic, 1, self.uuid(), self.uuid(), caller, project, payload,
                                              self.rev[project], key))
        if res.status in (self.RS.SUCCEEDED, self.RS.ACCEPTED):
            self.rev[project] += 1
        return res

    def query(self, caller, project='alpha', **payload):
        payload.setdefault('limit', 100)
        return self.core.query(self.Query('memory.query', 1, self.uuid(), self.uuid(), caller, project, payload))

    def test_owner_writes_standards_and_preferences(self):
        r = self.cmd('memory.put', self.owner, record_id='m-org', scope='ORGANIZATION', text='Org: use WAL',
                     data_class='INTERNAL', approval_ref='MAC-APP-001')
        self.assertEqual(r.status, self.RS.SUCCEEDED)
        r = self.cmd('memory.put', self.owner, record_id='m-pref', scope='OWNER_PREFERENCES', text='Reply in Thai',
                     data_class='CONFIDENTIAL', consent_ref='consent-1', expires_at='2027-06-01T00:00:00Z')
        self.assertEqual(r.status, self.RS.SUCCEEDED)
        got = self.query(self.reader).result['records']
        self.assertEqual([(x['record_id'], x['trusted']) for x in got], [('m-org', True), ('m-pref', True)])
        beta = self.query(self.beta_owner, 'beta').result['records']
        self.assertEqual([x['record_id'] for x in beta], ['m-org'])              # only the shared scope crosses
        r = self.cmd('memory.put', self.owner, record_id='m-p2', scope='OWNER_PREFERENCES', text='no consent',
                     data_class='INTERNAL', expires_at='2027-06-01T00:00:00Z')
        self.assertEqual((r.status, r.error.code), (self.RS.REJECTED, 'contract.consent_required'))
        r = self.cmd('memory.put', self.owner, record_id='m-p3', scope='PROJECT_SSOT', text='x', data_class='INTERNAL')
        self.assertEqual((r.status, r.error.code), (self.RS.REJECTED, 'payload.payload_enum'))

    def test_roles_without_authority_are_denied(self):
        for caller in (self.reader, self.agent, self.beta_owner):
            with self.subTest(caller.principal):
                r = self.cmd('memory.put', caller, record_id='m-x', scope='ORGANIZATION', text='t',
                             data_class='PUBLIC', approval_ref='a')
                self.assertEqual(r.status, self.RS.REJECTED)
                self.assertEqual(r.error.code, 'auth.denied')
        self.assertEqual(self.query(self.agent).status, self.RS.REJECTED)         # agents use MemoryService only
        self.assertEqual(self.query(self.agent).error.code, 'auth.denied')
        self.assertEqual(self.query(self.owner, 'beta').error.code, 'auth.denied')  # ADV-09 at the boundary
        self.assertEqual(self.ms.search('alpha', reader=Reader.TRUSTED, now=NOW), ())

    def test_only_the_owner_deletes_or_holds(self):
        self.cmd('memory.put', self.owner, record_id='m-org', scope='ORGANIZATION', text='Org standard',
                 data_class='INTERNAL', approval_ref='MAC-APP-001')
        for caller in (self.reader, self.agent, self.beta_owner):
            for topic, extra in (('memory.delete', {}), ('memory.set_hold', {'hold_ref': 'legal-1'})):
                with self.subTest(caller=caller.principal, topic=topic):
                    r = self.cmd(topic, caller, record_id='m-org', **extra)
                    self.assertEqual((r.status, r.error.code), (self.RS.REJECTED, 'auth.denied'))
        self.assertEqual([x['record_id'] for x in self.query(self.reader).result['records']], ['m-org'])
        self.assertIsNone(self.ms.hold('alpha', 'm-org'))

    def test_owner_deletes_and_holds_with_receipt_and_event(self):
        self.cmd('memory.put', self.owner, record_id='m-org', scope='ORGANIZATION', text='Org ' + MARKER,
                 data_class='INTERNAL', approval_ref='MAC-APP-001')
        r = self.cmd('memory.set_hold', self.owner, record_id='m-org', hold_ref='legal-1')
        self.assertEqual(r.status, self.RS.SUCCEEDED)
        r = self.cmd('memory.delete', self.owner, record_id='m-org')
        self.assertEqual((r.status, r.error.code), (self.RS.REJECTED, 'contract.record_on_hold'))
        self.cmd('memory.set_hold', self.owner, record_id='m-org', hold_ref=None)
        r = self.cmd('memory.delete', self.owner, record_id='m-org')
        self.assertEqual(r.status, self.RS.SUCCEEDED)
        self.assertRegex(r.result['content_hash'], '^[0-9a-f]{64}$')
        events = self.core.events(self.owner, 'project:alpha', 0, 100)
        self.assertEqual([(e.topic, e.payload['record_id'], e.payload['reason']) for e in events],
                         [('memory.deleted', 'm-org', 'OWNER_REQUEST')])
        self.assertNotIn(MARKER, repr(events))
        r = self.cmd('memory.delete', self.owner, record_id='m-org')
        self.assertEqual((r.status, r.error.code), (self.RS.REJECTED, 'memory.unknown'))
        self.assertEqual(self.query(self.reader).result['records'], ())


if __name__ == '__main__':
    unittest.main()
