"""Draft policy consistency only; no actual authorization or provider calls."""
import json
import unittest
from pathlib import Path

P = json.loads(Path(__file__).with_name('studio-policy.json').read_text())


class StudioPolicyChecks(unittest.TestCase):
    def test_primary_preserved(self):
        self.assertEqual(P['mandatory_initial_agent'], 'codex')
        self.assertEqual([k for k, v in P['profiles'].items() if v['qualification'] == 'P01_REQUIRED'], ['codex'])

    def test_ports_distinct(self):
        self.assertEqual(P['profiles']['codex']['port'], 'AgentPort')
        self.assertEqual(P['profiles']['claude_code']['port'], 'AgentPort')
        self.assertEqual(P['profiles']['claude_cowork']['port'], 'ExchangePort')
        self.assertEqual(P['profiles']['openrouter']['port'], 'ModelPort')

    def test_fail_closed(self):
        self.assertTrue(all(not p['enabled'] for p in P['profiles'].values()))
        self.assertEqual(set(P['capabilities']), {'SUPPORTED', 'UNSUPPORTED', 'UNKNOWN'})
        self.assertFalse(P['automatic_paid_fallback'])

    def test_gate_and_release(self):
        self.assertEqual(P['mandatory_gate_accepted_status'], ['PASS'])
        self.assertEqual(set(P['mandatory_gate_rejected_status']), {'UNKNOWN', 'NOT_RUN', 'BLOCKED', 'FAIL', 'SKIPPED', 'QUARANTINED'})
        self.assertTrue(P['human_release_required'])

    def test_external_authority(self):
        self.assertEqual(set(P['external_forbidden_authority']), {'gate.passed', 'oracle.write', 'credentials.read', 'database.write', 'remote.publish', 'release.approve'})
        self.assertEqual(P['max_active_developer_workers'], 1)
        self.assertEqual(P['max_attempts'], 3)


if __name__ == '__main__':
    unittest.main(verbosity=2)
