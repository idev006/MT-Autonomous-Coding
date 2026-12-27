"""WP-P03-01 port contracts (AES-001/004/010; ARCH-02, COM-018 part, AI-03 part). Pure, offline."""
import dataclasses
import sys
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

from mtac.ports import engine as eng                                                   # noqa: E402
from mtac.ports import provider as prv                                                 # noqa: E402
from mtac.ports.application import ApplicationPort                                      # noqa: E402
from mtac.ports.messages import (Caller, Command, CommandResult, ContractError, ErrorClass,  # noqa: E402
                                 ErrorInfo, Event, Query, QueryResult, ResultStatus, Role, thaw_json)

U1 = '00000000-0000-4000-8000-000000000001'
U2 = '00000000-0000-4000-8000-000000000002'
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
H = 'a' * 64
OPERATOR = Caller('owner-console', frozenset({Role.OPERATOR}), frozenset({'demo'}))


def reason(test, fn, *a, **kw):
    with test.assertRaises(ContractError) as cm:
        fn(*a, **kw)
    return cm.exception.reason


def command(**kw):
    base = dict(topic='run.start', schema_version=1, command_id=U1, correlation_id=U2, caller=OPERATOR,
                project_id='demo', payload={'contract_hash': H}, expected_revision=0, idempotency_key='k-1')
    base.update(kw)
    return Command(**base)


class MessageTests(unittest.TestCase):
    def test_caller_roles_are_boundary_assigned_and_agents_stay_untrusted(self):
        self.assertTrue(OPERATOR.has(Role.OPERATOR) and OPERATOR.may_access('demo'))
        self.assertFalse(OPERATOR.may_access('other'))
        self.assertEqual(reason(self, Caller, 'a', frozenset({Role.AGENT, Role.POLICY_GOVERNOR}), frozenset()),
                         'agent_cannot_hold_trusted_role')
        self.assertEqual(reason(self, Caller, 'a', frozenset({'operator'}), frozenset()), 'invalid_roles')
        self.assertEqual(reason(self, Caller, 'a', frozenset(), frozenset()), 'invalid_roles')

    def test_command_validation(self):
        c = command()
        self.assertEqual(c.payload['contract_hash'], H)
        self.assertEqual(reason(self, command, command_id='not-a-uuid'), 'invalid_uuid')
        self.assertEqual(reason(self, command, topic='Run.Start'), 'invalid_topic')
        self.assertEqual(reason(self, command, topic='run'), 'invalid_topic')
        self.assertEqual(reason(self, command, schema_version=0), 'invalid_integer')
        self.assertEqual(reason(self, command, schema_version=True), 'invalid_integer')     # bool is not int
        self.assertEqual(reason(self, command, expected_revision=-1), 'invalid_integer')
        self.assertEqual(reason(self, command, idempotency_key='x' * 129), 'invalid_idempotency_key')
        self.assertEqual(reason(self, command, caller='owner'), 'caller_required')
        self.assertEqual(reason(self, command, payload=[1]), 'payload_not_object')

    def test_payload_is_strict_json_and_deeply_immutable(self):
        self.assertEqual(reason(self, command, payload={'x': float('nan')}), 'non_finite_number')
        self.assertEqual(reason(self, command, payload={'x': float('inf')}), 'non_finite_number')
        self.assertEqual(reason(self, command, payload={1: 'x'}), 'non_string_key')
        self.assertEqual(reason(self, command, payload={'x': object()}), 'not_json')
        self.assertEqual(reason(self, command, payload={'x': 2 ** 60}), 'integer_out_of_range')
        deep = {}
        cur = deep
        for _ in range(33):
            cur['a'] = {}
            cur = cur['a']
        self.assertEqual(reason(self, command, payload=deep), 'too_deep')
        source = {'list': [1, {'k': 'v'}], 'th': 'ไทย'}
        c = command(payload=source)
        source['list'].append(2)                                          # caller mutation does not leak in
        self.assertEqual(thaw_json(c.payload), {'list': [1, {'k': 'v'}], 'th': 'ไทย'})
        with self.assertRaises(TypeError):
            c.payload['list'] = 1
        with self.assertRaises(TypeError):
            c.payload['list'][1]['k'] = 'changed'
        with self.assertRaises(dataclasses.FrozenInstanceError):
            c.topic = 'run.cancel'

    def test_results_and_errors(self):
        err = ErrorInfo('policy.denied', ErrorClass.POLICY_DENIED, 'Not allowed for this project.')
        self.assertFalse(err.retryable)
        self.assertTrue(ErrorInfo('db.locked', ErrorClass.RETRYABLE, 'Busy, try again.').retryable)
        self.assertEqual(reason(self, ErrorInfo, 'x', ErrorClass.FATAL, 'line1\nTraceback'), 'invalid_safe_message')
        self.assertEqual(reason(self, ErrorInfo, 'Bad Code', ErrorClass.FATAL, 'm'), 'invalid_error_code')
        CommandResult(U1, U2, ResultStatus.ACCEPTED, receipt_id='rcpt-1')
        CommandResult(U1, U2, ResultStatus.UNKNOWN)                         # to be reconciled, not replayed
        self.assertEqual(reason(self, CommandResult, U1, U2, ResultStatus.REJECTED), 'error_required')
        self.assertEqual(reason(self, CommandResult, U1, U2, ResultStatus.SUCCEEDED, error=err), 'error_on_success')
        self.assertEqual(reason(self, CommandResult, U1, U2, ResultStatus.FAILED, {'a': 1}, err), 'result_with_error')
        self.assertEqual(reason(self, QueryResult, U1, U2, ResultStatus.ACCEPTED), 'invalid_status')
        q = QueryResult(U1, U2, ResultStatus.SUCCEEDED, {'state': 'RUNNING'}, as_of_sequence=4, revision=2)
        self.assertEqual(q.result['state'], 'RUNNING')
        Query('run.get_status', 1, U1, U2, OPERATOR, 'demo', {})

    def test_events(self):
        e = Event('task.started', 1, U1, 'core.scheduler', U2, None, NOW, {'revision': 3, 'status': 'IMPLEMENTING'},
                  project_id='demo', run_id='run-1', task_id='task-1', attempt_id='a-1', stream_id='project:demo',
                  sequence=42)
        self.assertTrue(e.durable)
        transient = Event('progress.updated', 1, U1, 'core', U2, U1, NOW, {})
        self.assertFalse(transient.durable)
        self.assertEqual(reason(self, Event, 'x.y', 1, U1, 'core', U2, None, NOW, {}, sequence=1),
                         'durable_event_needs_stream_and_sequence')
        self.assertEqual(reason(self, Event, 'x.y', 1, U1, 'core', U2, None, NOW.replace(tzinfo=None), {}),
                         'timestamp_not_utc')
        self.assertEqual(reason(self, Event, 'x.y', 1, U1, 'core', U2, None,
                                NOW.astimezone(timezone(timedelta(hours=7))), {}), 'timestamp_not_utc')
        self.assertEqual(reason(self, Event, 'x.y', 1, U1, 'core', U2, None, NOW, {}, stream_id='s', sequence=0),
                         'invalid_integer')


