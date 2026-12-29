"""WP-P06-03: run-time store, schema v16 (blueprint §7; TD-003, TD-004, TD-006). SQLite only (Windows target)."""
import shutil
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from mtac.domain.lease import Action, FailureClass, grant_lease, release
from mtac.domain.run import RunRecord, RunState
from mtac.domain.runtime import Attempt, Checkpoint, RunControl
from mtac.domain.task import TaskRecord, TaskState, transition_task
from mtac.infrastructure.runtime_store import SQLiteRuntimeStore
from mtac.infrastructure.sqlite_store import SCHEMA_VERSION, SQLiteStore
from mtac.ports.messages import ContractError, Event
from mtac.ports.runtime import RuntimeStorePort

T0 = datetime(2026, 12, 28, 20, 0, tzinfo=timezone.utc)
H, P, A_ = 'c' * 64, 'a' * 64, 'b' * 64
BASE = '1' * 40
S = TaskState
REFS = {'t-1': (('tests/test_a.py', 'test_a.A.test_x'),), 't-2': (('tests/test_b.py', 'test_b.B.test_y'),),
        't-3': (('tests/test_c.py', 'test_c.C.test_z'),)}


def temp_db(test):
    d = Path(tempfile.mkdtemp(prefix='mtac runtime ทดสอบ '))
    test.addCleanup(shutil.rmtree, d, True)
    return d / 'rt.sqlite3'


def control(chain_head=BASE, **kw):
    return RunControl('demo', 'run-1', 'plan-1', 1, P, 'acc-1', 1, A_, BASE, chain_head, **kw)


def tasks():
    return (TaskRecord('demo', 'run-1', 't-1', 0, ('req-1',), (), S.BACKLOG, 1),
            TaskRecord('demo', 'run-1', 't-2', 1, ('req-1',), ('t-1',), S.BACKLOG, 1),
            TaskRecord('demo', 'run-1', 't-3', 2, ('req-2',), ('t-1',), S.BACKLOG, 1))


