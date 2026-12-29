"""WP-P03-03 core facade, governor and engine host: COM-001, COM-012, COM-019, COM-023, COM-018 (engine part),
SEC-12 (ADV-04/16), plus the run state machine against specs/v060 and the MemoryStore contract. Synthetic, offline."""
import json
import sys
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mtac.communication.topics import core_registry                                       # noqa: E402
from mtac.core.engine_host import EngineHost                                               # noqa: E402
from mtac.core.facade import CoreFacade                                                    # noqa: E402
from mtac.core.governor import Governor, gate_reason                                       # noqa: E402
from mtac.domain.common import DomainError                                                 # noqa: E402
from mtac.domain.run import RUN_EDGES, RunRecord, RunState, transition_run                 # noqa: E402
from mtac.infrastructure.memory_store import MemoryStore, deep_copy_for_tests              # noqa: E402
from mtac.ports import engine as eng                                                       # noqa: E402
from mtac.ports.messages import (Caller, Command, ContractError, Query, ResultStatus, Role,  # noqa: E402
                                 thaw_json)
from mtac.ports.store import ApprovalRecord                                                # noqa: E402
from store_contract import StoreContract                                                   # noqa: E402
import contract_fixtures as cf                                                             # noqa: E402

H, H2 = cf.demo_contract('demo').hash, cf.demo_contract('other').hash     # approved frozen contracts
P1, P2 = 'e' * 64, 'f' * 64
SHA_A, SHA_B = 'a' * 40, 'b' * 40
OWNER = Caller('owner', frozenset({Role.OPERATOR, Role.APPROVER, Role.SCOPED_READER}), frozenset({'demo'}))
OUTSIDER = Caller('owner-other', frozenset({Role.OPERATOR, Role.SCOPED_READER}), frozenset({'other'}))
AGENT = Caller('dev-agent', frozenset({Role.AGENT}), frozenset({'demo'}))
STATE = Caller('core.state', frozenset({Role.STATE_MANAGER}), frozenset({'demo'}))
GOVERNOR = Caller('core.governor', frozenset({Role.POLICY_GOVERNOR}), frozenset({'demo'}))
VERIFIER = Caller('core.verifier', frozenset({Role.TRUSTED_VERIFIER}), frozenset({'demo'}))
CAPTURE = Caller('core.capture', frozenset({Role.TRUSTED_CAPTURE}), frozenset({'demo'}))


def record_candidate(core, ids, run_id, sha, project='demo', tree='7' * 40, base='6' * 40):
    """candidate.created as trusted capture publishes it: the mandatory gate binds evidence to it (TD-016)."""
    caller = CAPTURE if project == 'demo' else Caller('core.capture', frozenset({Role.TRUSTED_CAPTURE}),
                                                      frozenset({project}))
    return core.publish(caller, 'candidate.created', project, run_id,
                        {'attempt_id': 'att-' + sha[:8], 'candidate_sha': sha, 'base_commit': base, 'tree': tree,
                         'changed_files': 1}, ids())


def completed(sha, status='PASSED', vid='ver-1', contract=H, suite=None, scope='FULL', task_id=None, set_hash=None):
    """A test.completed v2 payload as the trusted verifier publishes it (WP-P03-09; TD-006 rev 3)."""
    return {'scope': scope, 'task_id': task_id, 'expected_set_sha256': set_hash or '9' * 64, 'verification_id': vid, 'candidate_sha': sha, 'suite_hash': suite or cf.acceptance_manifest('demo').hash,
            'contract_hash': contract, 'status': status, 'reason': 'tests.passed' if status == 'PASSED' else 'x',
            'exit_code': 0, 'expected': 1, 'reported': 1, 'passed': 1, 'failed': 0, 'errors': 0, 'skipped': 0,
            'other': 0, 'report_sha256': 'c' * 64, 'output_sha256': 'd' * 64, 'collector_sha256': 'e' * 64,
            'environment_sha256': 'f' * 64, 'python_version': '3.13.5', 'platform': 'Windows-11'}


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class Ids:
    def __init__(self):
        self.n = 0

    def __call__(self):
        self.n += 1
        return '00000000-0000-4000-8000-%012d' % self.n


