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
                                  ('approval.granted', 'core.state'), ('gate.passed', 'core.governor')])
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

    def test_a_changed_oracle_is_refused_before_anything_runs(self):
        with mock.patch.object(self.slice, 'ORACLE_SHA256', '0' * 64), self.assertRaises(SystemExit) as cm:
            self.slice.main(['run', '--provider', 'fake', '--root', str(self.base / 'x')])
        self.assertIn('owner-approved', str(cm.exception))


if __name__ == '__main__':
    unittest.main()
