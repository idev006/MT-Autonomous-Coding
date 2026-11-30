"""TP-T05-03 (ADV-18), TP-T02-03 (ADV-17, offline part), ADV-19 offline: fake providers only."""
import unittest

from provider_policy_spike import AuthError, NetworkError, ProviderRunner, QuotaExhausted


class Fake:
    def __init__(self, *script):
        self.script, self.calls = list(script), 0

    def __call__(self, task):
        self.calls += 1
        step = self.script.pop(0) if self.script else self.script_last
        if isinstance(step, Exception):
            raise step
        return step


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.checkpoints, self.sleeps = [], []
        self.paid = Fake({'usage': {'input_tokens': 1}})          # must never be called

    def runner(self, provider):
        return ProviderRunner(provider, self.checkpoints.append, clock=self.sleeps.append)

    def test_success_usage_verified_only_from_numbers(self):     # control
        r = self.runner(Fake({'usage': {'input_tokens': 5, 'output_tokens': 2}})).run('t')
        self.assertEqual((r.status, r.usage_status), ('OK', 'VERIFIED'))
        for bad in ({}, {'usage': None}, {'usage': {'input_tokens': None}}, {'usage': {}}, 'text'):
            self.assertEqual(self.runner(Fake(bad)).run('t').usage_status, 'UNKNOWN')

    def test_quota_exhaustion_checkpoints_and_stops_without_fallback(self):
        p = Fake(QuotaExhausted('limit reached'), {'usage': {'input_tokens': 1}})
        r = self.runner(p).run('task-1')
        self.assertEqual((r.status, r.usage_status, r.attempts, p.calls), ('EXHAUSTED', 'EXHAUSTED', 1, 1))
        self.assertEqual(self.checkpoints, [{'task': 'task-1', 'reason': 'quota_exhausted', 'detail': 'limit reached'}])
        self.assertEqual(self.paid.calls, 0)

    def test_auth_failure_stops_without_retry(self):
        p = Fake(AuthError('expired'), {'usage': {'input_tokens': 1}})
        r = self.runner(p).run('t')
        self.assertEqual((r.status, r.attempts, p.calls), ('AUTH_FAILED', 1, 1))
        self.assertEqual(self.checkpoints, [])
        self.assertEqual(self.paid.calls, 0)

    def test_network_loss_bounded_retry_then_blocked(self):
        p = Fake(NetworkError(), NetworkError(), NetworkError(), {'usage': {'input_tokens': 1}})
        r = self.runner(p).run('t')
        self.assertEqual((r.status, r.attempts, p.calls), ('BLOCKED', 3, 3))
        self.assertEqual(self.sleeps, [0.01, 0.02])                  # exponential backoff, bounded
        p2 = Fake(NetworkError(), {'usage': {'input_tokens': 1}})
        self.assertEqual(self.runner(p2).run('t').status, 'OK')       # control: recovers within budget
        self.assertEqual(self.paid.calls, 0)


if __name__ == '__main__':
    unittest.main()