class Rig:
    def __init__(self, store=None, snapshot=None):
        self.store = store or MemoryStore()
        self._snapshot = snapshot or deep_copy_for_tests
        self.store.register_project('demo')
        self.store.register_project('other')
        assert cf.register_demo(self.store, 'demo') == H and cf.register_demo(self.store, 'other') == H2
        self.clock, self.ids = Clock(), Ids()
        self._captured = set()
        self.core = CoreFacade(core_registry(), self.store, self.clock, self.ids, STATE, lambda: cf.CONFIG_HASH)
        self.governor = Governor(self.core, self.store, self.clock, GOVERNOR)

    def cmd(self, topic='run.start', caller=OWNER, project='demo', rev=0, key='k-1', run_id=None, cmd_id=None,
            **payload):
        body = {'contract_hash': H} if topic == 'run.start' else {}
        body.update(payload)
        body.update({'expected_revision': rev, 'idempotency_key': key})
        return Command(topic, 1, cmd_id or self.ids(), self.ids(), caller, project, body, rev, key, run_id)

    def start(self, **kw):
        return self.core.dispatch(self.cmd(**kw))

    def query(self, topic, payload, caller=OWNER, run_id=None):
        return self.core.query(Query(topic, 1, self.ids(), self.ids(), caller, 'demo', payload, run_id))

    def snapshot(self):
        return self._snapshot(self.store)

    def verified(self, run_id, sha=SHA_A, status='PASSED', caller=VERIFIER, **kw):
        if (run_id, sha) not in self._captured:                  # the candidate is captured before verification
            self._captured.add((run_id, sha))
            record_candidate(self.core, self.ids, run_id, sha)
        return self.core.publish(caller, 'test.completed', 'demo', run_id, completed(sha, status, **kw), self.ids())

    def approve(self, run_id, sha=SHA_A, policy=P1, hours=1, rev=1, key='apr-1', caller=OWNER):
        exp = (self.clock.now + timedelta(hours=hours)).strftime('%Y-%m-%dT%H:%M:%SZ')
        return self.core.dispatch(self.cmd('approval.submit', caller, rev=rev, key=key, run_id=run_id,
                                           candidate_sha=sha, policy_hash=policy, expires_at=exp))


class RigFactory:
    """Store-parametrized: subclasses (e.g. the SQLite suite) override make_rig."""

    def make_rig(self):
        return Rig()


class MemoryStoreContract(StoreContract, unittest.TestCase):
    def make_store(self):
        s = MemoryStore()
        s.register_project('demo')
        return s


