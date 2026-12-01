"""StorePort contract tests, shared by every store implementation (MemoryStore now, SQLite in WP-P03-04).
A concrete TestCase mixes this in and defines `make_store()` returning a store with project 'demo' registered."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

from mtac.domain.run import RunRecord, RunState                                       # noqa: E402
from mtac.ports.messages import ContractError, Event, ResultStatus                     # noqa: E402
from mtac.ports.store import ApprovalRecord, Receipt, ReceiptKey                       # noqa: E402

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
H = 'c' * 64
U = '00000000-0000-4000-8000-0000000000%02d'


def event(seq, stream='project:demo', n=1):
    return Event('run.started', 1, U % (seq + n * 10 + (50 if stream != 'project:demo' else 0)), 'core', U % 1, None,
                 T0,
                 {'revision': 1, 'status': 'INITIALIZING', 'contract_hash': H}, project_id='demo', run_id='run-1',
                 stream_id=stream, sequence=seq)


def run(rev=1, state=RunState.INITIALIZING, contract=H):
    return RunRecord('demo', 'run-1', state, rev, contract, T0)


class StoreContract:
    def make_store(self):
        raise NotImplementedError

    def setUp(self):
        self.store = self.make_store()

    def test_transaction_commits_all_or_nothing(self):
        with self.assertRaises(RuntimeError):
            with self.store.transaction() as tx:
                tx.put_run(run())
                tx.append_event(event(1))
                tx.set_project_revision('demo', 1)
                raise RuntimeError('boom')
        with self.store.read() as r:
            self.assertIsNone(r.get_run('demo', 'run-1'))
            self.assertEqual(r.last_sequence('project:demo'), 0)
            self.assertEqual(r.project_revision('demo'), 0)
        with self.store.transaction() as tx:
            tx.put_run(run())
            tx.append_event(event(1))
            tx.set_project_revision('demo', 1)
        with self.store.read() as r:
            self.assertEqual(r.get_run('demo', 'run-1').state, RunState.INITIALIZING)
            self.assertEqual([e.sequence for e in r.events_after('project:demo', 0, 10)], [1])
            self.assertEqual(r.project_revision('demo'), 1)

    def test_reads_cannot_write(self):
        with self.store.read() as r:
            with self.assertRaises(ContractError):
                r.put_run(run())

    def test_event_sequence_has_no_gaps(self):
        with self.store.transaction() as tx:
            tx.append_event(event(1))
            with self.assertRaises(ContractError):
                tx.append_event(event(3))
            with self.assertRaises(ContractError):
                tx.append_event(event(1, n=2))
            tx.append_event(event(2))
            tx.append_event(event(1, stream='project:other'))       # streams are independent
            dup = event(2, stream='project:other')
            dup = Event(dup.topic, 1, event(1).event_id, 'core', U % 1, None, T0, dup.payload, project_id='demo',
                        run_id='run-1', stream_id='project:other', sequence=2)
            with self.assertRaises(ContractError):                  # event ids are globally unique
                tx.append_event(dup)
        with self.store.read() as r:
            self.assertEqual([e.sequence for e in r.events_after('project:demo', 1, 10)], [2])
            self.assertEqual(len(r.events_after('project:demo', 0, 1)), 1)

    def test_run_writes_are_revisioned_and_contract_is_immutable(self):
        with self.store.transaction() as tx:
            tx.put_run(run())
            for bad in (run(rev=3, state=RunState.RUNNING), run(rev=2, contract='d' * 64), run(rev=1)):
                with self.assertRaises(ContractError):
                    tx.put_run(bad)
            tx.put_run(run(rev=2, state=RunState.RUNNING))
            self.assertEqual(len(tx.active_runs()), 1)
            tx.put_run(run(rev=3, state=RunState.STOPPED))
            self.assertEqual(tx.active_runs(), ())

    def test_receipts_are_write_once(self):
        key = ReceiptKey('demo', 'owner', 'run.start', 'k-1')
        rec = Receipt(key, H, 'rcpt-1', ResultStatus.ACCEPTED, {'run_id': 'run-1'}, T0)
        with self.store.transaction() as tx:
            self.assertIsNone(tx.get_receipt(key))
            tx.put_receipt(rec)
            with self.assertRaises(ContractError):
                tx.put_receipt(rec)
        with self.store.read() as r:
            self.assertEqual(r.get_receipt(key).receipt_id, 'rcpt-1')
            self.assertIsNone(r.get_receipt(ReceiptKey('demo', 'someone-else', 'run.start', 'k-1')))

    def test_project_revision_is_monotonic(self):
        with self.store.transaction() as tx:
            with self.assertRaises(ContractError):
                tx.set_project_revision('demo', 2)
            tx.set_project_revision('demo', 1)
            with self.assertRaises(ContractError):
                tx.project_revision('nope')

    def test_approvals(self):
        a = ApprovalRecord('apr-1', 'demo', 'run-1', H, 'a' * 40, H, T0 + timedelta(hours=1), 'owner', T0)
        with self.store.transaction() as tx:
            with self.assertRaises(ContractError):                  # only for an existing run
                tx.add_approval(a)
            tx.put_run(run())
            tx.add_approval(a)
            with self.assertRaises(ContractError):                  # approval ids are unique
                tx.add_approval(a)
        with self.store.read() as r:
            self.assertEqual(r.approvals('demo', 'run-1'), (a,))
            self.assertEqual(r.approvals('demo', 'run-2'), ())
