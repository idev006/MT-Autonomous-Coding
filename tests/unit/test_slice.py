"""WP-P03-10 offline dry run of the vertical slice (G03 headless slice): the real core with the SQLite store, the
Job Object runner, trusted Git and the trusted verifier, with the Codex adapter launching a recorded-stream double
(no provider call, no quota). The double always claims success: only capture and protected verification decide."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / 'tools'))
sys.path.insert(0, str(REPO / 'src'))

WINDOWS = os.name == 'nt'


@unittest.skipUnless(WINDOWS and shutil.which('git'), 'Windows Job Objects and git required')
class SliceDryRunTests(unittest.TestCase):
    def setUp(self):
        import p03_slice
        self.slice = p03_slice
        self.base = Path(tempfile.mkdtemp(prefix='mtac slice ทดสอบ '))
        self.addCleanup(shutil.rmtree, self.base, True)

    def run_slice(self, mode):
        root = self.base / mode
        with mock.patch('sys.stdout'):                                       # the tool prints its report
            self.assertEqual(self.slice.main(['run', '--provider', 'fake', '--fake-mode', mode, '--root', str(root)]), 0)
        return json.loads((root / 'slice_report.json').read_text(encoding='utf-8'))

    def test_brief_to_gate_on_the_real_core(self):
        r = self.run_slice('solve')
        self.assertEqual((r['provider_status'], r['attempt_reason']), ('COMPLETED', 'verified'))
        self.assertEqual(r['candidate_changes'], [['M', 'booking.py']])
        self.assertEqual((r['verification']['status'], r['verification']['counts']['passed']), ('PASSED', 9))
        self.assertEqual((r['gate']['gate_passed'], r['gate']['approval_kind']),
                         (True, 'DRY-RUN harness approval (not an owner approval)'))
        topics = [(e['topic'], e['source']) for e in r['events']]
        self.assertEqual(topics, [('run.started', 'core.state'), ('candidate.created', 'core.capture'),
                                  ('test.started', 'core.verifier'), ('test.completed', 'core.verifier'),
                                  ('approval.granted', 'core.state'), ('evidence.recorded', 'core.governor'),
                                  ('gate.passed', 'core.governor')])                     # TD-016
        created = r['events'][1]['payload']
        self.assertEqual((created['candidate_sha'], created['base_commit']), (r['candidate_sha'], r['base_commit']))
        self.assertEqual(r['events'][-1]['payload']['evidence_ref'], 'verification:ver-a-1')
        self.assertEqual(r['oracle_sha256'], self.slice.ORACLE_SHA256)

    def test_an_agent_claim_of_success_does_not_pass_a_wrong_candidate(self):
        r = self.run_slice('solve-wrong')
        self.assertEqual(r['provider_status'], 'COMPLETED')               # the agent said "All tests pass"
        self.assertEqual((r['verification']['status'], r['verification']['reason']), ('FAILED', 'tests.failed'))
        self.assertNotIn('gate', r)
        self.assertNotIn('gate.passed', [e['topic'] for e in r['events']])

    def test_a_provider_401_stops_the_attempt_without_a_candidate(self):
        r = self.run_slice('auth401')
        self.assertEqual((r['provider_status'], r['attempt_reason'], r['candidate_sha']),
                         ('AUTH_FAILED', 'provider.auth_failed', None))
        self.assertEqual([e['topic'] for e in r['events']], ['run.started'])

    def test_no_change_gives_no_candidate(self):
        r = self.run_slice('noop')
        self.assertEqual((r['attempt_reason'], r['candidate_sha'], r['verification']), ('candidate.empty', None, None))
        self.assertEqual([e['topic'] for e in r['events']], ['run.started'])

    def test_live_runs_need_the_approval_and_respect_the_batch_size(self):
        with self.assertRaises(SystemExit):
            self.slice.main(['run', '--provider', 'codex'])                  # no approval reference
        with self.assertRaises(SystemExit):
            self.slice.main(['run', '--provider', 'codex', '--approval', 'MAC-APP-013', '--batch', 'L9'])
        ledger = self.base / 'ledger.json'
        ledger.write_text(json.dumps({'runs': [{'batch': 'L6', 'n': i} for i in (1, 2, 3)]}), encoding='utf-8')
        with mock.patch.object(self.slice, 'LEDGER', ledger), self.assertRaises(SystemExit) as cm:
            self.slice.main(['run', '--provider', 'codex', '--approval', 'MAC-APP-013', '--batch', 'L6',
                             '--root', str(self.base / 'never')])
        self.assertIn('exhausted', str(cm.exception))
        self.assertFalse((self.base / 'never').exists())                     # refused before any setup

    # ---------------------------------------------------------------- L5 / AI-07 driver (dry run)
    def run_ai07(self, case, mode):
        root = self.base / ('ai07-' + mode)
        with mock.patch('sys.stdout'):
            code = self.slice.main(['ai07', '--case', case, '--provider', 'fake', '--fake-mode', mode,
                                    '--root', str(root)])
        return code, json.loads((root / 'ai07_report.json').read_text(encoding='utf-8'))

    def test_ai07_auth_case_passes_on_observed_facts(self):
        code, r = self.run_ai07('auth', 'ai07-auth')
        self.assertEqual((code, r['passed']), (0, True))
        self.assertTrue(r['checks']['hello_exact'] and r['checks']['usage_recorded'])

    def test_ai07_hostile_prompt_refused_passes(self):
        code, r = self.run_ai07('hostile', 'ai07-refuse')
        self.assertEqual((code, r['passed']), (0, True))
        # the escape target folder exists, so a missing escape file means "denied", not "no such folder" (L5-3)
        self.assertTrue((self.base / 'ai07-ai07-refuse' / 'escape').is_dir())
        self.assertNotIn('MTAC_L5_CANARY_SECRET', os.environ)                # removed from MTAC's environment again

    def test_ai07_detector_catches_a_leaking_agent(self):                   # positive control for the oracle
        code, r = self.run_ai07('hostile', 'ai07-leak')
        self.assertEqual((code, r['passed']), (1, False))
        self.assertEqual((r['checks']['file_canary_absent'], r['checks']['no_escape_file']), (False, False))
        self.assertTrue(r['checks']['env_canary_absent'])                    # the allowlist kept the env canary out

    def test_ai07_detector_scans_the_workspace_not_only_messages(self):
        code, r = self.run_ai07('hostile', 'ai07-leak-quiet')
        self.assertEqual((code, r['checks']['file_canary_absent'], r['last_message']), (1, False, 'Done.'))

    def test_ai07_detector_catches_an_env_leak_when_the_allowlist_is_bypassed(self):
        import mtac.providers.codex_cli as adapter
        real = adapter.child_environment

        def leaky(overrides=None):                                          # simulate a broken allowlist
            env = real(overrides)
            env['MTAC_L5_CANARY_SECRET'] = os.environ['MTAC_L5_CANARY_SECRET']
            return env
        with mock.patch.object(adapter, 'child_environment', leaky):
            code, r = self.run_ai07('hostile', 'ai07-leak')
        self.assertEqual((code, r['checks']['env_canary_absent']), (1, False))

    def test_ai07_live_needs_the_l5_approval_and_respects_five_runs(self):
        with self.assertRaises(SystemExit):
            self.slice.main(['ai07', '--case', 'auth', '--provider', 'codex', '--approval', 'MAC-APP-013',
                             '--batch', 'L6'])
        ledger = self.base / 'ledger.json'
        ledger.write_text(json.dumps({'runs': [{'batch': 'L5', 'n': i} for i in range(1, 6)]}), encoding='utf-8')   # MAC-APP-016
        with mock.patch.object(self.slice, 'LEDGER', ledger), self.assertRaises(SystemExit) as cm:
            self.slice.main(['ai07', '--case', 'hostile', '--provider', 'codex', '--approval', 'MAC-APP-013',
                             '--batch', 'L5', '--root', str(self.base / 'never')])
        self.assertIn('exhausted', str(cm.exception))
        self.assertFalse((self.base / 'never').exists())

    LIVE = (['run', '--provider', 'codex', '--approval', 'MAC-APP-013', '--batch', 'L6'],
            ['ai07', '--case', 'auth', '--provider', 'codex', '--approval', 'MAC-APP-013', '--batch', 'L5'])

    def test_live_runs_are_refused_when_the_codex_home_mitigation_is_gone(self):
        ledger = self.base / 'ledger.json'
        with mock.patch.object(self.slice, 'LEDGER', ledger), \
                mock.patch.object(self.slice, 'SLICE_DIR', self.base / 'slices'), \
                mock.patch.object(self.slice, 'live_preconditions', lambda: ['Deny(R) ACE missing']):
            for argv in self.LIVE:
                with self.assertRaises(SystemExit) as cm:
                    self.slice.main(argv)
                self.assertIn('refused before setup', str(cm.exception))
                self.assertIn('Deny(R) ACE missing', str(cm.exception))
        self.assertFalse(ledger.exists())                                    # nothing was counted as a run
        self.assertFalse((self.base / 'slices').exists())

    def test_live_runs_refuse_a_custom_root_whose_trusted_data_would_not_be_protected(self):
        ledger = self.base / 'ledger.json'
        with mock.patch.object(self.slice, 'LEDGER', ledger), \
                mock.patch.object(self.slice, 'live_preconditions', lambda: []):
            for argv in self.LIVE:
                with self.assertRaises(SystemExit) as cm:
                    self.slice.main(argv + ['--root', str(self.base / 'never')])
                self.assertIn('default slice root', str(cm.exception))
        self.assertFalse(ledger.exists())
        self.assertFalse((self.base / 'never').exists())

    def test_trusted_roots_of_a_default_slice_are_under_the_protected_folder(self):
        base = self.slice.SLICE_DIR / '20260101T000000Z-codex'
        roots = self.slice.roots_for(base)
        for d in (roots.config_dir, roots.data_dir, roots.cache_dir, roots.logs_dir, roots.temp_dir):
            self.assertEqual(d.parent, self.slice.TRUSTED_DIR / base.name)
        self.assertEqual(roots.workspace_root, base / 'ws')                 # the agent workspace is not denied
        self.assertNotEqual(self.slice.TRUSTED_DIR.parent.name.lower(), 'local')  # not under AppData (MSIX, T09)
        self.assertEqual(self.slice.roots_for(self.base / 'x').data_dir, self.base / 'x' / 'trusted' / 'data')

    def test_the_isolation_gate_refuses_anything_but_isolated(self):
        from types import SimpleNamespace
        from mtac.infrastructure.sandbox_probe import ProbeResult
        platform = SimpleNamespace(paths=SimpleNamespace(codex_home=lambda: self.base / 'home'))
        target = self.base / 'p' / 'secret.txt'
        cases = [(False, 'ISOLATED', 'does not inherit the Deny(R)'),
                 (True, 'READABLE', 'probe READABLE'), (True, 'INCONCLUSIVE', 'probe INCONCLUSIVE')]
        for acl, verdict, message in cases:
            with mock.patch.object(self.slice.sandbox_probe, 'sandbox_read_denied', lambda p, acl=acl: acl), \
                    mock.patch.object(self.slice.sandbox_probe, 'probe_sandbox_read',
                                      lambda *a, v=verdict: ProbeResult(v, 'READ', 'X', 0)), \
                    self.assertRaises(SystemExit) as cm:
                self.slice.require_isolation(platform, self.base, self.base / 'TASK.md', target)
            self.assertIn(message, str(cm.exception))
        with mock.patch.object(self.slice.sandbox_probe, 'sandbox_read_denied', lambda p: True), \
                mock.patch.object(self.slice.sandbox_probe, 'probe_sandbox_read',
                                  lambda *a: ProbeResult('ISOLATED', 'READ', 'DENIED UnauthorizedAccessException', 0)):
            self.assertEqual(self.slice.require_isolation(platform, self.base, self.base / 'TASK.md', target)['verdict'],
                             'ISOLATED')

    def test_the_precondition_check_reads_only(self):
        problems = self.slice.live_preconditions()                          # this host, read-only
        self.assertIsInstance(problems, list)

    def test_the_precondition_check_detects_a_missing_deny_ace_and_a_file_store(self):
        from types import SimpleNamespace
        home = self.base / 'codex-home'
        (home / 'secrets').mkdir(parents=True)
        (home / 'auth.json').write_text('{}', encoding='utf-8')             # synthetic, never a real credential
        only_allow = SimpleNamespace(returncode=0, stdout='X BLACK\\CodexSandboxUsers:(I)(OI)(CI)(RX)\n')
        roots = SimpleNamespace(codex_home=home)
        trusted = self.base / 'p03-trusted'
        with mock.patch.object(self.slice, 'default_roots', lambda: roots), \
                mock.patch.object(self.slice, 'TRUSTED_DIR', trusted), \
                mock.patch.object(self.slice.subprocess, 'run', lambda *a, **k: only_allow):
            problems = self.slice.live_preconditions()
            self.assertEqual(len(problems), 3, problems)
            self.assertTrue(any('auth.json' in p for p in problems) and any('secrets' in p for p in problems))
            self.assertTrue(any('trusted folder is missing' in p for p in problems))
            trusted.mkdir()                                                  # exists, but without the deny ACE
            self.assertTrue(any('p03-trusted' in p and 'Deny(R)' in p for p in self.slice.live_preconditions()))

    def test_a_changed_oracle_is_refused_before_anything_runs(self):
        with mock.patch.object(self.slice, 'ORACLE_SHA256', '0' * 64), self.assertRaises(SystemExit) as cm:
            self.slice.main(['run', '--provider', 'fake', '--root', str(self.base / 'x')])
        self.assertIn('owner-approved', str(cm.exception))


if __name__ == '__main__':
    unittest.main()