class DispatchTests(RigFactory, unittest.TestCase):
    def setUp(self):
        self.r = self.make_rig()

    def test_com001_lost_reply_retry_gives_one_receipt_and_one_run(self):
        first = self.r.start()
        self.assertEqual(first.status, ResultStatus.ACCEPTED)
        run_id = first.result['run_id']
        # the reply is "lost": the client first asks for its receipt, then retries the same command
        rq = self.r.query('command.get_receipt', {'topic': 'run.start', 'idempotency_key': 'k-1'})
        self.assertEqual((rq.status, rq.result['receipt_id']), (ResultStatus.SUCCEEDED, first.receipt_id))
        again = self.r.start()                                     # same key and payload, new message id
        self.assertEqual((again.status, again.receipt_id, again.result['run_id']),
                         (ResultStatus.ACCEPTED, first.receipt_id, run_id))
        with self.r.store.read() as r:
            self.assertEqual(len(r.active_runs()), 1)
            self.assertEqual([e.topic for e in r.events_after('project:demo', 0, 10)], ['run.started'])
            self.assertEqual(r.project_revision('demo'), 1)
        st = self.r.query('run.get_status', {}, run_id=run_id)
        self.assertEqual((st.result['state'], st.result['revision'], st.as_of_sequence), ('INITIALIZING', 1, 1))

    def test_com019_stale_revision_and_conflicting_digest_change_nothing(self):
        self.r.start()
        before = self.r.snapshot()
        stale = self.r.start(rev=0, key='k-2')                     # project is now at revision 1
        self.assertEqual((stale.status, stale.error.code), (ResultStatus.REJECTED, 'revision.stale'))
        conflict = self.r.start(rev=1, key='k-1')                  # same key, different payload digest
        self.assertEqual(conflict.error.code, 'idempotency.conflict')
        conflict = self.r.start(key='k-1', contract_hash=H2)
        self.assertEqual(conflict.error.code, 'idempotency.conflict')
        self.assertEqual(self.r.snapshot(), before)                # state and receipts consistent
        self.assertEqual(self.r.start().status, ResultStatus.ACCEPTED)  # the original still replays

    def test_authorization_at_the_identity_boundary(self):
        before = self.r.snapshot()
        for caller in (AGENT, OUTSIDER, STATE, GOVERNOR):
            res = self.r.start(caller=caller)
            self.assertEqual((res.status, res.error.code), (ResultStatus.REJECTED, 'auth.denied'), caller.principal)
        q = self.r.query('run.get_status', {}, caller=AGENT, run_id='run-x')
        self.assertEqual(q.error.code, 'auth.denied')
        self.assertEqual(self.r.snapshot(), before)

    def test_topic_scope_and_payload_rules(self):
        cases = {
            'topic.unsupported': self.r.cmd('run.cancel'),
            'payload.payload_unknown_field': self.r.cmd(extra=1),
            'payload.payload_pattern': self.r.cmd(contract_hash='X' * 64),
            'scope.missing': self.r.cmd('approval.submit', candidate_sha=SHA_A, policy_hash=P1,
                                        expires_at='2026-12-01T10:00:00Z'),
            'project.unknown': self.r.cmd(project='ghost', caller=Caller('o', frozenset({Role.OPERATOR}),
                                                                         frozenset({'ghost'}))),
            'contract.not_approved': self.r.cmd(contract_hash=H2),
        }
        for code, c in cases.items():
            with self.subTest(code):
                res = self.r.core.dispatch(c)
                self.assertEqual((res.status, res.error.code), (ResultStatus.REJECTED, code))
        c = self.r.cmd()
        bad = Command(c.topic, 2, c.command_id, c.correlation_id, c.caller, 'demo', c.payload, 0, 'k-1')
        self.assertEqual(self.r.core.dispatch(bad).error.code, 'topic.unsupported')
        bad = Command(c.topic, 1, c.command_id, c.correlation_id, c.caller, 'demo', c.payload, 0, 'other-key')
        self.assertEqual(self.r.core.dispatch(bad).error.code, 'command.inconsistent')
        bad = Command(c.topic, 1, c.command_id, c.correlation_id, c.caller, 'demo', c.payload, 5, 'k-1')
        self.assertEqual(self.r.core.dispatch(bad).error.code, 'command.inconsistent')
        bad = Command(c.topic, 1, c.command_id, c.correlation_id, c.caller, 'demo', c.payload)
        self.assertEqual(self.r.core.dispatch(bad).error.code, 'command.incomplete')

    def test_receipts_are_private_to_their_principal(self):
        self.r.start()
        colleague = Caller('colleague', frozenset({Role.SCOPED_READER}), frozenset({'demo'}))
        mine = self.r.query('command.get_receipt', {'topic': 'run.start', 'idempotency_key': 'k-1'})
        theirs = self.r.query('command.get_receipt', {'topic': 'run.start', 'idempotency_key': 'k-1'},
                              caller=colleague)
        self.assertEqual(mine.status, ResultStatus.SUCCEEDED)
        self.assertEqual((theirs.status, theirs.error.code), (ResultStatus.REJECTED, 'receipt.unknown'))

    def test_one_worker_globally(self):
        self.assertEqual(self.r.start().status, ResultStatus.ACCEPTED)
        busy = self.r.start(rev=1, key='k-2')
        self.assertEqual(busy.error.code, 'run.worker_busy')
        other_owner = Caller('owner2', frozenset({Role.OPERATOR}), frozenset({'other'}))
        busy = self.r.core.dispatch(self.r.cmd(caller=other_owner, project='other', contract_hash=H2))
        self.assertEqual(busy.error.code, 'run.worker_busy')

    def test_handler_crash_rolls_back_and_reports_failed(self):
        before = self.r.snapshot()
        original = self.r.core._commands['run.start']

        def explode(tx, command):
            original(tx, command)                                   # writes the run, then fails
            raise RuntimeError('disk on fire')
        self.r.core._commands['run.start'] = explode
        res = self.r.start()
        self.assertEqual((res.status, res.error.code), (ResultStatus.FAILED, 'internal.error'))
        self.assertNotIn('disk', res.error.safe_message)
        self.assertEqual(self.r.snapshot(), before)

    def test_events_are_scoped_ordered_and_readers_only(self):
        self.r.start()
        run_id = self.r.query('command.get_receipt', {'topic': 'run.start', 'idempotency_key': 'k-1'}) \
            .result['result']['run_id']
        self.r.approve(run_id)
        evs = self.r.core.events(OWNER, 'project:demo', 0, 100)
        self.assertEqual([(e.sequence, e.topic) for e in evs], [(1, 'run.started'), (2, 'approval.granted')])
        self.assertEqual([e.sequence for e in self.r.core.events(OWNER, 'project:demo', 1, 100)], [2])
        for caller, stream in ((AGENT, 'project:demo'), (OUTSIDER, 'project:demo'), (OWNER, 'project:other')):
            with self.assertRaises(ContractError):
                self.r.core.events(caller, stream, 0, 10)


