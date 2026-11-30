"""Draft declaration checks only; not actual import or security fitness tests."""
import json
import unittest
from pathlib import Path

P = json.loads(Path(__file__).with_name('engine-boundaries.json').read_text())
S = json.loads(Path(__file__).with_name('studio-policy.json').read_text())


class BoundaryChecks(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual(P['logical_tiers'], ['shell', 'communication', 'core', 'ports', 'engines', 'adapters', 'platform'])
        self.assertEqual(len(set(P['engine_internal_tiers'])), 4)

    def test_shell(self):
        self.assertEqual(P['client_entry'], 'ApplicationPort')
        self.assertTrue({'desktop', 'cli', 'headless'} <= set(P['clients']))
        self.assertTrue({'database', 'git', 'provider', 'engine_concrete', 'process_runner', 'gate_authority'} <= set(P['shell_forbidden']))
        self.assertEqual((P['ui_close'], P['ui_stop']), ('detach', 'request_cancel'))

    def test_engine(self):
        self.assertEqual(P['engine_required_ports'], ['describe', 'execute'])
        self.assertEqual(set(P['engine_optional_ports']), {'ManagedLifecycle', 'CancellableExecution', 'HealthProvider'})
        self.assertIn('Qt', P['core_forbidden'])
        self.assertIn('peer_engine_concrete', P['engine_forbidden'])

    def test_authority(self):
        self.assertEqual(P['state_writer'], 'trusted_core')
        self.assertEqual(P['acceptance_authority'], 'policy_governor')
        self.assertFalse(P['remote_listener_v1'])
        self.assertEqual(P['max_active_developer_workers'], S['max_active_developer_workers'])
        self.assertTrue({'gate_authority', 'raw_credentials', 'publisher_authority'} <= set(P['engine_forbidden']))


if __name__ == '__main__':
    unittest.main(verbosity=2)
