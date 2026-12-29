"""WP-P07-03: secret guard on durable writes (TD-015 rev 2 + R5; COM-025; SEC-16; MT-CP §6). Synthetic, offline.

Oracles: credential-shaped values and canaries are refused before persistence on every durable write path (command
payload, trusted event payload, receipt result); the refusal names the pattern only and is audited; hashes, ids and
owner text about authentication are not refused; nothing is written on a refusal.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mtac.communication.topics import core_registry                                       # noqa: E402
from mtac.core.audit import SecurityAudit                                                  # noqa: E402
from mtac.core.facade import CoreFacade, Effect                                            # noqa: E402
from mtac.domain.common import DomainError                                                 # noqa: E402
from mtac.domain.untrusted import ALL_PATTERNS, TOKEN_PATTERNS, SecretGuard, find_secrets  # noqa: E402
from mtac.infrastructure.memory_store import MemoryStore, deep_copy_for_tests              # noqa: E402
from mtac.ports.messages import Command, ContractError, ResultStatus                       # noqa: E402
import contract_fixtures as cf                                                             # noqa: E402
from test_core import OWNER, STATE, VERIFIER, Clock, Ids, completed                       # noqa: E402

# synthetic credential shapes (not real credentials)
SAMPLES = {
    'private_key': '-----BEGIN RSA PRIVATE KEY-----',
    'openai_style_key': 'sk-' + 'A1b2C3d4E5f6G7h8J9k0',
    'aws_access_key': 'AKIA' + 'ABCDEFGHIJKLMNOP',
    'github_token': 'ghp_' + 'a' * 36,
    'slack_token': 'xoxb-' + '1234567890-abc',
    'google_api_key': 'AIza' + 'B' * 35,
    'jwt': 'eyJhbGciOiJIUzI1.eyJzdWIiOiIxMjM.c2lnbmF0dXJl',
}
CANARY = 'mtac-canary-0123abcd'


class FindSecrets(unittest.TestCase):
    def test_each_token_pattern_is_found_and_named_only(self):
        for name, text in SAMPLES.items():
            with self.subTest(name=name):
                self.assertEqual(find_secrets({'deep': ['x', {'v': 'before ' + text + ' after'}]}), (name,))

    def test_hashes_ids_and_timestamps_are_not_secrets(self):
        benign = {'sha': 'a' * 40, 'h': 'f' * 64, 'id': '00000000-0000-4000-8000-000000000001',
                  'ref': 'verification:ver-1', 'at': '2026-12-30T01:00:00+00:00', 'n': 3, 'b': None}
        self.assertEqual(find_secrets(benign), ())

    def test_assigned_secret_only_in_the_all_set(self):
        text = {'statement': 'The password: minimum12chars and the api_key = rotated monthly'}
        self.assertEqual(find_secrets(text, TOKEN_PATTERNS), ())
        self.assertEqual(find_secrets(text, ALL_PATTERNS), ('assigned_secret',))

    def test_canaries_and_keys(self):
        self.assertEqual(find_secrets({CANARY: 1}), ('canary',))
        guard = SecretGuard(('synthetic-marker-77',))
        self.assertEqual(guard.trusted({'x': 'has synthetic-marker-77 in it'}), ('canary',))
        with self.assertRaises(DomainError):
            SecretGuard(('short',))


class Rig:
    def __init__(self):
        self.store = MemoryStore()
        self.store.register_project('demo')
        cf.register_demo(self.store, 'demo')
        self.clock, self.ids = Clock(), Ids()
        self.audit = SecurityAudit(self.store, self.clock, self.ids)
        self.core = CoreFacade(core_registry(), self.store, self.clock, self.ids, STATE, lambda: cf.CONFIG_HASH,
                               audit=self.audit)

    def cmd(self, topic, key='k-1', **payload):
        payload.update({'expected_revision': 0, 'idempotency_key': key})
        return Command(topic, 1, self.ids(), self.ids(), OWNER, 'demo', payload, 0, key, None)

    def audit_reasons(self):
        self.core.flush_audit()
        with self.store.read() as r:
            return [a.entry.reason for a in r.audit_chain()]


class FacadeGuard(unittest.TestCase):
    def setUp(self):
        self.r = Rig()

    def test_command_with_a_token_is_refused_audited_and_nothing_written(self):     # COM-025
        before = deep_copy_for_tests(self.r.store)
        res = self.r.core.dispatch(self.r.cmd('intake.requirement', requirement_id='req-1',
                                              statement='Use token ' + SAMPLES['github_token'],
                                              intent_hash='a' * 64, intent_ids=[]))
        self.assertEqual((res.status, res.error.code), (ResultStatus.REJECTED, 'payload.secret'))
        self.assertNotIn(SAMPLES['github_token'], res.error.safe_message)
        reasons = self.r.audit_reasons()
        self.assertEqual(reasons, ['payload.secret.github_token'])
        with self.r.store.read() as r:
            self.assertEqual((r.last_sequence('project:demo'), r.project_revision('demo')), (0, 0))
        del before

    def test_owner_text_about_authentication_is_not_refused(self):
        res = self.r.core.dispatch(self.r.cmd('intake.requirement', requirement_id='req-1',
                                              statement='The password: minimum12chars, locked after 5 tries',
                                              intent_hash='a' * 64, intent_ids=[]))
        self.assertNotEqual(getattr(res.error, 'code', None), 'payload.secret')

    def test_trusted_event_with_a_secret_is_refused_before_persistence(self):
        run_id = self.r.core.dispatch(self.r.cmd('run.start', contract_hash=cf.demo_contract('demo').hash)) \
            .result['run_id']
        payload = completed('a' * 40)
        payload['reason'] = 'token=' + 'Zx9' * 4              # assigned_secret in a trusted payload
        with self.assertRaises(ContractError) as cm:
            self.r.core.publish(VERIFIER, 'test.completed', 'demo', run_id, payload, self.r.ids())
        self.assertEqual(cm.exception.reason, 'payload_secret')
        with self.r.store.read() as r:
            self.assertEqual([e.topic for e in r.events_after('project:demo', 0, 10)], ['run.started'])
        self.assertEqual(self.r.audit_reasons(), ['payload.secret.assigned_secret'])

    def test_canary_in_a_trusted_event_is_refused(self):
        run_id = self.r.core.dispatch(self.r.cmd('run.start', contract_hash=cf.demo_contract('demo').hash)) \
            .result['run_id']
        payload = completed('a' * 40)
        payload['reason'] = CANARY
        with self.assertRaises(ContractError):
            self.r.core.publish(VERIFIER, 'test.completed', 'demo', run_id, payload, self.r.ids())

    def test_receipt_result_with_a_secret_rolls_back(self):
        self.r.core._commands['run.start'] = lambda tx, command: Effect({'leak': SAMPLES['aws_access_key']})
        res = self.r.core.dispatch(self.r.cmd('run.start', contract_hash=cf.demo_contract('demo').hash))
        self.assertEqual((res.status, res.error.code), (ResultStatus.REJECTED, 'payload.secret'))
        with self.r.store.read() as r:
            self.assertEqual(r.project_revision('demo'), 0)


if __name__ == '__main__':
    unittest.main()