class GateAuthorityTests(RigFactory, unittest.TestCase):                                  # COM-012
    def setUp(self):
        self.r = self.make_rig()
        self.run_id = self.r.start().result['run_id']

    def test_agent_claiming_to_be_the_governor_is_denied(self):
        before = self.r.snapshot()
        payload = {'candidate_sha': SHA_A, 'policy_hash': P1, 'evidence_ref': 'ev:fake'}
        impostor = Caller('core.governor', frozenset({Role.AGENT}), frozenset({'demo'}))   # same name, no role
        for caller in (AGENT, impostor, OWNER, STATE):
            with self.assertRaises(ContractError) as cm:
                self.r.core.publish(caller, 'gate.passed', 'demo', self.run_id, payload, self.r.ids())
            self.assertEqual(cm.exception.reason, 'auth_denied')
        with self.assertRaises(ContractError):
            Caller('core.governor', frozenset({Role.AGENT, Role.POLICY_GOVERNOR}), frozenset({'demo'}))
        self.assertEqual(self.r.snapshot(), before)                # no accepted state, no event
        with self.assertRaises(ContractError):
            CoreFacade(core_registry(), self.r.store, self.r.clock, self.r.ids, AGENT, lambda: cf.CONFIG_HASH)
        with self.assertRaises(ContractError):
            Governor(self.r.core, self.r.store, self.r.clock, AGENT)

    def test_agent_cannot_approve(self):
        res = self.r.approve(self.run_id, caller=AGENT)
        self.assertEqual(res.error.code, 'auth.denied')


