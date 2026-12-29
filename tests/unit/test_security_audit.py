"""WP-P07-02: security audit of authorization denials (TD-014; SEC-19 / SEC-T19 in-process part; COM-013;
COM-012 audit row; COM-029 audit bound). Synthetic, offline, MemoryStore and SQLite.

Oracles: a denial writes one audit row with no payload and never changes the answer; a denied cross-project query,
command, replay, CONTROL or publish is audited; `audit.read` shows the operator only their project's rows and is
denied (and audited) for any other identity; a flood writes at most the bound plus one suppressed row per
principal whose count adds up; the audit chain detects a file edit; nothing can write audit rows through a topic.
"""
import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mtac.communication.topics import core_registry                                       # noqa: E402
from mtac.core.audit import SecurityAudit                                                  # noqa: E402
from mtac.core.facade import CoreFacade                                                    # noqa: E402
from mtac.domain.audit import (MAX_PRINCIPALS, OVERFLOW, SUPPRESSED, AuditBound, AuditEntry, Surface,  # noqa: E402
                               verify_audit)
from mtac.infrastructure.memory_store import MemoryStore                                   # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                   # noqa: E402
from mtac.ports.messages import Caller, Command, ContractError, Query, ResultStatus, Role  # noqa: E402
import contract_fixtures as cf                                                             # noqa: E402
from test_core import AGENT, OUTSIDER, OWNER, STATE, Clock, Ids, completed                 # noqa: E402

READER = Caller('ui-reader', frozenset({Role.SCOPED_READER}), frozenset({'demo'}))
SECRET_TEXT = 'do-not-store-this-value'


class Rig:
    def __init__(self, store=None, burst=60):
        self.store = store or MemoryStore()
        for p in ('demo', 'other'):
            self.store.register_project(p)
            cf.register_demo(self.store, p)
        self.clock, self.ids = Clock(), Ids()
        self.audit = SecurityAudit(self.store, self.clock, self.ids, burst)
        self.core = CoreFacade(core_registry(), self.store, self.clock, self.ids, STATE, lambda: cf.CONFIG_HASH,
                               audit=self.audit)

    def cmd(self, topic='run.start', caller=OWNER, project='demo', key='k-1', **payload):
        body = {'contract_hash': cf.demo_contract(project).hash} if topic == 'run.start' else {}
        body.update(payload)
        body.update({'expected_revision': 0, 'idempotency_key': key})
        return Command(topic, 1, self.ids(), self.ids(), caller, project, body, 0, key, None)

    def query(self, topic, payload, caller=OWNER, project='demo'):
        return self.core.query(Query(topic, 1, self.ids(), self.ids(), caller, project, payload, None))

    def rows(self):
        with self.store.read() as r:
            return r.audit_chain()


class AuditDomain(unittest.TestCase):
    def test_entry_keeps_no_free_text(self):
        e = AuditEntry.make('a-1', 't', 'p', 'QUERY', 'not a topic ' + SECRET_TEXT, 'Bad Project!', 'auth.denied')
        self.assertEqual((e.topic, e.requested_project), (None, None))
        e = AuditEntry.make('a-1', 't', 'p', 'QUERY', 'run.tasks', 'demo', 'auth.denied')
        self.assertEqual((e.topic, e.requested_project), ('run.tasks', 'demo'))

    def test_bound_per_principal_and_total(self):
        b = AuditBound(2)
        self.assertEqual([b.admit('a', 0) for _ in range(4)], [True, True, False, False])
        self.assertEqual(b.pending, 2)
        self.assertEqual(b.due(0), [])                         # same minute: still over the bound
        self.assertEqual(b.due(1), [('a', 2)])                 # next minute: one suppressed row is due
        for i in range(25):
            b.admit('p%d' % i, 2)
        self.assertEqual(b.pending, 5)                          # total cap 10 * 2 = 20 rows in minute 2

    def test_principal_map_is_bounded(self):
        b = AuditBound(1)
        for i in range(MAX_PRINCIPALS + 50):
            b.admit('p%d' % i, 0)
            b.admit('p%d' % i, 0)                               # second one suppressed
        drained = dict(b.drain())
        self.assertLessEqual(len(drained), MAX_PRINCIPALS + 1)
        self.assertIn(OVERFLOW, drained)
        self.assertEqual(sum(drained.values()), 2 * (MAX_PRINCIPALS + 50) - b.total)    # all but the cap

    def test_burst_limits(self):
        for bad in (0, 601, '5'):
            with self.assertRaises(ValueError):
                AuditBound(bad)


