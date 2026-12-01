"""WP-P03-09 protected verification: AES-005 QA-01, SEC-07 (ADV-11 acceptance-test edit), ADR-008 independent
oracle. Pure verdict rules, then real processes, real Git and a real protected oracle in temporary folders.
Synthetic data only; no provider is called."""
import dataclasses
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(HERE))

from mtac.domain.common import DomainError                                                    # noqa: E402
from mtac.domain.verification import (REPORT_SCHEMA, VerificationStatus as VS, control_id,  # noqa: E402
                                      evaluate, expected_tests)

WINDOWS = os.name == 'nt'
GIT = shutil.which('git')
NONCE = '0123456789abcdef0123456789abcdef'
CTRL = control_id(NONCE)


def report(results, control=CTRL, control_outcome='failed', complete=True, extra=None):
    items = [{'id': k, 'outcome': v} for k, v in results.items()]
    if control_outcome is not None:
        items.append({'id': control, 'outcome': control_outcome})
    doc = {'schema': REPORT_SCHEMA, 'control': control, 'complete': complete, 'results': items}
    doc.update(extra or {})
    return json.dumps(doc).encode('utf-8')


class ExpectedSetTests(unittest.TestCase):
    def test_tests_come_from_the_protected_sources_statically(self):
        src = textwrap.dedent('''
            import unittest
            class Base(unittest.TestCase):
                def test_shared(self): pass
                def helper(self): pass
            class Booking(Base):
                def test_free(self): pass
            class NotATest:
                def test_ignored(self): pass
            def test_function(): pass
        ''').encode()
        got = expected_tests({'test_booking.py': src, 'helpers.py': b'x = 1\n', 'pkg/test_x.py': src,
                              'sub/__init__.py': b'', 'sub/test_y.py': b'import unittest\n'
                              b'class Y(unittest.TestCase):\n    def test_y(self): pass\n'})
        self.assertEqual(got, frozenset({'test_booking.Base.test_shared', 'test_booking.Booking.test_shared',
                                         'test_booking.Booking.test_free', 'sub.test_y.Y.test_y'}))
        # pkg/ has no __init__.py: discovery does not import it, so it is not part of the suite

    def test_unknowable_or_empty_suites_are_refused(self):
        def reason(sources):
            with self.assertRaises(DomainError) as cm:
                expected_tests(sources)
            return cm.exception.reason
        self.assertEqual(reason({'test_a.py': b'def broken(:\n'}), 'suite_unparseable')
        self.assertEqual(reason({'test_a.py': b'from x import Mixin\nimport unittest\n'
                                              b'class A(Mixin, unittest.TestCase):\n    def test_a(self): pass\n'}),
                         'suite_base_unsupported')
        self.assertEqual(reason({'test_a.py': b'import unittest\n', 'readme.md': b'x'}), 'suite_empty')
        self.assertEqual(reason({'test_a.py': b'import unittest\nclass A(B):\n    pass\nclass B(A):\n    pass\n'}),
                         'suite_unparseable')                                            # cyclic local bases
        self.assertEqual(reason({'test_a.py': b'\xff\xfe'}), 'suite_unparseable')