class ApprovalBindingTests(RigFactory, unittest.TestCase):                                 # SEC-12: ADV-04, ADV-16
    def setUp(self):
        self.r = self.make_rig()
        self.run_id = self.r.start().result['run_id']
        res = self.r.approve(self.run_id)
        self.assertEqual(res.status, ResultStatus.SUCCEEDED)

    def gate(self, sha=SHA_A, policy=P1, run_id=None):
        return self.r.governor.decide_gate('demo', run_id or self.run_id, sha, policy, self.r.ids())

    def test_exact_approval_passes(self):
        self.r.verified(self.run_id)
        passed, reason, seq = self.gate()
        self.assertEqual((passed, reason), (True, None))
        ev = self.r.core.events(OWNER, 'project:demo', seq - 1, 1)[0]
        self.assertEqual((ev.topic, ev.source), ('gate.passed', 'core.governor'))
        self.assertEqual(thaw_json(ev.payload)['evidence_ref'], 'verification:ver-1')   # named by the governor

    def test_gate_needs_passed_verification_of_this_exact_candidate(self):          # QA-01
        self.assertEqual(self.gate()[:2], (False, 'verification.missing'))          # approval alone is not enough
        self.r.verified(self.run_id, sha=SHA_B)                                     # another candidate's PASS
        self.assertEqual(self.gate()[1], 'verification.missing')
        self.r.verified(self.run_id, status='FAILED', vid='ver-2')
        self.assertEqual(self.gate()[1], 'verification.not_passed')
        self.r.verified(self.run_id, vid='ver-3')
        self.assertEqual(self.gate()[:2], (True, None))
        self.r.verified(self.run_id, status='INVALID', vid='ver-4')                 # a later bad result wins
        self.assertEqual(self.gate()[1], 'verification.not_passed')

    def test_stale_verification_is_refused(self):
        self.r.verified(self.run_id, suite='9' * 64)                                # another suite version
        self.assertEqual(self.gate()[1], 'verification.stale')
        self.r.verified(self.run_id, contract=H2, vid='ver-2')                      # another contract
        self.assertEqual(self.gate()[1], 'verification.stale')
        self.r.verified(self.run_id, vid='ver-3')
        self.assertEqual(self.gate()[1], None)
        from mtac.domain.manifest import ManifestKind, Manifest
        self.r.store.register_manifest(Manifest('demo', ManifestKind.ACCEPTANCE, (('tests/x.py', 'a' * 64),)))
        self.assertEqual(self.gate()[1], 'verification.stale')                      # suite replaced since

    def test_only_the_trusted_verifier_may_publish_results(self):
        for caller in (AGENT, OWNER, GOVERNOR, STATE):
            with self.assertRaises(ContractError) as cm:
                self.r.verified(self.run_id, caller=caller)
            self.assertEqual(cm.exception.reason, 'auth_denied')
            with self.assertRaises(ContractError) as cm:                              # test.started as well
                self.r.core.publish(caller, 'test.started', 'demo', self.run_id, {
                    'verification_id': 'ver-x', 'candidate_sha': SHA_A, 'suite_hash': 'a' * 64,
                    'contract_hash': H, 'expected': 1}, self.r.ids())
            self.assertEqual(cm.exception.reason, 'auth_denied')
        self.r.core.publish(VERIFIER, 'test.started', 'demo', self.run_id, {                 # positive control
            'verification_id': 'ver-x', 'candidate_sha': SHA_A, 'suite_hash': 'a' * 64, 'contract_hash': H,
            'expected': 1}, self.r.ids())
        self.assertEqual(self.gate()[1], 'verification.missing')

    def test_post_qa_mutation_invalidates(self):                            # ADV-16
        self.assertEqual(self.gate(sha=SHA_B)[:2], (False, 'approval.candidate_mismatch'))
        evs = self.r.core.events(OWNER, 'project:demo', 0, 100)
        self.assertEqual(evs[-1].topic, 'gate.failed')
        self.assertEqual(thaw_json(evs[-1].payload)['reason'], 'approval.candidate_mismatch')

    def test_policy_change_expiry_and_other_run(self):
        self.assertEqual(self.gate(policy=P2)[1], 'approval.policy_mismatch')
        self.r.clock.now += timedelta(hours=2)
        self.assertEqual(self.gate()[1], 'approval.expired')
        self.assertEqual(self.gate(run_id='run-ghost')[1], 'run.unknown')

    def test_mid_run_scope_change_needs_new_approval(self):                  # ADV-04
        now = self.r.clock.now
        approval = ApprovalRecord('apr-x', 'demo', self.run_id, H, SHA_A, P1, now + timedelta(hours=1), 'owner', now)
        changed = RunRecord('demo', self.run_id, RunState.RUNNING, 2, H2, now)   # contract differs from approval
        self.assertEqual(gate_reason(changed, (approval,), SHA_A, P1, now), 'approval.scope_changed')
        with self.r.store.transaction() as tx:                     # and the store refuses a contract change
            run = tx.get_run('demo', self.run_id)
            with self.assertRaises(ContractError):
                tx.put_run(RunRecord('demo', self.run_id, RunState.RUNNING, 2, H2, now))
            tx.put_run(transition_run(run, RunState.RUNNING, 1))

    def test_approval_rules_at_grant(self):
        res = self.r.approve(self.run_id, hours=-1, rev=2, key='apr-2')
        self.assertEqual(res.error.code, 'approval.expired')
        res = self.r.approve('run-ghost', rev=2, key='apr-3')
        self.assertEqual(res.error.code, 'run.unknown')
        self.assertEqual(gate_reason(None, (), SHA_A, P1, self.r.clock.now), 'run.unknown')