class RuntimeStore(unittest.TestCase):
    def setUp(self):
        self.base = SQLiteStore(temp_db(self))
        self.addCleanup(self.base.close)
        self.base.register_project('demo')
        with self.base.transaction() as tx:
            tx.put_run(RunRecord('demo', 'run-1', RunState.INITIALIZING, 1, H, T0))
        self.rt = SQLiteRuntimeStore(self.base)

    def bind(self):
        self.rt.bind_run(control(), tasks(), REFS)

    def test_port_and_schema(self):
        self.assertIsInstance(self.rt, RuntimeStorePort)
        self.assertEqual(SCHEMA_VERSION, 17)                 # v17: journal chain, audit, evidence (TD-013/014/016)

    def test_bind_and_read_back(self):
        self.bind()
        self.assertEqual(self.rt.control('demo', 'run-1'), control())
        self.assertEqual(self.rt.tasks('demo', 'run-1'), tasks())
        self.assertEqual(self.rt.oracle_refs('demo', 'run-1'), REFS)
        with self.assertRaises(ContractError) as cm:
            self.bind()
        self.assertEqual(cm.exception.reason, 'already_materialized')

    def test_bind_refuses_bad_input_and_writes_nothing(self):
        bad = [
            (control(), tasks()[:1] + (TaskRecord('demo', 'run-1', 't-2', 1, ('req-1',), ('t-9',), S.BACKLOG, 1),),
             REFS, 'invalid_dag'),
            (control(), tasks(), {k: v for k, v in REFS.items() if k != 't-3'}, 'no_task_oracle'),
            (control(), tasks(), {**REFS, 't-3': ()}, 'no_task_oracle'),
            (control(), (tasks()[0],) + (transition_task(tasks()[1], S.READY, 1),) + tasks()[2:], REFS, 'not_initial'),
            (RunControl('demo', 'run-9', 'plan-1', 1, P, 'acc-1', 1, A_, BASE, BASE),
             tuple(TaskRecord('demo', 'run-9', t.task_id, t.plan_order, t.requirement_ids, t.depends_on, S.BACKLOG, 1)
                   for t in tasks()), REFS, 'run.unknown'),
        ]
        for c, ts, refs, reason in bad:
            with self.subTest(reason=reason), self.assertRaises(ContractError) as cm:
                self.rt.bind_run(c, ts, refs)
            self.assertEqual(cm.exception.reason, reason)
        self.assertIsNone(self.rt.control('demo', 'run-1'))
        self.assertEqual(self.rt.tasks('demo', 'run-1'), ())

    def test_binding_is_fixed_but_intents_change(self):
        self.bind()
        self.rt.put_control(control(stop_intent=True, chain_head='2' * 40, stop_reason='operator_cancel'))
        self.assertTrue(self.rt.control('demo', 'run-1').stop_intent)
        moved = RunControl('demo', 'run-1', 'plan-1', 1, 'd' * 64, 'acc-1', 1, A_, BASE, BASE)
        with self.assertRaises(ContractError) as cm:
            self.rt.put_control(moved)
        self.assertEqual(cm.exception.reason, 'binding_fixed')
        with self.base.transaction() as tx, self.assertRaises(sqlite3.IntegrityError):
            tx._c.execute("UPDATE run_control SET plan_hash=? WHERE run_id='run-1'", ('d' * 64,))

    def test_task_updates_need_the_next_revision(self):
        self.bind()
        t = transition_task(tasks()[0], S.READY, 1)
        self.rt.put_task(t)
        with self.assertRaises(ContractError) as cm:
            self.rt.put_task(t)                                           # same revision again
        self.assertEqual(cm.exception.reason, 'stale_revision')
        self.assertIs(self.rt.tasks('demo', 'run-1')[0].state, S.READY)

    def test_database_backs_task_invariants(self):
        self.bind()
        bad = ["UPDATE runtime_task SET revision=5 WHERE task_id='t-1'",
               "UPDATE runtime_task SET revision=2, plan_order=9 WHERE task_id='t-1'",
               "UPDATE runtime_task SET revision=2, oracle_refs_json='[]' WHERE task_id='t-1'",
               "UPDATE runtime_task SET revision=2, hold=1 WHERE task_id='t-1'",
               "DELETE FROM runtime_task WHERE task_id='t-3'",
               "DELETE FROM runtime_dependency WHERE task_id='t-2'",
               "UPDATE runtime_task SET revision=2, state='DONE' WHERE task_id='t-1'"]
        for sql in bad:
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                with self.base.transaction() as tx:
                    tx._c.execute(sql)

    def test_lease_fence_grows_or_releases_only(self):
        self.bind()
        l1 = grant_lease(None, project_id='demo', task_id='t-1', run_id='run-1', holder='core.scheduler', now=T0,
                         budget_minutes=30, run_deadline=T0 + timedelta(hours=8))
        self.rt.put_lease(l1)
        self.assertEqual(self.rt.lease('demo', 'run-1', 't-1'), l1)
        self.rt.put_lease(release(l1))
        l2 = grant_lease(release(l1), project_id='demo', task_id='t-1', run_id='run-1', holder='core.scheduler',
                         now=T0, budget_minutes=30, run_deadline=T0 + timedelta(hours=8))
        self.rt.put_lease(l2)
        self.assertEqual(self.rt.lease('demo', 'run-1', 't-1').fence, 2)
        with self.assertRaises(ContractError) as cm:
            self.rt.put_lease(l1)                                          # an old fence never comes back
        self.assertEqual(cm.exception.reason, 'stale_fence')
        with self.assertRaises(ContractError):
            self.rt.put_lease(l1)                                          # fence 1 insert again: row exists

    def test_attempts_and_checkpoints_are_write_once_and_gapless(self):
        self.bind()
        a = Attempt('demo', 'run-1', 't-1', 'att-1', 1, 1, BASE, T0)
        self.rt.add_attempt(a)
        with self.assertRaises(ContractError):
            self.rt.add_attempt(Attempt('demo', 'run-1', 't-1', 'att-2', 1, 2, BASE, T0))     # ordinal reused
        with self.assertRaises(ContractError):
            self.rt.add_attempt(Attempt('demo', 'run-1', 't-1', 'att-3', 2, 1, BASE, T0))     # fence reused
        self.assertEqual(self.rt.attempts('demo', 'run-1', 't-1'), (a,))
        cp1 = Checkpoint('demo', 'run-1', 1, 't-1', S.BACKLOG, S.READY, 2, None, None, None, None, 1, None, None, T0)
        cp3 = Checkpoint('demo', 'run-1', 3, 't-1', S.READY, S.IMPLEMENTING, 3, 'att-1', 1, None, None, 2, None,
                         None, T0)
        self.rt.add_checkpoint(cp1)
        with self.assertRaises(ContractError) as cm:
            self.rt.add_checkpoint(cp3)
        self.assertEqual(cm.exception.reason, 'checkpoint_gap')
        cp2 = Checkpoint('demo', 'run-1', 2, 't-1', S.IMPLEMENTING, S.BLOCKED, 4, 'att-1', 1, None, 'session-1', 3,
                         Action.RETRY, FailureClass.TIMEOUT, T0)
        self.rt.add_checkpoint(cp2)
        self.assertEqual(self.rt.checkpoints('demo', 'run-1'), (cp1, cp2))
        for sql in ("UPDATE checkpoint SET journal_seq=9", "DELETE FROM checkpoint", "UPDATE attempt SET fence=7",
                    "DELETE FROM attempt"):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                with self.base.transaction() as tx:
                    tx._c.execute(sql)

    def test_atomic_with_the_journal(self):
        """A task transition, its checkpoint and its event commit together or not at all (MT-CP §4)."""
        self.bind()
        t = transition_task(tasks()[0], S.READY, 1)
        with self.assertRaises(RuntimeError):
            with self.base.transaction() as tx:
                self.rt.put_task(t, tx=tx)
                self.rt.add_checkpoint(Checkpoint('demo', 'run-1', 1, 't-1', S.BACKLOG, S.READY, 2, None, None,
                                                  None, None, 1, None, None, T0), tx=tx)
                raise RuntimeError('crash before commit')
        self.assertIs(self.rt.tasks('demo', 'run-1')[0].state, S.BACKLOG)
        self.assertEqual(self.rt.checkpoints('demo', 'run-1'), ())

    def test_subscriber_offsets(self):
        with self.base.read() as r:
            epoch = r._epoch
        with self.assertRaises(ContractError) as cm:
            self.rt.ack('demo', 'ui:1', 'project:demo', epoch, 0)
        self.assertEqual(cm.exception.reason, 'nothing_to_ack')
        with self.base.transaction() as tx:
            for seq in (1, 2, 3):
                tx.append_event(Event('run.started', 1, '00000000-0000-4000-8000-0000000000%02d' % seq, 'core',
                                      '00000000-0000-4000-8000-000000000099', None, T0,
                                      {'revision': 1, 'status': 'INITIALIZING', 'contract_hash': H},
                                      project_id='demo', run_id='run-1', stream_id='project:demo', sequence=seq))
        self.assertEqual(self.rt.ack('demo', 'ui:1', 'project:demo', epoch, 2), 2)
        self.assertEqual(self.rt.ack('demo', 'ui:1', 'project:demo', epoch, 1), 2)       # never regresses
        self.assertEqual(self.rt.ack('demo', 'ui:2', 'project:demo', epoch, 1), 1)       # COM-026 independent
        self.assertEqual(self.rt.last_ack('demo', 'ui:1', 'project:demo'), 2)
        self.assertEqual(self.rt.last_ack('demo', 'ui:2', 'project:demo'), 1)
        for args, reason in (((epoch, 4), 'resync_required'), (('epoch-other', 1), 'resync_required'),
                             ((epoch, -1), 'invalid_sequence')):
            with self.subTest(args=args), self.assertRaises(ContractError) as cm:
                self.rt.ack('demo', 'ui:1', 'project:demo', *args)
            self.assertEqual(cm.exception.reason, reason)

    def test_migration_from_v15(self):
        """MIG-01 share (RTM AES-006): a v15 database with data migrates to v16 and keeps its rows."""
        path = temp_db(self)
        import mtac.infrastructure.sqlite_store as ss
        orig = ss.SCHEMA_VERSION
        try:
            ss.SCHEMA_VERSION = 15
            old = SQLiteStore(path)
            old.register_project('demo')
            with old.transaction() as tx:
                tx.put_run(RunRecord('demo', 'run-1', RunState.INITIALIZING, 1, H, T0))
            old.close()
        finally:
            ss.SCHEMA_VERSION = orig
        new = SQLiteStore(path)
        self.addCleanup(new.close)
        self.assertEqual(new._conn.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
        with new.read() as r:
            self.assertIsNotNone(r.get_run('demo', 'run-1'))
        SQLiteRuntimeStore(new).bind_run(control(), tasks(), REFS)


if __name__ == '__main__':
    unittest.main()
