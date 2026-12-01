"""WP-P03-06 headless CLI (AES-001 headless parity, AES-008 BAT-01/02): exit codes, JSON output, OS-identity caller,
CLI == direct ApplicationPort results, and the real run-cli.bat wrapper. In-process sessions use the memory store;
the subprocess check uses `version` only, so the real LocalAppData state is never touched."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(HERE))

import contract_fixtures as cf                                                             # noqa: E402
import test_core as tc                                                                     # noqa: E402
import mtac                                                                                # noqa: E402
from mtac import bootstrap                                                                 # noqa: E402
from mtac.infrastructure.memory_store import MemoryStore                                   # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                   # noqa: E402
from mtac.ports.messages import ContractError, ResultStatus, Role                         # noqa: E402
from mtac.shells import cli                                                                # noqa: E402

WINDOWS = os.name == 'nt'
OWNER_SID = 'S-1-5-21-1000000000-2000000000-3000000000-1001'
AGENT_SID = 'S-1-5-21-1000000000-2000000000-3000000000-1002'


class Session:
    """open_session double over a test rig; counts closes."""

    def __init__(self, rig, caller=tc.OWNER):
        self.rig, self.caller, self.closed = rig, caller, 0

    def __call__(self):
        def close():
            self.closed += 1
        return self.rig.core, self.caller, self.rig.ids, close


def run(argv, session):
    out = io.StringIO()
    code = cli.main(argv, session, out)
    text = out.getvalue()
    return code, (json.loads(text) if text.strip() else None), text


def start_args(rev=0, key='k-1', contract=None):
    return ['run', 'start', '--project', 'demo', '--contract', contract or tc.H, '--expected-revision', str(rev),
            '--key', key]


class CliTests(unittest.TestCase):
    def setUp(self):
        self.rig = tc.Rig()
        self.session = Session(self.rig)

    def test_exit_codes_and_json(self):
        code, obj, _ = run(start_args(), self.session)
        self.assertEqual((code, obj['status']), (0, 'ACCEPTED'))
        run_id = obj['result']['run_id']
        code, obj, _ = run(start_args(rev=0, key='k-2'), self.session)
        self.assertEqual((code, obj['status'], obj['error']['code']), (3, 'REJECTED', 'revision.stale'))
        code, obj, _ = run(['run', 'status', '--project', 'demo', '--run', run_id], self.session)
        self.assertEqual((code, obj['result']['state'], obj['as_of_sequence']), (0, 'INITIALIZING', 1))
        code, obj, _ = run(['receipt', '--project', 'demo', '--topic', 'run.start', '--key', 'k-1'], self.session)
        self.assertEqual((code, obj['result']['result']['run_id']), (0, run_id))
        code, obj, _ = run(['approve', '--project', 'demo', '--run', run_id, '--candidate', tc.SHA_A, '--policy',
                            tc.P1, '--expires', '2999-01-01T00:00:00Z', '--expected-revision', '1', '--key', 'a-1'],
                           self.session)
        self.assertEqual((code, obj['status']), (0, 'SUCCEEDED'))
        code, obj, _ = run(['events', '--project', 'demo'], self.session)
        self.assertEqual([e['topic'] for e in obj['events']], ['run.started', 'approval.granted'])
        self.assertEqual(obj['events'][0]['sequence'], 1)
        code, obj, _ = run(['events', '--project', 'demo', '--limit', '0'], self.session)
        self.assertEqual((code, obj['error']['code']), (3, 'events.invalid_range'))
        self.assertEqual(self.session.closed, 7)                       # every session closed

    def test_usage_errors_open_nothing(self):
        for argv in ([], ['run'], ['run', 'frobnicate'], ['run', 'start', '--project', 'demo'],
                     start_args()[:-2] + ['--key'], ['run', 'start', '--project', 'demo', '--contract', 'x',
                                                     '--expected-revision', 'one', '--key', 'k']):
            with self.subTest(argv):
                self.assertEqual(run(argv, self.session)[0], 2)
        self.assertEqual(self.session.closed, 0)
        code, obj, _ = run(['version'], self.session)
        self.assertEqual((code, obj['protocol'], self.session.closed), (0, '1.0', 0))   # version opens no state

    def test_headless_parity_cli_equals_direct_port_call(self):          # AES-001 headless parity
        direct_rig = tc.Rig()
        direct = direct_rig.core.dispatch(direct_rig.cmd())            # same ids consumed in the same order
        code, obj, _ = run(start_args(), self.session)
        self.assertEqual((obj['status'], obj['result'], obj['receipt_id']),
                         (direct.status.value, dict(direct.result), direct.receipt_id))
        def journal(rig):
            return [(e.sequence, e.topic, dict(e.payload)) for e in rig.core.events(tc.OWNER, 'project:demo', 0, 9)]
        self.assertEqual(journal(self.rig), journal(direct_rig))

    def test_failures_are_safe(self):
        def locked():
            raise ContractError('store_locked', 'path')
        code, obj, text = run(start_args(), locked)
        self.assertEqual((code, obj['error']['code']), (6, 'store.store_locked'))

        class Broken(Session):
            def __call__(self):
                app, caller, ids, close = super().__call__()

                class Boom:
                    def dispatch(self, c):
                        raise RuntimeError('C:\\secret\\path token=abc')
                return Boom(), caller, ids, close
        s = Broken(self.rig)
        code, obj, text = run(start_args(), s)
        self.assertEqual((code, obj['error']['code'], s.closed), (4, 'cli.internal_error', 1))
        self.assertNotIn('secret', text)
        self.assertNotIn('Traceback', text)

    def test_unknown_outcome_has_its_own_exit_code(self):
        """UNKNOWN means 'reconcile first' (MT-CP §3); scripts must be able to tell it from success and failure."""
        from mtac.ports.messages import CommandResult

        class Unknown(Session):
            def __call__(self):
                app, caller, ids, close = super().__call__()

                class App:
                    def dispatch(self, c):
                        return CommandResult(c.command_id, c.correlation_id, ResultStatus.UNKNOWN)
                return App(), caller, ids, close
        code, obj, _ = run(start_args(), Unknown(self.rig))
        self.assertEqual((code, obj['status']), (5, 'UNKNOWN'))

    def test_unicode_key_round_trips_as_utf8_json(self):
        code, obj, text = run(start_args(key='คำสั่ง-ทดสอบ'), self.session)
        self.assertEqual(code, 0)
        code, obj, text = run(['receipt', '--project', 'demo', '--topic', 'run.start', '--key', 'คำสั่ง-ทดสอบ'],
                              self.session)
        self.assertEqual(code, 0)
        self.assertIn('INITIALIZING', text)


class IdentityTests(unittest.TestCase):                                         # the CLI identity boundary
    def core_with(self, store):
        store.register_project('demo')
        cf.register_demo(store, 'demo')
        rig = tc.Rig.__new__(tc.Rig)
        rig.store, rig.clock, rig.ids = store, tc.Clock(), tc.Ids()
        rig.core = tc.CoreFacade(tc.core_registry(), store, rig.clock, rig.ids, tc.STATE, lambda: cf.CONFIG_HASH)
        owner = store.claim_owner(OWNER_SID)
        return rig, bootstrap.Core(rig.core, None, None, store, None, frozenset(store.project_ids()), owner)

    def test_owner_account_is_owner_other_accounts_are_agents(self):
        rig, core = self.core_with(MemoryStore())
        owner = bootstrap.local_caller(core, OWNER_SID)
        agent = bootstrap.local_caller(core, AGENT_SID)
        self.assertEqual((owner.roles, owner.projects), (bootstrap.OWNER_ROLES, frozenset({'demo'})))
        self.assertEqual((agent.roles, agent.projects), (frozenset({Role.AGENT}), frozenset()))
        code, obj, _ = run(start_args(), Session(rig, agent))
        self.assertEqual((code, obj['error']['code']), (3, 'auth.denied'))
        code, obj, _ = run(['events', '--project', 'demo'], Session(rig, agent))
        self.assertEqual((code, obj['error']['code']), (3, 'auth.denied'))
        self.assertEqual(run(start_args(), Session(rig, owner))[0], 0)

    @unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
    def test_first_owner_wins_and_is_durable(self):
        d = Path(tempfile.mkdtemp(prefix='mtac owner ทดสอบ '))
        self.addCleanup(shutil.rmtree, d, True)
        db = d / 'state.sqlite3'
        with SQLiteStore(db) as s:
            self.assertEqual(s.claim_owner(OWNER_SID), OWNER_SID)
            self.assertEqual(s.claim_owner(AGENT_SID), OWNER_SID)     # a later account cannot take over
            with self.assertRaises(ContractError):
                s.claim_owner('mtac-agent')                           # not a SID
        with SQLiteStore(db) as s:
            self.assertEqual(s.claim_owner(AGENT_SID), OWNER_SID)     # survives restart
        m = MemoryStore()
        self.assertEqual((m.claim_owner(OWNER_SID), m.claim_owner(AGENT_SID)), (OWNER_SID, OWNER_SID))

    @unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
    def test_process_sid_is_read_from_the_token(self):
        from mtac.platform.winfolders import current_user_sid
        sid = current_user_sid()
        who = subprocess.run(['whoami', '/user', '/fo', 'csv', '/nh'], capture_output=True, text=True)
        self.assertEqual(who.stdout.strip().split(',')[-1].strip('"'), sid)


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class RealWrapperTests(unittest.TestCase):                                      # BAT-01 for run-cli.bat
    def bat(self, *args):
        line = '""%s" %s"' % (ROOT / 'run-cli.bat', ' '.join('"%s"' % a for a in args))
        return subprocess.run('cmd /d /s /c ' + line, cwd=os.environ.get('SystemRoot'), capture_output=True,
                              encoding='utf-8', errors='replace', timeout=120)

    def test_version_and_usage_through_the_real_wrapper(self):
        if not (ROOT / '.venv' / 'Scripts' / 'python.exe').exists():
            self.skipTest('needs the repo .venv (setup.bat)')
        r = self.bat('version')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)['mtac'], mtac.__version__)
        self.assertEqual(self.bat('run', 'ไม่มีคำสั่งนี้').returncode, 2)
        self.assertEqual(self.bat('--help').returncode, 0)


if __name__ == '__main__':
    unittest.main()