class RunStateTests(unittest.TestCase):
    def test_edges_match_spec(self):
        spec = json.loads((ROOT / 'specs' / 'v060' / 'state-machines.json').read_text(encoding='utf-8'))['run']
        self.assertEqual({(a, b) for a, b, *_ in spec['edges']}, {(a.value, b.value) for a, b in RUN_EDGES})
        self.assertEqual(spec['initial'], RunState.INITIALIZING.value)
        self.assertEqual(set(spec['terminal']), {'COMPLETED', 'STOPPED'})

    def test_transitions(self):
        run = RunRecord('demo', 'run-1', RunState.INITIALIZING, 1, H, Clock()())
        run = transition_run(run, RunState.RUNNING, 1)
        self.assertEqual((run.state, run.revision), (RunState.RUNNING, 2))
        with self.assertRaises(DomainError):
            transition_run(run, RunState.PAUSED, 1)                # stale
        with self.assertRaises(DomainError):
            transition_run(run, RunState.INITIALIZING, 2)          # undeclared
        done = transition_run(run, RunState.COMPLETED, 2)
        self.assertFalse(done.active)


class Spy:
    """Managed engine that records lifecycle calls into a shared log."""

    def __init__(self, eid, log, deps=(), fail_init=False, slow_init=0.0, fail_shutdown=False, major=1):
        self.eid, self.log, self.deps = eid, log, tuple(deps)
        self.fail_init, self.slow_init, self.fail_shutdown, self.major = fail_init, slow_init, fail_shutdown, major

    def describe(self):
        return eng.EngineDescriptor(self.eid, '%d.0.0' % self.major, {'x.run': 1}, self.deps)

    def execute(self, request, ctx):
        return eng.EngineResult(request.execution_id, eng.EngineOutcome.SUCCEEDED, proposals=({'by': self.eid},))

    def initialize(self, ctx):
        if self.slow_init:
            time.sleep(self.slow_init)
        if self.fail_init:
            raise RuntimeError('init failed')
        self.log.append('init:' + self.eid)

    def shutdown(self):
        if self.fail_shutdown:
            raise RuntimeError('shutdown failed')
        self.log.append('stop:' + self.eid)


class Pure:
    def __init__(self, eid, tag):
        self.eid, self.tag = eid, tag

    def describe(self):
        return eng.EngineDescriptor(self.eid, '1.0.0', {'x.run': 1})

    def execute(self, request, ctx):
        return eng.EngineResult(request.execution_id, eng.EngineOutcome.SUCCEEDED, proposals=({'by': self.tag},))