class _FacadeAudit:
    def make(self, burst=60):
        return Rig(burst=burst)

    def setUp(self):
        self.r = self.make()

    def test_cross_project_query_is_denied_and_audited_without_payload(self):     # COM-013
        res = self.r.query('run.get_status', {'note': SECRET_TEXT}, caller=OUTSIDER)
        self.assertEqual((res.status, res.error.code), (ResultStatus.REJECTED, 'auth.denied'))
        rows = self.r.rows()
        self.assertEqual(len(rows), 1)
        e = rows[0].entry
        self.assertEqual((e.principal, e.surface, e.topic, e.requested_project, e.reason, e.count),
                         ('owner-other', Surface.QUERY, 'run.get_status', 'demo', 'auth.denied', 1))
        self.assertNotIn(SECRET_TEXT, json.dumps([str(v) for v in vars(e).values()]))

    def test_denied_command_and_control_are_audited(self):
        res = self.r.core.dispatch(self.r.cmd(caller=AGENT))
        self.assertEqual(res.error.code, 'auth.denied')
        res = self.r.core.dispatch(self.r.cmd(project='demo', caller=OUTSIDER, key='k-2'))
        self.assertEqual(res.error.code, 'auth.denied')
        surfaces = [(a.entry.surface, a.entry.principal) for a in self.r.rows()]
        self.assertEqual(surfaces, [(Surface.COMMAND, 'dev-agent'), (Surface.COMMAND, 'owner-other')])
        with self.r.store.read() as rd:
            self.assertEqual(rd.last_sequence('project:demo'), 0)          # nothing else was written

    def test_denied_replay_is_audited(self):
        for caller, stream in ((AGENT, 'project:demo'), (OUTSIDER, 'project:demo')):
            with self.assertRaises(ContractError):
                self.r.core.events(caller, stream, 0, 10)
        self.assertEqual([(a.entry.surface, a.entry.requested_project) for a in self.r.rows()],
                         [(Surface.REPLAY, 'demo'), (Surface.REPLAY, 'demo')])

    def test_denied_publish_inside_a_transaction_is_queued_then_written(self):    # COM-012 audit row
        run_id = self.r.core.dispatch(self.r.cmd()).result['run_id']
        with self.assertRaises(ContractError):
            with self.r.store.transaction() as tx:
                self.r.core.publish(AGENT, 'test.completed', 'demo', run_id, completed('a' * 40), self.r.ids(),
                                    tx=tx)
        self.assertEqual(self.r.rows(), ())                                  # still queued
        self.r.core.flush_audit()
        e = self.r.rows()[0].entry
        self.assertEqual((e.surface, e.topic, e.principal), (Surface.PUBLISH, 'test.completed', 'dev-agent'))

    def test_audit_read_is_operator_only_and_project_scoped(self):                 # SEC-T19 in-process
        self.r.query('run.get_status', {}, caller=OUTSIDER)                         # a 'demo' row
        self.r.query('run.get_status', {}, caller=OWNER, project='other')           # an 'other' row
        res = self.r.query('audit.read', {})
        self.assertEqual(res.status, ResultStatus.SUCCEEDED)
        self.assertEqual([e['principal'] for e in res.result['entries']], ['owner-other'])
        for caller in (AGENT, READER, OUTSIDER):
            with self.subTest(caller=caller.principal):
                res = self.r.query('audit.read', {}, caller=caller)
                self.assertEqual((res.status, res.error.code), (ResultStatus.REJECTED, 'auth.denied'))
        self.assertEqual(self.r.rows()[-1].entry.topic, 'audit.read')        # the denial is audited too

    def test_unscoped_rows_are_counted_not_shown(self):
        with self.assertRaises(ContractError):
            self.r.core.events(AGENT, 'project:Bad Name', 0, 10)
        res = self.r.query('audit.read', {})                     # 'Bad Name' is not an id: stored as null
        self.assertEqual((list(res.result['entries']), res.result['unscoped_count']), ([], 1))
        self.r.audit.record('REPLAY', 'x', None, 'NOT AN ID', 'auth.denied')
        self.assertEqual(self.r.query('audit.read', {}).result['unscoped_count'], 2)

    def test_no_topic_writes_or_deletes_audit(self):
        reg = core_registry()
        audit_topics = [n for n in reg.names() if n.startswith('audit.') or 'audit' in n]
        self.assertEqual(audit_topics, ['audit.read'])
        self.assertEqual(reg.get('audit.read').authority, Role.OPERATOR)

    def test_flood_is_bounded_and_counted(self):                                    # COM-029 audit part
        r = self.make(burst=5)
        for i in range(500):
            r.query('run.get_status', {}, caller=OUTSIDER)
        rows = r.rows()
        self.assertEqual(len(rows), 5)
        r.audit.close()
        rows = r.rows()
        self.assertEqual(rows[-1].entry.reason, SUPPRESSED)
        self.assertEqual(sum(a.entry.count for a in rows), 500)
        self.assertEqual(verify_audit(rows), ())

    def test_audit_failure_never_turns_a_denial_into_success(self):
        class Broken:
            def transaction(self):
                raise RuntimeError('disk')
        store = self.r.audit._store
        self.r.audit._store = Broken()
        res = self.r.query('run.get_status', {}, caller=OUTSIDER)
        self.assertEqual(res.error.code, 'auth.denied')
        self.assertEqual((self.r.audit.write_failures, self.r.audit.pending), (0, 1))    # kept, not dropped
        self.r.audit._store = store                       # the store recovers: the kept row is written
        self.r.audit.flush()
        self.assertEqual([a.entry.reason for a in self.r.rows()], ['auth.denied'])

    def test_kept_rows_after_failures_are_bounded(self):
        class Broken:
            def transaction(self):
                raise RuntimeError('disk')
        self.r.audit._store = Broken()
        self.r.audit.REQUEUE_CAP = 3
        for _ in range(5):
            self.r.query('run.get_status', {}, caller=OUTSIDER)
        self.assertEqual((self.r.audit.pending, self.r.audit.write_failures), (3, 2))


class MemoryAudit(_FacadeAudit, unittest.TestCase):
    pass


class SQLiteAudit(_FacadeAudit, unittest.TestCase):
    def make(self, burst=60):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        self.path = d / 'audit.sqlite3'
        store = SQLiteStore(self.path)
        self.addCleanup(store.close)
        return Rig(store, burst)

    def test_file_edit_of_an_audit_row_is_detected(self):
        self.r.query('run.get_status', {}, caller=OUTSIDER)
        self.r.query('run.get_status', {}, caller=AGENT)
        self.assertEqual(verify_audit(self.r.rows()), ())
        c = sqlite3.connect(self.path)
        c.execute('DROP TRIGGER security_audit_append_only_u')
        c.execute("UPDATE security_audit SET principal='someone-else' WHERE seq=1")
        c.commit()
        c.close()
        self.assertIn(('hash_mismatch', 1), verify_audit(self.r.rows()))

    def test_append_only(self):
        self.r.query('run.get_status', {}, caller=OUTSIDER)
        for sql in ("UPDATE security_audit SET count=2", "DELETE FROM security_audit"):
            with self.assertRaises(sqlite3.DatabaseError):
                self.r.store._conn.execute(sql)


if __name__ == '__main__':
    unittest.main()