def descriptor(engine_id='echo', version='1.0.0', ops=None, deps=()):
    return eng.EngineDescriptor(engine_id, version, ops or {'echo.run': 1}, deps)


def context(token=None):
    return eng.ExecutionContext('demo', 'run-1', U2, H, H, NOW + timedelta(minutes=5), token or eng.CancellationToken())


class EchoEngine:
    def describe(self):
        return descriptor()

    def execute(self, request, ctx):
        ctx.token.raise_if_cancelled()
        return eng.EngineResult(request.execution_id, eng.EngineOutcome.SUCCEEDED,
                                proposals=({'echo': dict(request.payload)},), evidence_refs=('ev:echo/1',))


class UpperEngine:                                                   # a substitute with the same interface
    def __init__(self):
        self.cancelled = []

    def describe(self):
        return descriptor('upper', '2.1.0', {'echo.run': 1})

    def execute(self, request, ctx):
        return eng.EngineResult(request.execution_id, eng.EngineOutcome.SUCCEEDED,
                                proposals=({'echo': {k: str(v).upper() for k, v in request.payload.items()}},))

    def cancel(self, execution_id):
        self.cancelled.append(execution_id)

    def health_check(self):
        return eng.HealthStatus.READY


def drive(engine, payload):
    """A core-like caller that knows only the ports (COM-018: no concrete engine import)."""
    req = eng.EngineRequest('exec-1', 'echo.run', 1, payload, eng.RuntimeRole.DEVELOPER)
    eng.check_request_supported(engine.describe(), req)
    return engine.execute(req, context())