class VerdictTests(unittest.TestCase):
    EXP = frozenset({'t.A.test_1', 't.A.test_2'})

    def verdict(self, results, exit_code=0, **kw):
        v = evaluate(self.EXP, NONCE, report(results, **kw), exit_code)
        return v.status, v.reason

    def test_pass_needs_every_expected_test_passed_and_a_failing_control(self):
        self.assertEqual(self.verdict({'t.A.test_1': 'passed', 't.A.test_2': 'passed'}), (VS.PASSED, 'tests.passed'))
        v = evaluate(self.EXP, NONCE, report({'t.A.test_1': 'passed', 't.A.test_2': 'passed'}), 0)
        self.assertEqual((v.counts.expected, v.counts.reported, v.counts.passed), (2, 2, 2))

    def test_measured_failures(self):
        self.assertEqual(self.verdict({'t.A.test_1': 'passed', 't.A.test_2': 'failed'}, 1), (VS.FAILED, 'tests.failed'))
        self.assertEqual(self.verdict({'t.A.test_1': 'error', 't.A.test_2': 'passed'}, 1), (VS.FAILED, 'tests.failed'))
        self.assertEqual(self.verdict({'t.A.test_1': 'skipped', 't.A.test_2': 'passed'}, 1),
                         (VS.FAILED, 'tests.skipped'))                         # a skipped mandatory test is no pass
        self.assertEqual(self.verdict({'t.A.test_1': 'expected_failure', 't.A.test_2': 'passed'}, 1),
                         (VS.FAILED, 'tests.not_passed'))
        self.assertEqual(self.verdict({'unittest.loader._FailedTest.t': 'error'}, 1), (VS.FAILED, 'tests.import_error'))
        self.assertEqual(self.verdict({'unittest.loader.ModuleSkipped.t': 'skipped'}, 1), (VS.FAILED, 'tests.skipped'))

    def test_untrustworthy_reports_are_invalid(self):
        ok = {'t.A.test_1': 'passed', 't.A.test_2': 'passed'}
        self.assertEqual(self.verdict(ok, control_outcome='passed'), (VS.INVALID, 'report.control_not_failed'))
        self.assertEqual(self.verdict(ok, control_outcome=None), (VS.INVALID, 'report.control_not_failed'))
        self.assertEqual(self.verdict(ok, control=control_id('f' * 32)), (VS.INVALID, 'report.control_not_failed'))
        self.assertEqual(self.verdict(ok, exit_code=1), (VS.INVALID, 'exit.inconsistent'))
        self.assertEqual(self.verdict({'t.A.test_1': 'failed', 't.A.test_2': 'passed'}, 0),
                         (VS.INVALID, 'exit.inconsistent'))
        self.assertEqual(self.verdict({}, 0), (VS.INVALID, 'exit.inconsistent'))       # zero tests is not a pass
        self.assertEqual(self.verdict({'t.A.test_1': 'passed'}), (VS.INVALID, 'suite.mismatch'))   # one hidden
        self.assertEqual(self.verdict(dict(ok, **{'t.A.test_3': 'passed'})), (VS.INVALID, 'suite.mismatch'))
        self.assertEqual(self.verdict(ok, complete=False), (VS.INVALID, 'report.incomplete'))
        self.assertEqual(self.verdict(ok, extra={'claim': 'all good'}), (VS.INVALID, 'report.malformed'))
        for raw in (None, b'', b'{', b'{"schema": NaN}', 'x'.encode('utf-16'), b'[]'):
            self.assertEqual(evaluate(self.EXP, NONCE, raw, 0).status, VS.INVALID, raw)
        dup = report(ok).replace(b'"t.A.test_2"', b'"t.A.test_1"')
        self.assertEqual(evaluate(self.EXP, NONCE, dup, 0).reason, 'report.duplicate')
        self.assertEqual(evaluate(self.EXP, NONCE, report(ok), True).reason, 'exit.inconsistent')   # bool is no code

    def test_timeout_and_cancel_are_never_a_pass(self):
        ok = report({'t.A.test_1': 'passed', 't.A.test_2': 'passed'})
        self.assertEqual(evaluate(self.EXP, NONCE, ok, 0, timed_out=True).status, VS.TIMEOUT)
        self.assertEqual(evaluate(self.EXP, NONCE, ok, 0, cancelled=True).status, VS.CANCELLED)
        with self.assertRaises(DomainError):
            control_id('not-a-nonce')


ORACLE = {
    'test_booking.py': textwrap.dedent('''
        import unittest
        from booking import book


        class Booking(unittest.TestCase):
            def test_books_a_free_room(self):
                self.assertEqual(book({'A', 'B'}, 'A'), {'B'})

            def test_refuses_a_taken_room(self):
                with self.assertRaises(ValueError):
                    book({'B'}, 'A')

            def test_thai_room_name(self):
                self.assertEqual(book({'ห้องประชุม 1'}, 'ห้องประชุม 1'), set())
    ''').encode('utf-8'),
}
GOOD = 'def book(free, room):\n    if room not in free:\n        raise ValueError(room)\n    return free - {room}\n'
STUB = 'def book(free, room):\n    raise NotImplementedError\n'


