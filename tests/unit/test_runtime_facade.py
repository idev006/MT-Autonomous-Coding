"""WP-P06-04: run intents, CONTROL ack and the run.tasks snapshot through the core facade (TD-003 item 3 + R4,
TD-004 item 2 + R7/R8, TD-008 item 3 + A1). SQLite store, synthetic, offline."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mtac.communication.topics import core_registry                                       # noqa: E402
from mtac.core.facade import CoreFacade                                                    # noqa: E402
from mtac.domain.run import RunRecord, RunState, transition_run                           # noqa: E402
from mtac.domain.runtime import RunControl                                                 # noqa: E402
from mtac.domain.task import TaskRecord, TaskState                                         # noqa: E402
from mtac.infrastructure.runtime_store import SQLiteRuntimeStore                           # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                   # noqa: E402
from mtac.ports.messages import Caller, Command, Query, ResultStatus, Role                 # noqa: E402
import contract_fixtures as cf                                                             # noqa: E402
from test_core import STATE, Clock, Ids, H, OWNER, OUTSIDER                               # noqa: E402

READER = Caller('viewer', frozenset({Role.SCOPED_READER}), frozenset({'demo'}))
READER2 = Caller('viewer-2', frozenset({Role.SCOPED_READER}), frozenset({'demo'}))
BASE = '1' * 40


class Rig:
    def __init__(self, test):
        d = Path(tempfile.mkdtemp(prefix='mtac p06 ทดสอบ '))
        test.addCleanup(shutil.rmtree, d, True)
        self.store = SQLiteStore(d / 'core.sqlite3')
        test.addCleanup(self.store.close)
        for p in ('demo', 'other'):
            self.store.register_project(p)
            cf.register_demo(self.store, p)
        self.rt = SQLiteRuntimeStore(self.store)
        self.clock, self.ids = Clock(), Ids()
        self.core = CoreFacade(core_registry(), self.store, self.clock, self.ids, STATE, lambda: cf.CONFIG_HASH,
                               runtime=self.rt)

    def command(self, topic, rev=None, key='k-1', caller=OWNER, run_id='run-1', project='demo', **payload):
        body = dict(payload)
        if rev is not None:
            body.update({'expected_revision': rev, 'idempotency_key': key})
        return self.core.dispatch(Command(topic, 1, self.ids(), self.ids(), caller, project, body,
                                          rev, key if rev is not None else None, run_id))

    def query(self, topic, caller=OWNER, run_id='run-1'):
        return self.core.query(Query(topic, 1, self.ids(), self.ids(), caller, 'demo', {}, run_id))

    def run(self, state=RunState.RUNNING):
        with self.store.transaction() as tx:
            run = RunRecord('demo', 'run-1', RunState.INITIALIZING, 1, H, self.clock())
            tx.put_run(run)
            if state is not RunState.INITIALIZING:
                tx.put_run(transition_run(run, state, 1))
        self.rt.bind_run(RunControl('demo', 'run-1', 'plan-1', 1, 'a' * 64, 'acc-1', 1, 'b' * 64, BASE, BASE),
                         (TaskRecord('demo', 'run-1', 't-1', 0, ('req-1',), (), TaskState.BACKLOG, 1),
                          TaskRecord('demo', 'run-1', 't-2', 1, ('req-1',), ('t-1',), TaskState.BACKLOG, 1)),
                         {'t-1': (('tests/a.py', 'a.A.x'),), 't-2': (('tests/b.py', 'b.B.y'),)})

    def project_revision(self):
        with self.store.read() as r:
            return r.project_revision('demo')

    def epoch(self):
        with self.store.read() as r:
            return r._epoch


class RunIntents(unittest.TestCase):
    def setUp(self):
        self.rig = Rig(self)
        self.rig.run()

    def test_cancel_bumps_run_revision_not_project_revision(self):
        before = self.rig.project_revision()
        res = self.rig.command('run.cancel', rev=2)
        self.assertIs(res.status, ResultStatus.ACCEPTED, res.error)
        self.assertEqual(res.result, {'run_revision': 3, 'stop_intent': True, 'pause_intent': False})
        self.assertIsNotNone(res.receipt_id)
        self.assertEqual(self.rig.project_revision(), before)                            # TD-003 R4
        c = self.rig.rt.control('demo', 'run-1')
        self.assertTrue(c.stop_intent)
        self.assertEqual(c.stop_reason, 'operator_cancel')
        again = self.rig.command('run.cancel', rev=2)                                   # replay: same receipt
        self.assertEqual((again.status, again.receipt_id), (ResultStatus.ACCEPTED, res.receipt_id))
        stale = self.rig.command('run.cancel', rev=2, key='k-2')
        self.assertEqual(stale.error.code, 'revision.stale')

    def test_pause_and_resume(self):
        res = self.rig.command('run.pause', rev=2)
        self.assertIs(res.status, ResultStatus.ACCEPTED, res.error)
        self.assertTrue(self.rig.rt.control('demo', 'run-1').pause_intent)
        res = self.rig.command('run.resume', rev=3, key='k-2')
        self.assertIs(res.status, ResultStatus.ACCEPTED, res.error)
        self.assertFalse(self.rig.rt.control('demo', 'run-1').pause_intent)
        res = self.rig.command('run.resume', rev=4, key='k-3')
        self.assertEqual(res.error.code, 'run.not_paused')
        self.rig.command('run.cancel', rev=4, key='k-4')
        self.assertEqual(self.rig.command('run.pause', rev=5, key='k-5').error.code, 'run.stopping')

    def test_authority_scope_and_consistency(self):
        self.assertEqual(self.rig.command('run.cancel', rev=2, caller=READER).error.code, 'auth.denied')
        self.assertEqual(self.rig.command('run.cancel', rev=2, caller=OUTSIDER).error.code, 'auth.denied')
        self.assertEqual(self.rig.command('run.cancel', rev=2, run_id=None).error.code, 'scope.missing')
        self.assertEqual(self.rig.command('run.cancel', rev=2, run_id='run-9').error.code, 'run.unknown')
        bad = self.rig.core.dispatch(Command('run.cancel', 1, self.rig.ids(), self.rig.ids(), OWNER, 'demo',
                                             {'expected_revision': 2, 'idempotency_key': 'k-1'}, 3, 'k-1', 'run-1'))
        self.assertEqual(bad.error.code, 'command.inconsistent')
        self.assertFalse(self.rig.rt.control('demo', 'run-1').stop_intent)

    def test_terminal_run_refuses(self):
        with self.rig.store.transaction() as tx:
            run = tx.get_run('demo', 'run-1')
            tx.put_run(transition_run(run, RunState.STOPPED, run.revision))
        self.assertEqual(self.rig.command('run.cancel', rev=3).error.code, 'run.terminal')


class Snapshot(unittest.TestCase):
    def test_run_tasks(self):
        rig = Rig(self)
        rig.run()
        res = rig.query('run.tasks', caller=READER)
        self.assertIs(res.status, ResultStatus.SUCCEEDED, res.error)
        r = res.result
        self.assertEqual((r['state'], r['revision'], r['materialized'], r['stop_intent']), ('RUNNING', 2, True, False))
        self.assertEqual(r['epoch'], rig.epoch())
        self.assertEqual([(t['task_id'], t['state'], t['depends_on']) for t in r['tasks']],
                         [('t-1', 'BACKLOG', ()), ('t-2', 'BACKLOG', ('t-1',))])
        self.assertEqual(res.as_of_sequence, 0)
        self.assertEqual(rig.query('run.tasks', caller=OUTSIDER).error.code, 'auth.denied')
        self.assertEqual(rig.query('run.tasks', run_id='run-9').error.code, 'run.unknown')

    def test_not_offered_without_runtime(self):
        rig = Rig(self)
        core = CoreFacade(core_registry(), rig.store, rig.clock, rig.ids, STATE, lambda: cf.CONFIG_HASH)
        res = core.query(Query('run.tasks', 1, rig.ids(), rig.ids(), OWNER, 'demo', {}, 'run-1'))
        self.assertEqual(res.error.code, 'topic.unsupported')


class ControlAck(unittest.TestCase):
    def setUp(self):
        self.rig = Rig(self)

    def ack(self, seq, caller=READER, client='ui-1', epoch=None, stream='project:demo', project='demo'):
        return self.rig.command('subscription.ack', caller=caller, run_id=None, project=project, client_id=client,
                                stream_id=stream, epoch=epoch or self.rig.epoch(), sequence=seq)

    def test_ack_rules(self):
        self.assertEqual(self.ack(0).error.code, 'contract.nothing_to_ack')                # R8
        res = self.rig.command('run.start', rev=0, run_id=None, contract_hash=H)          # puts events on the stream
        self.assertIs(res.status, ResultStatus.ACCEPTED, res.error)
        before = self.rig.project_revision()
        ok = self.ack(1)
        self.assertIs(ok.status, ResultStatus.SUCCEEDED, ok.error)
        self.assertEqual(ok.result, {'last_ack': 1})
        self.assertIsNone(ok.receipt_id)                                                   # no receipt
        self.assertEqual(self.rig.project_revision(), before)                              # no revision change
        self.assertEqual(self.ack(0).result, {'last_ack': 1})                              # max(last, n)
        self.assertEqual(self.ack(0, caller=READER2).result, {'last_ack': 0})              # COM-026
        self.assertEqual(self.ack(0, client='ui-2').result, {'last_ack': 0})
        self.assertEqual(self.ack(99).error.code, 'contract.resync_required')              # above the head
        self.assertEqual(self.ack(1, epoch='epoch-0000').error.code, 'contract.resync_required')    # R7
        self.assertEqual(self.ack(1, stream='project:other').error.code, 'auth.denied')
        self.assertEqual(self.ack(1, caller=OUTSIDER).error.code, 'auth.denied')
        agent = Caller('dev-agent', frozenset({Role.AGENT}), frozenset({'demo'}))
        self.assertEqual(self.ack(1, caller=agent).error.code, 'auth.denied')


if __name__ == '__main__':
    unittest.main()