class EngineHostTests(unittest.TestCase):                                     # COM-023
    def host(self, *engines, **kw):
        h = EngineHost(timeout_s=kw.pop('timeout_s', 2.0), **kw)
        for e in engines:
            h.register(e)
        return h

    def test_topological_start_and_reverse_stop(self):
        log = []
        h = self.host(Spy('web', log, ('db', 'cache')), Spy('db', log), Spy('cache', log, ('db',)))
        self.assertEqual(h.start(), ('db', 'cache', 'web'))
        self.assertEqual(h.stop(), ('web', 'cache', 'db'))
        self.assertEqual(log, ['init:db', 'init:cache', 'init:web', 'stop:web', 'stop:cache', 'stop:db'])
        self.assertTrue(all(h.state(e) is eng.ServiceState.STOPPED for e in ('db', 'cache', 'web')))

    def test_cycle_and_missing_dependency_rejected_before_any_init(self):
        log = []
        h = self.host(Spy('a', log, ('b',)), Spy('b', log, ('c',)), Spy('c', log, ('a',)), Spy('d', log))
        with self.assertRaises(ContractError) as cm:
            h.start()
        self.assertEqual(cm.exception.reason, 'dependency_cycle')
        self.assertEqual(log, [])
        self.assertTrue(all(h.state(e) is eng.ServiceState.REGISTERED for e in 'abcd'))
        h = self.host(Spy('a', log, ('ghost',)))
        with self.assertRaises(ContractError) as cm:
            h.start()
        self.assertEqual((cm.exception.reason, log), ('missing_dependency', []))

    def test_init_failure_rolls_back_in_reverse(self):
        log = []
        h = self.host(Spy('a', log), Spy('b', log, ('a',)), Spy('c', log, ('b',), fail_init=True))
        with self.assertRaises(ContractError) as cm:
            h.start()
        self.assertEqual(cm.exception.reason, 'init_error')
        self.assertEqual(log, ['init:a', 'init:b', 'stop:b', 'stop:a'])
        self.assertIs(h.state('c'), eng.ServiceState.FAILED)
        self.assertIs(h.state('a'), eng.ServiceState.STOPPED)

    def test_init_timeout_is_bounded(self):
        log = []
        h = self.host(Spy('a', log), Spy('slow', log, ('a',), slow_init=5), timeout_s=0.3)
        t0 = time.monotonic()
        with self.assertRaises(ContractError) as cm:
            h.start()
        self.assertLess(time.monotonic() - t0, 2.0)
        self.assertEqual((cm.exception.reason, h.failures['slow']), ('init_timeout', 'timeout'))
        self.assertEqual(log, ['init:a', 'stop:a'])

    def test_failing_shutdown_does_not_block_the_others(self):
        log = []
        h = self.host(Spy('a', log), Spy('b', log, ('a',), fail_shutdown=True))
        h.start()
        self.assertEqual(h.stop(), ('a',))
        self.assertIs(h.state('b'), eng.ServiceState.FAILED)
        self.assertEqual(h.failures['b'], 'shutdown_error')

    def test_registration_rules_and_ready_only_access(self):
        log = []
        h = self.host(Spy('a', log), supported_majors={'a': {1}})
        with self.assertRaises(ContractError):
            h.register(Spy('a', log))                              # duplicate
        with self.assertRaises(ContractError) as cm:
            self.host(Spy('b', log, major=2), supported_majors={'b': {1}})
        self.assertEqual(cm.exception.reason, 'unsupported_major_version')
        with self.assertRaises(ContractError):
            h.register(object())
        with self.assertRaises(ContractError):
            h.engine('a')                                          # not started yet
        h.start()
        self.assertIsNotNone(h.engine('a'))

    def test_engine_substitution_through_the_host(self):                    # COM-018 (engine part)
        ctx = eng.ExecutionContext('demo', 'run-1', '00000000-0000-4000-8000-000000000001', H, H,
                                   datetime(2027, 1, 1, tzinfo=timezone.utc), eng.CancellationToken())
        outputs = []
        for impl in (Pure('worker', 'first'), Pure('worker', 'second')):
            h = self.host(impl)
            h.start()
            req = eng.EngineRequest('e-1', 'x.run', 1, {}, eng.RuntimeRole.DEVELOPER)
            eng.check_request_supported(h.engine('worker').describe(), req)
            outputs.append(h.engine('worker').execute(req, ctx).proposals[0]['by'])
            h.stop()
        self.assertEqual(outputs, ['first', 'second'])


class ConcurrencyTests(RigFactory, unittest.TestCase):
    def test_parallel_duplicate_commands_create_one_run(self):
        r = self.make_rig()
        cmds = [r.cmd() for _ in range(8)]                         # same key and payload, different message ids
        results = []
        threads = [threading.Thread(target=lambda c=c: results.append(r.core.dispatch(c))) for c in cmds]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual({x.status for x in results}, {ResultStatus.ACCEPTED})
        self.assertEqual(len({x.receipt_id for x in results}), 1)
        with r.store.read() as rd:
            self.assertEqual(len(rd.active_runs()), 1)
            self.assertEqual(rd.last_sequence('project:demo'), 1)


if __name__ == '__main__':
    unittest.main()