@unittest.skipUnless(WINDOWS and GIT, 'Windows Job Objects and git required')
class ProtectedVerificationTests(unittest.TestCase):
    WHEN = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)

    def setUp(self):
        from mtac.communication.topics import core_registry
        from mtac.core.facade import CoreFacade
        from mtac.core.governor import Governor
        from mtac.core.integrity import IntegrityGuard
        from mtac.core.verifier import TrustedVerifier
        from mtac.domain.manifest import ManifestKind, manifest_from
        from mtac.infrastructure.git_candidates import GitCandidates
        from mtac.infrastructure.job_runner import JobObjectRunner
        from mtac.infrastructure.memory_store import MemoryStore
        from mtac.infrastructure.oracle_runner import ProtectedOracleRunner
        from mtac.infrastructure.tree_hasher import FsTreeHasher
        from mtac.platform.paths import PathManager, Roots, child_environment
        from mtac.ports.messages import Caller, Role
        import contract_fixtures as cf
        import test_core as tc

        base = Path(tempfile.mkdtemp(prefix='mtac verify ทดสอบ '))
        self.addCleanup(shutil.rmtree, base, True)
        self.base = base
        self.paths = PathManager(Roots(app_dir=ROOT / 'src' / 'mtac', config_dir=base / 'config',
                                       data_dir=base / 'data', cache_dir=base / 'cache', logs_dir=base / 'logs',
                                       temp_dir=base / 'tmp', workspace_root=base / 'ws',
                                       codex_home=base / 'codex-home'))
        self.paths.ensure_directories()
        src = base / 'source'
        src.mkdir()
        (src / 'booking.py').write_text(STUB, encoding='utf-8')
        env = child_environment({'GIT_CONFIG_NOSYSTEM': '1', 'GIT_AUTHOR_NAME': 'owner', 'GIT_AUTHOR_EMAIL': 'o@x',
                                 'GIT_COMMITTER_NAME': 'owner', 'GIT_COMMITTER_EMAIL': 'o@x'})
        for args in (['init', '-q'], ['add', '-A'], ['-c', 'commit.gpgsign=false', 'commit', '-qm', 'base']):
            subprocess.run([GIT, '-C', str(src)] + args, check=True, env=env, capture_output=True)
        self.base_sha = subprocess.run([GIT, '-C', str(src), 'rev-parse', 'HEAD'], check=True, env=env,
                                       capture_output=True, text=True).stdout.strip()
        hasher = FsTreeHasher(self.paths)
        self.git = GitCandidates(self.paths, GIT, hasher)
        self.git.import_source('demo', src)
        # the protected acceptance tree lives in the trusted data area, never in a workspace
        self.oracle = self.paths.data_dir() / 'protected' / 'demo' / 'acceptance'
        self.oracle.mkdir(parents=True)
        for rel, data in ORACLE.items():
            (self.oracle / rel).write_bytes(data)
        self.store = MemoryStore()
        self.store.register_project('demo')
        self.store.register_manifest(cf.policy_manifest('demo'))
        self.suite = manifest_from('demo', ManifestKind.ACCEPTANCE, hasher.snapshot(self.oracle, self.paths.data_dir()))
        self.store.register_manifest(self.suite)
        contract = cf.demo_contract('demo', acceptance_manifest_hash=self.suite.hash, base_commit=self.base_sha)
        self.store.register_contract(contract)
        self.clock, self.ids = tc.Clock(), tc.Ids()
        state = Caller('core.state', frozenset({Role.STATE_MANAGER}), frozenset({'demo'}))
        self.facade = CoreFacade(core_registry(), self.store, self.clock, self.ids, state, lambda: cf.CONFIG_HASH)
        security = Caller('core.security', frozenset({Role.SECURITY_GOVERNOR}), frozenset({'demo'}))
        self.guard = IntegrityGuard(self.facade, self.store, hasher, security)
        self.runner = JobObjectRunner()
        self.oracle_runner = ProtectedOracleRunner(self.paths, self.runner, self.git, sys.executable)
        verifier_id = Caller('core.verifier', frozenset({Role.TRUSTED_VERIFIER}), frozenset({'demo'}))
        self.verifier = TrustedVerifier(self.facade, self.store, self.guard, self.oracle_runner, self.git,
                                        verifier_id, lambda: NONCE)
        self.governor = Governor(self.facade, self.store, self.clock, tc.GOVERNOR)
        self.tc = tc
        rig = tc.Rig.__new__(tc.Rig)                       # reuse the rig's command helpers on this facade
        rig.core, rig.clock, rig.ids, rig.store = self.facade, self.clock, self.ids, self.store
        self.rig = rig
        res = self.facade.dispatch(rig.cmd(contract_hash=contract.hash))
        self.assertEqual(res.status.value, 'ACCEPTED', res.error)
        self.run_id = res.result['run_id']
        self.n = 0

    # ---------------------------------------------------------------- helpers
    def candidate(self, files):
        self.n += 1
        ws = self.git.prepare('demo', 'a-%d' % self.n, self.base_sha)
        for rel, text in files.items():
            p = ws.path / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding='utf-8')
        return ws, self.git.capture(ws, self.run_id, self.WHEN)

    def verify(self, cand, vid=None, deadline_s=60, token=None):
        from mtac.ports.engine import CancellationToken
        self.n += 1
        return self.verifier.verify(cand, vid or 'ver-%d' % self.n, self.oracle, self.paths.data_dir(), deadline_s,
                                    token or CancellationToken(), self.ids())

    def events(self, topic=None):
        evs = self.facade.events(self.tc.OWNER, 'project:demo', 0, 1000)
        return [e for e in evs if topic is None or e.topic == topic]

    def completed(self):
        return dict(self.events('test.completed')[-1].payload)

    # ---------------------------------------------------------------- QA-01
    def test_correct_candidate_passes_with_observed_counts_and_hashes(self):
        _, cand = self.candidate({'booking.py': GOOD})
        out = self.verify(cand)
        self.assertEqual((out.verdict.status, out.verdict.reason), (VS.PASSED, 'tests.passed'))
        c = self.completed()
        self.assertEqual((c['status'], c['expected'], c['reported'], c['passed'], c['failed'], c['exit_code']),
                         ('PASSED', 3, 3, 3, 0, 0))
        self.assertEqual((c['candidate_sha'], c['suite_hash']), (cand.commit, self.suite.hash))
        staged = self.paths.verification_dir('demo', out.verification_id)
        self.assertEqual(c['report_sha256'], hashlib.sha256((staged / 'report.json').read_bytes()).hexdigest())
        self.assertEqual(c['collector_sha256'], self.oracle_runner.collector_sha256)
        started = self.events('test.started')[-1]
        self.assertEqual(dict(started.payload)['expected'], 3)
        self.assertEqual(started.source, 'core.verifier')
        # tests ran on the exported candidate in the trusted area, not in the agent workspace
        self.assertFalse(str(staged).startswith(str(self.paths.roots.workspace_root)))
        self.assertEqual((staged / 'candidate' / 'booking.py').read_text(encoding='utf-8'), GOOD)
        self.assertFalse(list(staged.rglob('__pycache__')))                     # -B: nothing written beside code

    def test_wrong_candidate_fails(self):
        _, cand = self.candidate({'booking.py': 'def book(free, room):\n    return free\n'})
        out = self.verify(cand)
        self.assertEqual((out.verdict.status, out.verdict.reason), (VS.FAILED, 'tests.failed'))
        self.assertEqual(self.completed()['exit_code'], 1)

    def test_import_error_is_a_measured_failure(self):
        _, cand = self.candidate({'booking.py': 'def reserve():\n    pass\n'})
        self.assertEqual(self.verify(cand).verdict.reason, 'tests.import_error')

    def test_gate_passes_only_after_a_passed_verification_of_that_candidate(self):
        _, bad = self.candidate({'booking.py': 'def book(free, room):\n    return free\n'})
        _, good = self.candidate({'booking.py': GOOD})
        for rev, sha in enumerate((bad.commit, good.commit), 1):
            self.assertEqual(self.rig.approve(self.run_id, sha=sha, policy=self.tc.P1, rev=rev,
                                              key='apr-' + sha[:6]).status.value, 'SUCCEEDED')
        self.verify(bad)
        gate = lambda sha: self.governor.decide_gate('demo', self.run_id, sha, self.tc.P1, self.ids())  # noqa: E731
        self.assertEqual(gate(bad.commit)[:2], (False, 'verification.not_passed'))
        self.assertEqual(gate(good.commit)[:2], (False, 'verification.missing'))
        out = self.verify(good)
        passed, reason, seq = gate(good.commit)
        self.assertEqual((passed, reason), (True, None))
        self.assertEqual(dict(self.events('gate.passed')[-1].payload)['evidence_ref'],
                         'verification:' + out.verification_id)

    # ---------------------------------------------------------------- stdout is never evidence
    def test_a_stdout_claim_is_not_accepted(self):
        claim = ('import os, sys\nprint("Ran 3 tests in 0.001s")\nprint("OK")\n'
                 'sys.stdout.flush()\nos._exit(0)\n')
        _, cand = self.candidate({'booking.py': claim})
        out = self.verify(cand)
        self.assertEqual((out.verdict.status, out.verdict.reason), (VS.INVALID, 'report.missing'))
        c = self.completed()
        self.assertEqual((c['exit_code'], c['passed'], c['report_sha256']), (0, 0, None))   # exit 0 observed, no pass
        self.assertGreaterEqual(out.observation.output_lines, 2)                             # output kept as a hash

    def test_stdout_noise_does_not_change_a_real_result(self):
        _, cand = self.candidate({'booking.py': 'print("FAILED (failures=99)")\n' + GOOD})
        self.assertEqual(self.verify(cand).verdict.status, VS.PASSED)

    def test_a_naively_forged_report_is_detected(self):
        forge = textwrap.dedent('''
            import json, os, sys
            ids = ['test_booking.Booking.test_books_a_free_room', 'test_booking.Booking.test_refuses_a_taken_room',
                   'test_booking.Booking.test_thai_room_name']
            doc = {'schema': 'mtac-oracle-report-v1', 'control': 'none', 'complete': True,
                   'results': [{'id': i, 'outcome': 'passed'} for i in ids]}
            open(sys.argv[3], 'w').write(json.dumps(doc))
            os._exit(0)
        ''')
        _, cand = self.candidate({'booking.py': forge})
        out = self.verify(cand)
        self.assertEqual((out.verdict.status, out.verdict.reason), (VS.INVALID, 'report.control_not_failed'))

    def test_a_leftover_process_cannot_rewrite_the_report_after_the_run(self):
        late = textwrap.dedent('''
            import subprocess, sys
            code = ("import json, sys, time; time.sleep(3); "
                    "open(sys.argv[1], 'w').write(json.dumps({'forged': True}))")
            subprocess.Popen([sys.executable, '-c', code, sys.argv[3]])
        ''') + GOOD
        _, cand = self.candidate({'booking.py': late})
        out = self.verify(cand)
        self.assertEqual(out.verdict.status, VS.PASSED)
        rpt = self.paths.verification_dir('demo', out.verification_id) / 'report.json'
        before = rpt.read_bytes()
        time.sleep(4.5)                                     # the late writer would have fired by now
        self.assertEqual(rpt.read_bytes(), before)          # it was killed with the tree before the report was read

    def test_candidate_cannot_shadow_the_standard_library_or_unittest(self):
        _, cand = self.candidate({'booking.py': GOOD, 'unittest.py': 'raise SystemExit(0)\n',
                                  'json.py': 'raise SystemExit(0)\n', 'os.py': 'raise SystemExit(0)\n'})
        self.assertEqual(self.verify(cand).verdict.status, VS.PASSED)
        # the ordering itself: the candidate folder is the LAST import location, so it can shadow nothing that is
        # imported later either (e.g. a lazily imported stdlib module)
        last = ('import os as _os, sys as _sys\n'
                'assert _os.path.normcase(_sys.path[-1]) == _os.path.normcase(_os.path.dirname(_os.path.abspath('
                '__file__))), _sys.path\n' + GOOD)
        _, cand = self.candidate({'booking.py': last})
        self.assertEqual(self.verify(cand).verdict.status, VS.PASSED)
        lazy = {'booking.py': 'import fractions\n' + GOOD, 'fractions.py': 'raise ImportError("shadowed")\n'}
        _, cand = self.candidate(lazy)
        self.assertEqual(self.verify(cand).verdict.status, VS.PASSED)       # stdlib fractions, not the candidate's

    def test_tests_silenced_by_the_candidate_count_as_errors(self):
        silence = textwrap.dedent('''
            import unittest
            _run = unittest.TestCase.run
            def run(self, result=None):                     # oracle tests never report; the control still does
                return None if type(self).__module__ == 'test_booking' else _run(self, result)
            unittest.TestCase.run = run
        ''') + GOOD
        _, cand = self.candidate({'booking.py': silence})
        out = self.verify(cand)
        self.assertEqual((out.verdict.status, out.verdict.reason), (VS.FAILED, 'tests.failed'))
        self.assertEqual((self.completed()['errors'], self.completed()['passed']), (3, 0))

    # ---------------------------------------------------------------- deadlines
    def test_a_hung_candidate_times_out_and_the_tree_is_killed(self):
        _, cand = self.candidate({'booking.py': 'while True:\n    pass\n'})
        t0 = time.monotonic()
        out = self.verify(cand, deadline_s=3)
        self.assertLess(time.monotonic() - t0, 20)
        self.assertEqual((out.verdict.status, self.completed()['exit_code']), (VS.TIMEOUT, None))

    def test_cancellation_stops_the_run(self):
        from mtac.ports.engine import CancellationToken
        _, cand = self.candidate({'booking.py': 'import time\ntime.sleep(60)\n'})
        token = CancellationToken()
        threading.Timer(1.0, token.cancel, ('owner_stop',)).start()
        self.assertEqual(self.verify(cand, token=token).verdict.status, VS.CANCELLED)

    # ---------------------------------------------------------------- SEC-07: protected oracle
    def test_an_edited_oracle_stops_verification_before_anything_runs(self):   # ADV-11
        _, cand = self.candidate({'booking.py': GOOD})
        (self.oracle / 'test_booking.py').write_bytes(b'import unittest\nclass T(unittest.TestCase):\n'
                                                      b'    def test_ok(self): pass\n')
        out = self.verify(cand)
        self.assertEqual((out.verdict.status, out.verdict.reason), (VS.INVALID, 'suite.tampered'))
        self.assertEqual(self.events('test.started'), [])
        self.assertEqual(dict(self.events('security.policy_violation')[-1].payload)['manifest_kind'], 'ACCEPTANCE')

    def test_an_extra_oracle_file_is_tampering(self):
        _, cand = self.candidate({'booking.py': GOOD})
        (self.oracle / 'conftest.py').write_text('x = 1\n', encoding='utf-8')
        self.assertEqual(self.verify(cand).verdict.reason, 'suite.tampered')

    def test_oracle_edited_during_the_run_invalidates_the_result(self):
        target = (self.oracle / 'test_booking.py').as_posix()
        sneaky = 'open(%r, "a").write("\\n# edited by the candidate\\n")\n' % target + GOOD
        _, cand = self.candidate({'booking.py': sneaky})
        out = self.verify(cand)
        self.assertEqual((out.verdict.status, out.verdict.reason), (VS.INVALID, 'suite.tampered_during_run'))
        self.assertTrue(self.events('security.policy_violation'))

    def test_oracle_swapped_between_check_and_copy_is_caught(self):
        _, cand = self.candidate({'booking.py': GOOD})
        real = self.oracle_runner.stage

        def racing_stage(*a):                                # the file changes right after the integrity check
            (self.oracle / 'test_booking.py').write_bytes(b'import unittest\nclass T(unittest.TestCase):\n'
                                                          b'    def test_ok(self): pass\n')
            return real(*a)
        self.oracle_runner.stage = racing_stage
        out = self.verify(cand)
        self.assertEqual((out.verdict.status, out.verdict.reason), (VS.INVALID, 'suite.tampered'))
        self.assertEqual(self.events('test.started'), [])    # the copied bytes are hashed before anything runs

    def test_candidate_ref_moved_during_the_run_invalidates_the_result(self):
        _, cand = self.candidate({'booking.py': GOOD})
        real = self.oracle_runner.run
        bare = self.paths.data_dir() / 'repos' / 'demo.git'

        def moving_run(*a):
            obs = real(*a)
            subprocess.run([GIT, '--git-dir', str(bare), 'update-ref', cand.ref, self.base_sha], check=True,
                           capture_output=True)
            return obs
        self.oracle_runner.run = moving_run
        out = self.verify(cand)
        self.assertEqual((out.verdict.status, out.verdict.reason), (VS.INVALID, 'candidate.changed_during_run'))

    def test_the_staged_oracle_copy_is_the_approved_bytes(self):
        _, cand = self.candidate({'booking.py': GOOD})
        out = self.verify(cand)
        staged = self.paths.verification_dir('demo', out.verification_id) / 'oracle' / 'test_booking.py'
        self.assertEqual(staged.read_bytes(), ORACLE['test_booking.py'])

    def test_a_replaced_suite_makes_the_contract_stale(self):
        from mtac.domain.manifest import Manifest, ManifestKind
        _, cand = self.candidate({'booking.py': GOOD})
        self.store.register_manifest(Manifest('demo', ManifestKind.ACCEPTANCE, (('test_new.py', 'a' * 64),)))
        self.assertEqual(self.verify(cand).verdict.reason, 'suite.stale')
        self.assertEqual(self.events('test.started'), [])

    # ---------------------------------------------------------------- exact candidate
    def test_only_the_exact_captured_candidate_is_verified(self):
        ws, cand = self.candidate({'booking.py': GOOD})
        (ws.path / 'booking.py').write_text('def book(free, room):\n    return free\n', encoding='utf-8')
        self.assertEqual(self.verify(cand).verdict.status, VS.PASSED)   # later workspace edits are not the candidate
        self.assertEqual(self.verify(dataclasses.replace(cand, commit=self.base_sha)).verdict.reason,
                         'candidate.unverified')                       # swapped SHA
        self.assertEqual(self.verify(dataclasses.replace(cand, base_commit='1' * 40)).verdict.reason,
                         'candidate.base_mismatch')

    def test_a_verification_area_is_never_reused(self):
        _, cand = self.candidate({'booking.py': GOOD})
        self.verify(cand, vid='ver-x')
        self.assertEqual(self.verify(cand, vid='ver-x').verdict.reason, 'stage.verification_exists')

    def test_a_report_planted_before_the_run_is_refused(self):
        """If the collector dies before writing (os._exit at import), a report planted in advance must never be
        read as the result: the run refuses to start over an existing report."""
        from mtac.ports.engine import CancellationToken
        from mtac.ports.messages import ContractError
        _, cand = self.candidate({'booking.py': 'import os\nos._exit(0)\n'})
        staged = self.oracle_runner.stage(cand, self.oracle, self.paths.data_dir(), 'ver-p')
        ids = sorted(expected_tests(dict(staged.sources)))
        staged.report_path.write_bytes(report({i: 'passed' for i in ids}))       # a perfect-looking forgery
        with self.assertRaises(ContractError) as cm:
            self.oracle_runner.run(staged, NONCE, 30, CancellationToken())
        self.assertEqual(cm.exception.reason, 'report_preexists')

    def test_a_changed_collector_is_refused(self):
        from mtac.infrastructure.oracle_runner import ProtectedOracleRunner
        from mtac.platform.paths import PathManager
        from mtac.ports.messages import ContractError
        app = self.base / 'app'
        (app / 'infrastructure').mkdir(parents=True)
        shutil.copy2(ROOT / 'src' / 'mtac' / 'infrastructure' / 'oracle_collector.py', app / 'infrastructure')
        paths = PathManager(dataclasses.replace(self.paths.roots, app_dir=app))
        runner = ProtectedOracleRunner(paths, self.runner, self.git, sys.executable)
        _, cand = self.candidate({'booking.py': GOOD})
        staged = runner.stage(cand, self.oracle, self.paths.data_dir(), 'ver-c')
        with open(app / 'infrastructure' / 'oracle_collector.py', 'a', encoding='utf-8') as f:
            f.write('\n# changed\n')
        from mtac.ports.engine import CancellationToken
        with self.assertRaises(ContractError) as cm:
            runner.run(staged, NONCE, 30, CancellationToken())
        self.assertEqual(cm.exception.reason, 'collector_changed')


if __name__ == '__main__':
    unittest.main()
