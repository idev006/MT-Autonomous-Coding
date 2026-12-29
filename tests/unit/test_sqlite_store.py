"""WP-P03-04 durable trusted store (SQLite): the shared StorePort contract and the whole core suite (COM-001/012/
019, SEC-12, concurrency) re-run on SQLite, plus durability: pragmas, restart replay, crash mid-transaction,
single owner process, append-only triggers, schema versioning and the composition root. Temp folders only."""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_core as tc                                                                    # noqa: E402
from mtac import bootstrap                                                                # noqa: E402
from mtac.infrastructure.sqlite_store import SCHEMA_VERSION, SQLiteStore                  # noqa: E402
import contract_fixtures as cf                                                            # noqa: E402
from mtac.platform.paths import Roots                                                     # noqa: E402
from mtac.ports.messages import ContractError, Query, ResultStatus                       # noqa: E402
from store_contract import StoreContract                                                  # noqa: E402

WINDOWS = os.name == 'nt'


def temp_db(test, name='mtac ทดสอบ.sqlite3'):
    d = Path(tempfile.mkdtemp(prefix='mtac sqlite ทดสอบ '))
    test.addCleanup(shutil.rmtree, d, True)
    return d / name


def dump(store):
    """Whole-database snapshot for before/after comparisons."""
    with store.read() as r:
        tables = [t for (t,) in r._c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        return {t: sorted(r._c.execute('SELECT * FROM "%s"' % t).fetchall(), key=repr) for t in tables}


def sqlite_rig(test):
    store = SQLiteStore(temp_db(test))
    test.addCleanup(store.close)
    return tc.Rig(store, dump)


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteStoreContract(StoreContract, unittest.TestCase):
    def make_store(self):
        s = SQLiteStore(temp_db(self))
        self.addCleanup(s.close)
        s.register_project('demo')
        return s


class OnSQLite:
    def make_rig(self):
        return sqlite_rig(self)


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteDispatch(OnSQLite, tc.DispatchTests):
    pass


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteGateAuthority(OnSQLite, tc.GateAuthorityTests):
    pass


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteApprovalBinding(OnSQLite, tc.ApprovalBindingTests):
    pass


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteConcurrency(OnSQLite, tc.ConcurrencyTests):
    pass


CHILD = textwrap.dedent('''
    import os, sys
    sys.path.insert(0, sys.argv[1])
    from datetime import datetime, timezone
    from mtac.domain.run import RunRecord, RunState
    from mtac.infrastructure.sqlite_store import SQLiteStore
    from mtac.ports.messages import Event
    store = SQLiteStore(sys.argv[2])
    mode = sys.argv[3]
    if mode == 'hold':
        print('locked', flush=True)
        sys.stdin.read()
        os._exit(0)
    if mode == 'try':
        os._exit(0)
    t = datetime(2026, 12, 1, tzinfo=timezone.utc)
    ctx = store.transaction()
    tx = ctx.__enter__()
    tx.put_run(RunRecord('demo', 'run-crash', RunState.INITIALIZING, 1, 'c' * 64, t))
    tx.append_event(Event('run.started', 1, '00000000-0000-4000-8000-000000000099', 'core',
                          '00000000-0000-4000-8000-000000000098', None, t,
                          {'revision': 1, 'status': 'INITIALIZING', 'contract_hash': 'c' * 64},
                          project_id='demo', run_id='run-crash', stream_id='project:demo', sequence=1))
    tx.set_project_revision('demo', 1)
    if mode == 'commit':
        ctx.__exit__(None, None, None)
    os._exit(7)                     # hard exit: no cleanup, no rollback, no close
''')


def child(db, mode, **kw):
    return subprocess.run([sys.executable, '-I', '-c', CHILD, str(ROOT / 'src'), str(db), mode],
                          capture_output=True, text=True, timeout=60, **kw)


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class DurabilityTests(unittest.TestCase):
    def test_pragmas_and_schema(self):
        s = SQLiteStore(temp_db(self))
        self.addCleanup(s.close)
        c = s._conn
        self.assertEqual(c.execute('PRAGMA journal_mode').fetchone()[0], 'wal')
        self.assertEqual(c.execute('PRAGMA synchronous').fetchone()[0], 2)            # FULL
        self.assertEqual(c.execute('PRAGMA foreign_keys').fetchone()[0], 1)
        self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
        self.assertEqual(s.integrity_check(), ('ok', []))

    def test_restart_keeps_state_receipts_and_event_order(self):            # COM-001 across a restart
        db = temp_db(self)
        r = tc.Rig(SQLiteStore(db), dump)
        first = r.start()
        run_id = first.result['run_id']
        r.approve(run_id)
        before = dump(r.store)
        r.store.close()
        store = SQLiteStore(db)
        self.addCleanup(store.close)
        r2 = tc.Rig.__new__(tc.Rig)                                 # reuse clock/ids; projects already registered
        r2.store, r2._snapshot, r2.clock, r2.ids = store, dump, r.clock, r.ids
        r2.core = tc.CoreFacade(tc.core_registry(), store, r.clock, r.ids, tc.STATE, lambda: cf.CONFIG_HASH)
        self.assertEqual(dump(store), before)
        again = r2.start()                                          # lost reply, retried after restart
        self.assertEqual((again.status, again.receipt_id, again.result['run_id']),
                         (ResultStatus.ACCEPTED, first.receipt_id, run_id))
        evs = r2.core.events(tc.OWNER, 'project:demo', 0, 100)
        self.assertEqual([(e.sequence, e.topic) for e in evs], [(1, 'run.started'), (2, 'approval.granted')])
        self.assertEqual(evs[0].payload['contract_hash'], tc.H)
        st = r2.core.query(Query('run.get_status', 1, r.ids(), r.ids(), tc.OWNER, 'demo', {}, run_id))
        self.assertEqual(st.result['state'], 'INITIALIZING')

    def test_crash_mid_transaction_leaves_nothing(self):
        db = temp_db(self)
        with SQLiteStore(db) as s:
            s.register_project('demo')
            before = dump(s)
        res = child(db, 'crash')
        self.assertEqual(res.returncode, 7, res.stderr)
        with SQLiteStore(db) as s:
            self.assertEqual(dump(s), before)
            self.assertEqual(s.integrity_check(), ('ok', []))

    def test_committed_work_survives_a_hard_exit(self):
        db = temp_db(self)
        with SQLiteStore(db) as s:
            s.register_project('demo')
        res = child(db, 'commit')
        self.assertEqual(res.returncode, 7, res.stderr)
        with SQLiteStore(db) as s:
            with s.read() as r:
                self.assertEqual(r.get_run('demo', 'run-crash').state.value, 'INITIALIZING')
                self.assertEqual(r.last_sequence('project:demo'), 1)
                self.assertEqual(r.project_revision('demo'), 1)
            self.assertEqual(s.integrity_check(), ('ok', []))

    def test_single_owner_process(self):
        db = temp_db(self)
        s = SQLiteStore(db)
        with self.assertRaises(ContractError) as cm:
            SQLiteStore(db)                                         # same process, second owner
        self.assertEqual(cm.exception.reason, 'store_locked')
        res = child(db, 'try')                                      # another process
        self.assertNotEqual(res.returncode, 0)
        self.assertIn('store_locked', res.stderr)
        s.close()
        self.assertEqual(child(db, 'try').returncode, 0, 'lock released on close')
        holder = subprocess.Popen([sys.executable, '-I', '-c', CHILD, str(ROOT / 'src'), str(db), 'hold'],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(holder.stdout.readline().strip(), 'locked')
            with self.assertRaises(ContractError):
                SQLiteStore(db)
        finally:
            holder.stdin.close()
            holder.wait(30)
            holder.stdout.close()
        SQLiteStore(db).close()                                    # owner exited: lock is free again

    def test_transactions_reserve_the_write_lock_up_front(self):
        """BEGIN IMMEDIATE: the writer holds the write lock from the start of the transaction, so no other
        connection can interleave a write and no read-to-write lock upgrade can deadlock."""
        db = temp_db(self)
        s = SQLiteStore(db)
        self.addCleanup(s.close)
        other = sqlite3.connect(str(db), timeout=0, isolation_level=None)
        self.addCleanup(other.close)
        with s.transaction():
            with self.assertRaises(sqlite3.OperationalError):
                other.execute('BEGIN IMMEDIATE')                    # before the store has written anything
            self.assertEqual(other.execute('SELECT count(*) FROM project').fetchone(), (0,))   # WAL reads still work
        other.execute('BEGIN IMMEDIATE')
        other.execute('ROLLBACK')

    def test_history_is_append_only_in_the_database(self):
        r = sqlite_rig(self)
        run_id = r.start().result['run_id']
        r.approve(run_id)
        c = r.store._conn
        for sql in ("UPDATE event_journal SET topic='gate.passed'", 'DELETE FROM event_journal',
                    "UPDATE command_receipt SET digest='%s'" % ('0' * 64), 'DELETE FROM command_receipt',
                    "UPDATE run_approval SET candidate_sha='%s'" % ('b' * 40), 'DELETE FROM run_approval',
                    "UPDATE run SET contract_hash='%s'" % ('d' * 64)):
            with self.subTest(sql):
                with self.assertRaises(sqlite3.IntegrityError):
                    c.execute(sql)

    def test_schema_versions_and_foreign_databases(self):
        db = temp_db(self)
        SQLiteStore(db).close()
        raw = sqlite3.connect(str(db))
        raw.execute('PRAGMA user_version=%d' % (SCHEMA_VERSION + 1))
        raw.commit()
        raw.close()
        with self.assertRaises(ContractError) as cm:
            SQLiteStore(db)
        self.assertEqual(cm.exception.reason, 'schema_too_new')
        moved = db.with_name('moved.sqlite3')                       # Windows refuses this while a handle leaks
        os.replace(db, moved)
        os.replace(moved, db)
        raw = sqlite3.connect(str(db))
        raw.execute('PRAGMA user_version=%d' % SCHEMA_VERSION)
        raw.commit()
        raw.close()
        SQLiteStore(db).close()                                     # the failed open released the owner lock
        foreign = temp_db(self, 'other.sqlite3')
        raw = sqlite3.connect(str(foreign))
        raw.execute('CREATE TABLE notes(x)')
        raw.commit()
        raw.close()
        with self.assertRaises(ContractError) as cm:
            SQLiteStore(foreign)
        self.assertEqual(cm.exception.reason, 'unknown_database')
        for bad in ('relative.sqlite3', str(foreign.with_suffix('.db'))):
            with self.assertRaises(ContractError):
                SQLiteStore(bad)
        SQLiteStore(foreign.with_name('fresh.sqlite3')).close()      # lock released after failed opens too


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class CompositionRootTests(unittest.TestCase):
    def test_build_core_end_to_end(self):
        base = Path(tempfile.mkdtemp(prefix='mtac core ทดสอบ '))
        self.addCleanup(shutil.rmtree, base, True)
        roots = Roots(app_dir=ROOT / 'src' / 'mtac', config_dir=base / 'config', data_dir=base / 'data',
                      cache_dir=base / 'cache', logs_dir=base / 'logs', temp_dir=base / 'tmp',
                      workspace_root=base / 'ws')
        platform = bootstrap.build_platform(roots)
        first = bootstrap.build_core(platform)
        self.assertEqual(first.store.path, platform.paths.database_path())
        first.store.register_project('demo')
        contract = cf.register_demo(first.store, 'demo', platform.config.load().hash)
        first.store.close()
        core = bootstrap.build_core(platform)                       # identities now scoped to 'demo'
        self.addCleanup(core.store.close)
        res = core.facade.dispatch(tc.Command('run.start', 1, bootstrap.new_uuid(), bootstrap.new_uuid(), tc.OWNER,
                                              'demo', {'contract_hash': contract, 'expected_revision': 0,
                                                       'idempotency_key': 'k-1'}, 0, 'k-1'))
        self.assertEqual(res.status, ResultStatus.ACCEPTED, res.error)
        run_id = res.result['run_id']
        ok = core.facade.dispatch(tc.Command(
            'approval.submit', 1, bootstrap.new_uuid(), bootstrap.new_uuid(), tc.OWNER, 'demo',
            {'candidate_sha': tc.SHA_A, 'policy_hash': tc.P1, 'expires_at': '2999-01-01T00:00:00Z',
             'expected_revision': 1, 'idempotency_key': 'a-1'}, 1, 'a-1', run_id))
        self.assertEqual(ok.status, ResultStatus.SUCCEEDED, ok.error)
        tc.record_candidate(core.facade, bootstrap.new_uuid, run_id, tc.SHA_A)
        verifier = tc.Caller('core.verifier', frozenset({tc.Role.TRUSTED_VERIFIER}), frozenset({'demo'}))
        core.facade.publish(verifier, 'test.completed', 'demo', run_id, tc.completed(tc.SHA_A, contract=contract),
                            bootstrap.new_uuid())
        passed, reason, seq = core.governor.decide_gate('demo', run_id, tc.SHA_A, tc.P1, bootstrap.new_uuid())
        self.assertEqual((passed, reason, seq), (True, None, 6))     # + candidate.created, evidence.recorded
        self.assertTrue(core.facade.events(tc.OWNER, 'project:demo', 0, 10)[0].timestamp.tzinfo)
        with self.assertRaises(ContractError):
            bootstrap.build_core(platform)                          # one owner per database
        self.assertFalse((base / 'ws').exists())                    # building the core creates no workspace
        self.assertIn('run.start', core.registry.names())


if __name__ == '__main__':
    unittest.main()