class EngineTests(unittest.TestCase):
    def test_descriptor_rules(self):
        d = descriptor(deps=('store',))
        self.assertEqual(d.major, 1)
        with self.assertRaises(TypeError):
            d.operations['x.y'] = 2
        self.assertEqual(reason(self, descriptor, version='1.0'), 'invalid_version')
        self.assertEqual(reason(self, descriptor, deps=('echo',)), 'self_dependency')
        self.assertEqual(reason(self, descriptor, deps=('a', 'a')), 'invalid_dependencies')
        self.assertEqual(reason(self, eng.EngineDescriptor, 'e', '1.0.0', {}), 'no_operations')

    def test_preflight_rejects_unknown_operation_and_any_version_mismatch(self):
        d = descriptor(ops={'echo.run': 2})
        self.assertEqual(reason(self, eng.check_request_supported, d, eng.EngineRequest('x', 'other.op', 2, {}, eng.RuntimeRole.DEVELOPER)),
                         'unsupported_operation')
        for v in (1, 3):                                              # no implicit downgrade or upgrade
            self.assertEqual(reason(self, eng.check_request_supported, d, eng.EngineRequest('x', 'echo.run', v, {}, eng.RuntimeRole.DEVELOPER)),
                             'unsupported_schema_version')

    def test_result_cannot_carry_acceptance(self):
        names = {f.name for f in dataclasses.fields(eng.EngineResult)}
        self.assertFalse(names & {'accepted', 'approved', 'gate', 'passed', 'verdict'})
        err = ErrorInfo('engine.failed', ErrorClass.FATAL, 'Engine failed.')
        self.assertEqual(reason(self, eng.EngineResult, 'x', eng.EngineOutcome.SUCCEEDED, error=err), 'error_on_success')
        self.assertEqual(reason(self, eng.EngineResult, 'x', eng.EngineOutcome.FAILED), 'error_required')
        self.assertEqual(reason(self, eng.EngineResult, 'x', eng.EngineOutcome.SUCCEEDED, proposals=('text',)),
                         'proposals_not_objects')

    def test_context_has_no_service_locator_or_credentials(self):
        names = {f.name for f in dataclasses.fields(eng.ExecutionContext)}
        self.assertEqual(names, {'project_id', 'run_id', 'correlation_id', 'contract_hash', 'config_hash',
                                 'deadline', 'token', 'report', 'ports'})   # ports: role-scoped only (TD-005 item 2)
        self.assertEqual(reason(self, eng.ExecutionContext, 'demo', 'run-1', U2, H, H, NOW, eng.CancellationToken(),
                                ports={'gateway.run': 'not callable'}), 'invalid_ports')
        self.assertEqual(reason(self, eng.ExecutionContext, 'demo', 'run-1', U2, 'x', H, NOW, eng.CancellationToken()),
                         'invalid_hash')
        self.assertEqual(reason(self, eng.ExecutionContext, 'demo', 'run-1', U2, H, H, NOW.replace(tzinfo=None),
                                eng.CancellationToken()), 'naive_or_missing_time')

    def test_cancellation_token(self):
        t = eng.CancellationToken()
        t.raise_if_cancelled()
        threads = [threading.Thread(target=t.cancel, args=('stop-%d' % i,)) for i in range(8)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        self.assertTrue(t.cancelled and t.wait(0))
        self.assertTrue(t.reason.startswith('stop-'))
        first = t.reason
        t.cancel('later')
        self.assertEqual(t.reason, first)                              # first reason kept
        self.assertEqual(reason(self, t.raise_if_cancelled), 'cancelled')
        with self.assertRaises(ContractError):                          # engines observe the token
            EchoEngine().execute(eng.EngineRequest('e', 'echo.run', 1, {}, eng.RuntimeRole.DEVELOPER), context(t))

    def test_engine_substitution_through_ports_only(self):              # COM-018 (part), ARCH-02 (part)
        a, b = EchoEngine(), UpperEngine()
        for e in (a, b):
            self.assertIsInstance(e, eng.EnginePort)
        self.assertEqual(thaw_json(drive(a, {'msg': 'hi'}).proposals[0]), {'echo': {'msg': 'hi'}})
        self.assertEqual(thaw_json(drive(b, {'msg': 'hi'}).proposals[0]), {'echo': {'msg': 'HI'}})
        self.assertNotIsInstance(a, eng.CancellableExecution)          # optional capability ports are explicit
        self.assertIsInstance(b, eng.CancellableExecution)
        self.assertIsInstance(b, eng.HealthProvider)
        self.assertNotIsInstance(object(), eng.EnginePort)
        self.assertNotIsInstance(object(), ApplicationPort)

    def test_lifecycles(self):
        S, X = eng.ServiceState, eng.ExecutionState
        state = S.REGISTERED
        for nxt in (S.INITIALIZING, S.READY, S.DRAINING, S.STOPPED):
            state = eng.check_transition(eng.SERVICE_EDGES, state, nxt)
        self.assertEqual(reason(self, eng.check_transition, eng.SERVICE_EDGES, S.STOPPED, S.READY),
                         'illegal_transition')
        self.assertEqual(reason(self, eng.check_transition, eng.EXECUTION_EDGES, X.SUCCEEDED, X.RUNNING),
                         'illegal_transition')
        self.assertEqual(reason(self, eng.check_transition, eng.EXECUTION_EDGES, X.QUEUED, X.SUCCEEDED),
                         'illegal_transition')
        for edges in (eng.SERVICE_EDGES, eng.EXECUTION_EDGES):        # terminal states have no way out
            self.assertFalse([e for e in edges if e[0] in eng.TERMINAL])


class ProviderTests(unittest.TestCase):
    def desc(self, caps):
        return prv.ProviderDescriptor('codex-cli', '0.147.0', 'chatgpt', ('gpt-5-codex',), caps)

    def test_unknown_capability_is_not_supported(self):                 # AI-03 (part)
        d = self.desc({prv.Capability.CODING_AGENT: prv.Support.SUPPORTED,
                       prv.Capability.RESUME: prv.Support.UNSUPPORTED})
        self.assertTrue(d.supports(prv.Capability.CODING_AGENT))
        self.assertEqual(d.support(prv.Capability.VISION), prv.Support.UNKNOWN)   # missing means UNKNOWN
        self.assertFalse(d.supports(prv.Capability.VISION))
        prv.require_capabilities(d, {prv.Capability.CODING_AGENT})
        self.assertEqual(reason(self, prv.require_capabilities, d, {prv.Capability.RESUME}), 'capability_unsupported')
        self.assertEqual(reason(self, prv.require_capabilities, d, {prv.Capability.VISION}), 'capability_unknown')
        self.assertEqual(reason(self, self.desc, {'coding_agent': 'SUPPORTED'}), 'invalid_capabilities')

    def test_request_rules(self):
        b = prv.Budget(600)
        self.assertFalse(b.paid_spend_allowed)                          # no paid fallback by default
        ok = prv.ProviderRequest('req-1', 'Fix the failing test', ('shell',), NOW, prv.DataClass.INTERNAL, b)
        self.assertIsNone(ok.model_preference)
        self.assertEqual(reason(self, prv.ProviderRequest, 'req-1', 't', (), NOW, prv.DataClass.RESTRICTED, b),
                         'restricted_data_denied')
        self.assertEqual(reason(self, prv.ProviderRequest, 'req-1', 't', (), NOW.replace(tzinfo=None),
                                prv.DataClass.PUBLIC, b), 'naive_or_missing_time')
        self.assertEqual(reason(self, prv.Budget, 0), 'invalid_integer')
        self.assertEqual(reason(self, prv.Budget, 60, 3, 1), 'invalid_flag')

    def test_result_rules(self):
        err = ErrorInfo('provider.auth_failed', ErrorClass.BLOCKED, 'Provider login is not valid.')
        auth = prv.ProviderResult('s-1', prv.ProviderStatus.AUTH_FAILED, prv.UsageStatus.UNKNOWN, error=err)
        self.assertTrue(auth.stop_run)
        quota = prv.ProviderResult('s-1', prv.ProviderStatus.QUOTA_EXHAUSTED, prv.UsageStatus.EXHAUSTED,
                                   error=ErrorInfo('provider.quota', ErrorClass.BLOCKED, 'Quota exhausted.'))
        self.assertTrue(quota.stop_run)
        self.assertEqual(reason(self, prv.ProviderResult, 's', prv.ProviderStatus.QUOTA_EXHAUSTED,
                                prv.UsageStatus.UNKNOWN, error=err), 'quota_status_mismatch')
        self.assertEqual(reason(self, prv.ProviderResult, 's', prv.ProviderStatus.COMPLETED,
                                prv.UsageStatus.EXHAUSTED), 'quota_status_mismatch')
        self.assertEqual(reason(self, prv.ProviderResult, 's', prv.ProviderStatus.COMPLETED,
                                prv.UsageStatus.UNKNOWN, usage={'tokens': 10}), 'usage_without_measurement')
        self.assertEqual(reason(self, prv.ProviderResult, 's', prv.ProviderStatus.FAILED, prv.UsageStatus.UNKNOWN),
                         'error_required')
        done = prv.ProviderResult('s-1', prv.ProviderStatus.COMPLETED, prv.UsageStatus.VERIFIED,
                                  candidate_refs=('cand:abc',), usage={'input_tokens': 10})
        self.assertFalse(done.stop_run)

    def test_events(self):
        e = prv.ProviderEvent('s-1', 1, prv.ProviderEventType.UNMAPPED, {'kind': 'new.thing'}, raw_ref='raw:1')
        self.assertEqual(e.payload['kind'], 'new.thing')
        self.assertEqual(reason(self, prv.ProviderEvent, 's-1', 0, prv.ProviderEventType.MESSAGE, {}),
                         'invalid_integer')
        self.assertEqual(reason(self, prv.ProviderEvent, 's-1', 1, 'MESSAGE', {}), 'invalid_event_type')


if __name__ == '__main__':
    unittest.main()
