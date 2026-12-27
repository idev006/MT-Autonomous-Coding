"""WP-P06-05: ROLE-01 scoped capabilities (RTM INT-09; ROLE_CONTRACTS DOC-008; TD-005) and the Engineering engine.
Synthetic, offline: the gateway port is a fake bound by the test as the core would bind it."""
import dataclasses
import unittest
from datetime import datetime, timedelta, timezone

from mtac.bootstrap import build_engine_host
from mtac.core.engine_host import EngineHost
from mtac.engines import registry
from mtac.engines.engineering import OPERATION, EngineeringEngine
from mtac.ports import engine as eng
from mtac.ports.engine import ROLE_PORTS, RuntimeRole as RR
from mtac.ports.messages import ContractError, ErrorClass, ErrorInfo
from mtac.ports.provider import ProviderResult, ProviderStatus, UsageStatus

H = 'c' * 64
U = '00000000-0000-4000-8000-000000000001'
NOW = datetime(2026, 12, 28, 21, 0, tzinfo=timezone.utc)


def ctx(ports=None, token=None):
    return eng.ExecutionContext('demo', 'run-1', U, H, H, NOW + timedelta(minutes=30),
                                token or eng.CancellationToken(), ports=ports or {})


def request(role=RR.DEVELOPER, op=OPERATION, payload=None):
    return eng.EngineRequest('exec-1', op, 1, payload or {'task_id': 't-1', 'attempt_id': 'att-1',
                                                          'brief': 'Implement add(a, b).'}, role)


class BoundGateway:
    """What the core binds (TD-005 R10): contract, run, workspace and capabilities are fixed; only brief and token
    pass through. It also records the real provider result for the core (the engine's proposal is not trusted)."""

    def __init__(self, status=ProviderStatus.COMPLETED):
        self.status, self.calls, self.record = status, [], None

    def __call__(self, brief, token):
        self.calls.append(brief)
        err = None if self.status is ProviderStatus.COMPLETED else ErrorInfo('provider.x', ErrorClass.BLOCKED, 'x')
        usage = UsageStatus.EXHAUSTED if self.status is ProviderStatus.QUOTA_EXHAUSTED else UsageStatus.UNKNOWN
        self.record = ProviderResult('session-1', self.status, usage, error=err)
        return self.record


class Role01(unittest.TestCase):
    def setUp(self):
        self.host = build_engine_host()

    def test_role_port_table(self):
        self.assertEqual(ROLE_PORTS[RR.DEVELOPER], frozenset({'gateway.run'}))
        self.assertEqual(ROLE_PORTS[RR.REVIEWER], frozenset({'candidate.read'}))
        for role in (RR.DISCOVERY, RR.RESEARCH, RR.PLANNER_ARCHITECT):
            self.assertEqual(ROLE_PORTS[role], frozenset(), role)                    # no AI port in P06
        self.assertEqual(set(ROLE_PORTS), set(RR))
        with self.assertRaises(TypeError):
            ROLE_PORTS[RR.PLANNER_ARCHITECT] = frozenset({'gateway.run'})            # no self-granted permission

    def test_developer_runs_through_the_bound_port_only(self):
        gw = BoundGateway()
        res = self.host.execute('engineering', request(), ctx({'gateway.run': gw}))
        self.assertIs(res.outcome, eng.EngineOutcome.SUCCEEDED)
        self.assertEqual(gw.calls, ['Implement add(a, b).'])
        self.assertEqual(dict(res.proposals[0]), {'kind': 'provider_outcome', 'task_id': 't-1',
                                                  'attempt_id': 'att-1', 'status': 'COMPLETED',
                                                  'session_ref': 'session-1'})
        self.assertNotIn('accepted', {f.name for f in dataclasses.fields(eng.EngineResult)})

    def test_refusals_before_the_engine_runs(self):
        gw = BoundGateway()
        cases = [
            (request(role=RR.REVIEWER), ctx({'candidate.read': gw}), 'operation_not_allowed_for_role'),
            (request(role=RR.PLANNER_ARCHITECT), ctx(), 'operation_not_allowed_for_role'),
            (request(), ctx({'gateway.run': gw, 'candidate.read': gw}), 'port_not_allowed_for_role'),
            (request(), ctx({'store.write': gw}), 'port_not_allowed_for_role'),
            (request(op='engineering.other'), ctx({'gateway.run': gw}), 'operation_not_allowed_for_role'),
        ]
        for req, c, reason in cases:
            with self.subTest(reason=reason, role=req.role), self.assertRaises(ContractError) as cm:
                self.host.execute('engineering', req, c)
            self.assertEqual(cm.exception.reason, reason)
        self.assertEqual(gw.calls, [])
        with self.assertRaises(ContractError) as cm:
            self.host.execute('reviewer', request(role=RR.REVIEWER), ctx())
        self.assertEqual(cm.exception.reason, 'engine_not_ready')                    # no reviewer engine in P06

    def test_one_role_per_request(self):
        with self.assertRaises(ContractError):
            eng.EngineRequest('x', OPERATION, 1, {}, 'DEVELOPER')
        with self.assertRaises(TypeError):
            eng.EngineRequest('x', OPERATION, 1, {})                                   # role is required (R11)

    def test_engine_outcomes(self):
        for status, outcome in ((ProviderStatus.FAILED, eng.EngineOutcome.FAILED),
                                (ProviderStatus.TIMED_OUT, eng.EngineOutcome.FAILED),
                                (ProviderStatus.QUOTA_EXHAUSTED, eng.EngineOutcome.FAILED),
                                (ProviderStatus.CANCELLED, eng.EngineOutcome.CANCELLED)):
            with self.subTest(status=status):
                res = self.host.execute('engineering', request(), ctx({'gateway.run': BoundGateway(status)}))
                self.assertIs(res.outcome, outcome)
                self.assertEqual(res.proposals[0]['status'], status.value)
        token = eng.CancellationToken()
        token.cancel('operator_cancel')
        gw = BoundGateway()
        self.assertIs(self.host.execute('engineering', request(), ctx({'gateway.run': gw}, token)).outcome,
                      eng.EngineOutcome.CANCELLED)
        self.assertEqual(gw.calls, [])
        bad = request(payload={'task_id': 't-1', 'attempt_id': 'att-1', 'brief': 'x', 'workspace': 'C:/elsewhere'})
        res = self.host.execute('engineering', bad, ctx({'gateway.run': gw}))
        self.assertEqual(res.error.code, 'engineering.invalid_request')               # cannot pick a workspace

        def refusing(brief, token):
            raise ContractError('provider_version_changed', 'codex')
        res = self.host.execute('engineering', request(), ctx({'gateway.run': refusing}))
        self.assertEqual((res.outcome, res.error.code), (eng.EngineOutcome.FAILED, 'engineering.gateway_refused'))

    def test_registry_is_the_single_list(self):
        self.assertEqual([e.engine_id for e in registry.ENGINES], ['engineering'])
        self.assertEqual(registry.role_operations(), {RR.DEVELOPER: frozenset({OPERATION})})
        host = EngineHost(role_operations={})
        host.register(EngineeringEngine())
        host.start()
        with self.assertRaises(ContractError) as cm:
            host.execute('engineering', request(), ctx({'gateway.run': BoundGateway()}))
        self.assertEqual(cm.exception.reason, 'operation_not_allowed_for_role')


if __name__ == '__main__':
    unittest.main()
