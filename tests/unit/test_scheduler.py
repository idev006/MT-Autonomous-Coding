"""WP-P06-07: the scheduler (blueprint §7; TD-003 rev 2 + R1-R6, T1/T2; TD-006; TD-007; TD-008 + A1) and REC-01
durable checkpoint (RTM MAC-009; test plan G06 "replay equals oracle under randomized interleavings").

SQLite store, the approved three-task plan chain of the P05 fixtures (t-model -> t-store -> t-service), a fake engine
+ capture and a fake verifier that publishes v2 test.completed under the verifier identity exactly as the trusted
verifier does. Harness approvals here are test approvals, not owner approvals. Synthetic, offline."""
import hashlib
import json
import random
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mtac.communication.topics import core_registry                                       # noqa: E402
from mtac.core.facade import CoreFacade                                                    # noqa: E402
from mtac.core.governor import Governor                                                    # noqa: E402
from mtac.core.scheduler import ImplementResult, Scheduler, VerifyResult, classify         # noqa: E402
from mtac.domain.lease import FailureClass as F                                            # noqa: E402
from mtac.domain.task import PIPELINE, TaskState as T                                      # noqa: E402
from mtac.domain.verification import refs_sha256                                           # noqa: E402
from mtac.infrastructure.runtime_store import SQLiteRuntimeStore                           # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                   # noqa: E402
from mtac.ports.messages import Caller, Command, ContractError, Query, Role                 # noqa: E402
import contract_fixtures as cf                                                             # noqa: E402
import test_acceptance as tac                                                              # noqa: E402
import test_core as tc                                                                     # noqa: E402

TASKS = ('t-model', 't-store', 't-service')
SECURITY = Caller('core.security', frozenset({Role.SECURITY_GOVERNOR}), frozenset({'demo'}))
TASK_TOPICS = ('task.started', 'task.state_changed', 'task.blocked', 'task.accepted')


class FakeEffects:
    """Agent execution + capture, and verification. `plan` maps (task_id, attempt ordinal) to outcomes."""

    def __init__(self, rig):
        self.rig = rig
        self.impl = {}                   # (task, ordinal) -> reason (failure) ; default success
        self.verdict = {}                # (task, ordinal) -> (status, reason) ; default PASSED
        self.full = ('PASSED', 'tests.passed')
        self.calls = []
        self.scopes = []

    def implement(self, *, project_id, run_id, task_id, attempt, brief, budget_minutes, token, correlation_id):
        self.calls.append(('implement', task_id, attempt.ordinal, attempt.base_commit))
        reason = self.impl.get((task_id, attempt.ordinal))
        if reason is not None:
            return ImplementResult(reason=reason, provider_ref='session-%s' % attempt.attempt_id[-4:])
        sha = hashlib.sha1(('%s|%s' % (attempt.attempt_id, attempt.base_commit)).encode()).hexdigest()
        tree = hashlib.sha1(('tree|' + sha).encode()).hexdigest()
        self.rig.core.publish(tc.CAPTURE, 'candidate.created', project_id, run_id, {    # as pipeline.implement does
            'attempt_id': attempt.attempt_id, 'candidate_sha': sha, 'base_commit': attempt.base_commit, 'tree': tree,
            'changed_files': 1}, correlation_id)
        return ImplementResult(candidate_sha=sha, provider_ref='session-%s' % attempt.attempt_id[-4:])

    def verify(self, *, project_id, run_id, candidate_sha, attempt_id, scope, token, correlation_id):
        ordinal = self.rig.ordinal(attempt_id)
        if scope.kind == 'TASK':
            status, reason = self.verdict.get((scope.task_id, ordinal), ('PASSED', 'tests.passed'))
            set_hash = refs_sha256(scope.refs)
        else:
            status, reason = self.full
            set_hash = '9' * 64
        self.calls.append(('verify', scope.kind, scope.task_id, candidate_sha, scope.base_commit))
        self.scopes.append((scope.kind, scope.task_id, tuple(scope.refs)))
        vid = 'ver-%d' % len(self.calls)
        payload = tc.completed(candidate_sha, status, vid, self.rig.contract.hash, scope=scope.kind,
                               task_id=scope.task_id, set_hash=set_hash)
        payload['reason'] = reason
        self.rig.core.publish(tc.VERIFIER, 'test.completed', project_id, run_id, payload, correlation_id)
        return VerifyResult(status, reason, vid, digest=reason)


class Rig:
    def __init__(self, test, seed=None):
        d = Path(tempfile.mkdtemp(prefix='mtac sched ทดสอบ '))
        test.addCleanup(shutil.rmtree, d, True)
        self.db = d / 'core.sqlite3'
        self.store = SQLiteStore(self.db)
        test.addCleanup(lambda: self.store.close())
        self.store.register_project('demo')
        cf.register_demo(self.store, 'demo')
        self.contract = cf.demo_contract('demo')
        chain = tac.AccChain('demo')
        acc = chain.approve_acc()
        with self.store.transaction() as tx:
            tx.put_plan(chain.p)
            tx.put_acceptance(acc)
        self.plan_id, self.acc_id = chain.p.id, acc.id
        self.rt = SQLiteRuntimeStore(self.store)
        self.clock, self.ids = tc.Clock(), tc.Ids()
        self.core = CoreFacade(core_registry(), self.store, self.clock, self.ids, tc.STATE, lambda: cf.CONFIG_HASH,
                               runtime=self.rt)
        self.gov = Governor(self.core, self.store, self.clock, tc.GOVERNOR)
        self.fx = FakeEffects(self)
        self.sched = self.scheduler()
        rig = tc.Rig.__new__(tc.Rig)
        rig.core, rig.clock, rig.ids, rig.store = self.core, self.clock, self.ids, self.store
        self.cmds = rig
        res = self.core.dispatch(rig.cmd(contract_hash=self.contract.hash))
        assert res.status.value == 'ACCEPTED', res.error
        self.run_id = res.result['run_id']

    def reopen(self):
        """A real restart: close the database, open it again and rebuild every service from durable state."""
        self.store.close()
        self.store = SQLiteStore(self.db)
        self.rt = SQLiteRuntimeStore(self.store)
        self.core = CoreFacade(core_registry(), self.store, self.clock, self.ids, tc.STATE, lambda: cf.CONFIG_HASH,
                               runtime=self.rt)
        self.gov = Governor(self.core, self.store, self.clock, tc.GOVERNOR)
        self.cmds.core, self.cmds.store = self.core, self.store
        self.sched = self.scheduler()

    def scheduler(self):
        return Scheduler(self.core, self.store, self.rt, self.gov, self.fx, self.clock, self.ids, 'core.scheduler',
                         jitter=lambda: 0.5, poll_s=0.05,
                         security=SECURITY)

    def materialize(self):
        return self.sched.materialize('demo', self.run_id, self.plan_id, self.acc_id)

    def step(self):
        return self.sched.step('demo', self.run_id)

    def drive(self, n=200):
        return self.sched.drive('demo', self.run_id, n)

    def tasks(self):
        return {t.task_id: t for t in self.rt.tasks('demo', self.run_id)}

    def run(self):
        with self.store.read() as r:
            return r.get_run('demo', self.run_id)

    def project_revision(self):
        with self.store.read() as r:
            return r.project_revision('demo')

    def ordinal(self, attempt_id):
        for t in TASKS:
            for a in self.rt.attempts('demo', self.run_id, t):
                if a.attempt_id == attempt_id:
                    return a.ordinal
        raise KeyError(attempt_id)

    def approve(self, sha):
        exp = (self.clock.now + timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
        res = self.core.dispatch(self.cmds.cmd('approval.submit', rev=self.project_revision(), key=self.ids(),
                                               run_id=self.run_id, candidate_sha=sha,
                                               policy_hash=self.contract.policy_manifest_hash, expires_at=exp))
        assert res.status.value == 'SUCCEEDED', res.error

    def events(self):
        return self.core.events(tc.OWNER, 'project:demo', 0, 1000)

    def drive_to_end(self, limit=60):
        """Drive, approving each candidate that waits for review (harness approvals, not owner approvals)."""
        for _ in range(limit):
            res = self.drive()
            last = res[-1]
            if last.kind == 'awaiting_approval':
                self.approve(last.detail)
                continue
            if last.kind in ('terminal',) or not self.run().active:
                return
        raise AssertionError('run did not end')


def send_intent(rig, topic):
    run = rig.run()
    key = 'i-%s' % rig.ids()[-8:]
    return rig.core.dispatch(Command(topic, 1, rig.ids(), rig.ids(), tc.OWNER, 'demo',
                                     {'expected_revision': run.revision, 'idempotency_key': key}, run.revision, key,
                                     rig.run_id))


RUN_TOPICS = ('run.state_changed', 'run.paused', 'run.resumed', 'run.completed', 'run.stopped')


def replay(events, run_id):
    """REC-01 replay: run state and, per task, state, revision, attempts and current candidate rebuilt from the
    journal alone (payloads of the durable task and run events)."""
    tasks, run = {}, 'INITIALIZING'
    for e in events:
        if e.run_id != run_id:
            continue
        if e.topic in RUN_TOPICS:
            run = e.payload['to']
        if e.topic not in TASK_TOPICS:
            continue
        t = tasks.setdefault(e.task_id, {'attempts': 0, 'candidate': None})
        if e.topic == 'task.started':
            t.update(state='IMPLEMENTING', revision=e.payload['revision'])
            t['attempts'] += 1
        else:
            t.update(state=e.payload['to'], revision=e.payload['revision'])
            if e.payload['candidate_sha'] is not None:
                t['candidate'] = e.payload['candidate_sha']
    return run, tasks


BLOCKING = ('BLOCK_TASK', 'BLOCK_AND_STOP')


def replay_extra(events, run_id, base_commit):
    """W-4 / TD-011 item 2: each task's hold and the run's chain head, rebuilt from the journal alone."""
    hold, head = {}, base_commit
    for e in events:
        if e.run_id != run_id or e.topic not in TASK_TOPICS or e.topic == 'task.started':
            continue
        if e.topic == 'task.blocked':
            hold[e.task_id] = e.payload['action'] in BLOCKING
        if e.payload['to'] == 'ACCEPTED':
            head = e.payload['candidate_sha']
    return hold, head


SPEC_TASK = json.loads((Path(__file__).resolve().parents[2] / 'specs' / 'v060' / 'state-machines.json').read_text(encoding='utf-8'))['task']
SPEC_EDGES = {(a, b) for a, b, *_ in SPEC_TASK['edges']}
SPEC_PIPELINE = ('IMPLEMENTING', 'TESTING', 'VERIFYING', 'REVIEWING')


def model_violations(events, run_id, depends_on):
    """W-4 / TD-011 item 3: an independent expected-state model of the journal (written here, from the spec's task
    edges and TD-003/TD-007 rules, without the scheduler's domain functions). Returns the list of violations."""
    bad, state, attempts, last_action = [], {}, {}, {}
    approved, gated, ended = set(), set(), False
    for e in events:
        if e.run_id != run_id:
            continue
        if ended and e.topic in TASK_TOPICS:
            bad.append(('after_run_end', e.sequence))                                    # TD-010 A1 (m1)
        if e.topic == 'approval.granted':
            approved.add(e.payload['candidate_sha'])
        elif e.topic == 'gate.passed':
            gated.add(e.payload['candidate_sha'])
        elif e.topic == 'run.completed':
            if any(state.get(t) != 'ACCEPTED' for t in depends_on):
                bad.append(('completed_early', e.sequence))
        if e.topic in ('run.completed', 'run.stopped'):
            ended = True
        if e.topic not in TASK_TOPICS:
            continue
        tid = e.task_id
        src = state.get(tid, SPEC_TASK['initial'])
        dst = 'IMPLEMENTING' if e.topic == 'task.started' else e.payload['to']
        if e.topic != 'task.started' and e.payload['from'] != src:
            bad.append(('from_mismatch', e.sequence))
        if (src, dst) not in SPEC_EDGES:
            bad.append(('edge', src, dst, e.sequence))
        if src == 'BACKLOG' and any(state.get(d) != 'ACCEPTED' for d in depends_on[tid]):
            bad.append(('dependency', tid, e.sequence))
        if src == 'BLOCKED' and dst == 'READY' and (last_action.get(tid) != 'RETRY' or attempts.get(tid, 0) >= 3):
            bad.append(('retry', tid, e.sequence))
        if dst == 'IMPLEMENTING':
            attempts[tid] = attempts.get(tid, 0) + 1
            if attempts[tid] > 3:
                bad.append(('attempts', tid, e.sequence))
        if dst == 'ACCEPTED':
            sha = e.payload['candidate_sha']
            if sha not in approved or sha not in gated:
                bad.append(('accepted_without_approval_and_gate', tid, e.sequence))
        if e.topic == 'task.blocked':
            last_action[tid] = e.payload['action']
        state[tid] = dst
        if sum(s in SPEC_PIPELINE for s in state.values()) > 1:
            bad.append(('pipeline', e.sequence))
    return bad


def projection(events, run_id):
    """Replay oracle: task states rebuilt from the journal alone."""
    states = {}
    for e in events:
        if e.run_id != run_id or e.topic not in TASK_TOPICS:
            continue
        states[e.task_id] = 'IMPLEMENTING' if e.topic == 'task.started' else e.payload['to']
    return states


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.rig = Rig(self)

    def test_task_oracle_is_cumulative_over_accepted_tasks(self):
        # R14 / TD-006: a task is verified against its own refs plus every ACCEPTED task's refs in the chain
        self.rig.materialize()
        real = self.rig.rt.oracle_refs
        distinct = {t: (('tests/test_acceptance.py', 'test_' + t.replace('-', '_')),) for t in TASKS}
        self.rig.rt.oracle_refs = lambda p, r: {t: distinct[t] for t in real(p, r)}       # one ref per task
        refs = self.rig.rt.oracle_refs('demo', self.rig.run_id)
        self.rig.drive_to_end()
        got = {tid: set(r) for kind, tid, r in self.rig.fx.scopes if kind == 'TASK'}
        self.assertEqual(got['t-model'], set(refs['t-model']))
        self.assertEqual(got['t-store'], set(refs['t-model']) | set(refs['t-store']))
        self.assertEqual(got['t-service'], set(refs['t-model']) | set(refs['t-store']) | set(refs['t-service']))
        self.assertLess(len(got['t-model']), len(got['t-service']))

    def test_materialize_binds_plan_acceptance_and_oracles(self):
        c = self.rig.materialize()
        self.assertEqual((c.plan_id, c.acceptance_id, c.chain_head), ('plan-main', 'acc-main', '1' * 40))
        ts = self.rig.tasks()
        self.assertEqual([ts[t].state for t in TASKS], [T.BACKLOG] * 3)
        self.assertEqual(ts['t-store'].depends_on, ('t-model',))
        self.assertEqual(self.rig.rt.oracle_refs('demo', self.rig.run_id)['t-model'],
                         (('tests/test_acceptance.py', 'test_room_booking'),))
        brief, budget = self.rig.rt.brief('demo', self.rig.run_id, 't-model')
        self.assertTrue(brief.startswith('Task t-model'))
        self.assertEqual(budget, 120)
        with self.assertRaises(ContractError):
            self.rig.materialize()                                                         # write-once

    def test_happy_path_three_tasks_one_chain(self):
        before = self.rig.project_revision()
        self.rig.materialize()
        res = self.rig.drive()
        self.assertEqual([r.kind for r in res], ['running', 'promoted', 'started', 'captured', 'reviewing',
                                                 'awaiting_approval'])
        self.rig.drive_to_end()
        run = self.rig.run()
        self.assertEqual(run.state.value, 'COMPLETED')
        ts = self.rig.tasks()
        self.assertEqual({t: ts[t].state for t in TASKS}, {t: T.ACCEPTED for t in TASKS})
        impl = [c for c in self.rig.fx.calls if c[0] == 'implement']
        self.assertEqual([c[1] for c in impl], list(TASKS))
        # chain (TD-006 R13): each attempt starts from the previously accepted candidate
        cands = [self.rig.sched._candidate('demo', self.rig.run_id, t) for t in TASKS]
        self.assertEqual([c[3] for c in impl], ['1' * 40] + cands[:2])
        control = self.rig.rt.control('demo', self.rig.run_id)
        self.assertEqual(control.chain_head, cands[-1])
        self.assertTrue(control.final_suite_passed)
        full = [c for c in self.rig.fx.calls if c[0] == 'verify' and c[1] == 'FULL']
        self.assertEqual([(c[3], c[4]) for c in full], [(cands[-1], cands[1])])
        self.assertEqual(self.rig.project_revision(), before + 3)                         # only the 3 approvals
        topics = [e.topic for e in self.rig.events() if e.run_id == self.rig.run_id]
        self.assertEqual(topics.count('approval.required'), 3)
        self.assertEqual(topics.count('gate.passed'), 3)
        self.assertEqual(topics.count('task.accepted'), 3)
        self.assertEqual(topics[-1], 'run.completed')

    def test_pipeline_holds_one_candidate(self):
        self.rig.materialize()
        self.rig.drive()                                                                   # t-model REVIEWING
        ts = self.rig.tasks()
        self.assertIs(ts['t-model'].state, T.REVIEWING)
        self.assertEqual(self.rig.step().kind, 'awaiting_approval')
        self.assertEqual([t for t in ts.values() if t.state in PIPELINE], [ts['t-model']])
        lease = self.rig.rt.lease('demo', self.rig.run_id, 't-model')
        self.assertTrue(lease.released)                                                    # R2

    def test_retry_then_identical_failures_stop(self):
        self.rig.materialize()
        self.rig.fx.verdict[('t-model', 1)] = ('FAILED', 'tests.failed')
        self.rig.fx.verdict[('t-model', 2)] = ('FAILED', 'tests.failed')
        res = self.rig.drive()
        kinds = [r.kind for r in res]
        self.assertEqual(kinds.count('blocked'), 2)
        t = self.rig.tasks()['t-model']
        self.assertEqual((t.state, t.attempts_used, t.hold), (T.BLOCKED, 2, True))       # identical digest: held
        self.assertEqual(res[-1].kind, 'stopped')
        self.assertEqual(res[-1].detail, 'no_eligible_tasks')                             # §7 no infinite loop
        self.assertEqual(self.rig.run().state.value, 'STOPPED')

    def test_three_attempts_then_held(self):
        self.rig.materialize()
        for n, reason in ((1, 'provider.failed'), (2, 'candidate.empty'), (3, 'provider.timed_out')):
            self.rig.fx.impl[('t-model', n)] = reason
        res = self.rig.drive()
        t = self.rig.tasks()['t-model']
        self.assertEqual((t.state, t.attempts_used, t.hold), (T.BLOCKED, 3, True))
        self.assertEqual(len(self.rig.rt.attempts('demo', self.rig.run_id, 't-model')), 3)
        self.assertEqual(res[-1].detail, 'no_eligible_tasks')

    def test_stopping_classes(self):
        cases = (('provider.quota_exhausted', 'quota_exhausted'), ('provider.auth_failed', 'auth_invalid'),
                 ('candidate.git_metadata', 'security'), ('weird.thing', 'unclassified'))
        for reason, stop in cases:
            with self.subTest(reason=reason):
                rig = Rig(self)
                rig.materialize()
                rig.fx.impl[('t-model', 1)] = reason
                res = rig.drive()
                self.assertEqual((res[-1].kind, res[-1].detail), ('stopped', stop))
                t = rig.tasks()['t-model']
                self.assertEqual(t.state, T.BLOCKED)
                self.assertEqual(t.attempts_used, 1)                                      # no automatic retry

    def test_security_findings_publish_policy_violation_in_the_same_commit(self):
        # TD-003 item 5 row, TD-009: capture and launch findings, one v2 event each, committed with task.blocked
        for reason, kind in (('candidate.git_metadata', 'CAPTURE'), ('gateway.paid_spend_denied', 'LAUNCH')):
            with self.subTest(reason=reason):
                rig = Rig(self)
                rig.materialize()
                rig.fx.impl[('t-model', 1)] = reason
                res = rig.drive()
                self.assertEqual((res[-1].kind, res[-1].detail), ('stopped', 'security'))
                ev = [e for e in rig.events() if e.topic == 'security.policy_violation']
                self.assertEqual(len(ev), 1)
                p = ev[0].payload
                self.assertEqual((ev[0].schema_version, p['kind'], p['finding'], p['task_id'], ev[0].source),
                                 (3, kind, reason, 't-model', 'core.security'))     # v3: TD-012..018 R2
                blocked = [e for e in rig.events() if e.topic == 'task.blocked'][0]
                self.assertEqual(blocked.sequence + 1, ev[0].sequence)                # same commit, in order
                self.assertEqual(blocked.payload['failure_class'], 'SECURITY')
                self.assertTrue(rig.tasks()['t-model'].hold)

    def test_a_crash_in_a_security_commit_leaves_neither_event(self):
        self.rig.materialize()
        self.rig.fx.impl[('t-model', 1)] = 'candidate.git_metadata'
        self.rig.step(); self.rig.step(); self.rig.step()                                  # IMPLEMENTING

        def crash(*a, **kw):
            raise OSError('power loss')
        self.rig.rt.add_checkpoint = crash
        with self.assertRaises(OSError):
            self.rig.step()
        del self.rig.rt.add_checkpoint
        topics = [e.topic for e in self.rig.events()]
        self.assertNotIn('security.policy_violation', topics)
        self.assertNotIn('task.blocked', topics)

    def test_a_security_outcome_without_the_identity_is_refused(self):
        self.rig.materialize()
        self.rig.sched = Scheduler(self.rig.core, self.rig.store, self.rig.rt, self.rig.gov, self.rig.fx,
                                   self.rig.clock, self.rig.ids, 'core.scheduler', jitter=lambda: 0.5)
        self.rig.fx.impl[('t-model', 1)] = 'candidate.git_metadata'
        self.rig.step(); self.rig.step(); self.rig.step()
        with self.assertRaises(ContractError):
            self.rig.step()                                                                # fail closed, rolled back
        self.assertIs(self.rig.tasks()['t-model'].state, T.IMPLEMENTING)

    def test_integrity_quarantines_and_stops(self):
        self.rig.materialize()
        self.rig.fx.verdict[('t-model', 1)] = ('INVALID', 'suite.tampered_during_run')
        res = self.rig.drive()
        t = self.rig.tasks()['t-model']
        self.assertIs(t.state, T.QUARANTINED)
        self.assertEqual((res[-1].kind, res[-1].detail), ('stopped', 'integrity'))
        self.assertEqual([e.payload['to'] for e in self.rig.events() if e.topic == 'task.state_changed'
                          and e.task_id == 't-model'][-2:], ['VERIFYING', 'QUARANTINED'])

    def test_invalid_other_reasons_stop_the_run(self):
        self.rig.materialize()
        self.rig.fx.verdict[('t-model', 1)] = ('INVALID', 'suite.missing_oracle')
        res = self.rig.drive()
        self.assertEqual((res[-1].kind, res[-1].detail), ('stopped', 'unclassified'))

    def test_network_backoff(self):
        self.rig.materialize()
        self.rig.fx.impl[('t-model', 1)] = 'provider.network_transient'
        res = self.rig.drive()
        self.assertEqual(res[-1].kind, 'waiting')
        t = self.rig.tasks()['t-model']
        self.assertEqual((t.state, t.not_before), (T.READY, self.rig.clock.now + timedelta(seconds=15)))
        self.rig.clock.now += timedelta(seconds=16)
        self.assertEqual(self.rig.step().kind, 'started')

    def test_review_rejected_is_held(self):
        self.rig.materialize()
        self.rig.drive()
        sha = self.rig.sched._candidate('demo', self.rig.run_id, 't-model')
        exp = (self.rig.clock.now + timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
        res = self.rig.core.dispatch(self.rig.cmds.cmd('approval.submit', rev=self.rig.project_revision(), key='a-x',
                                                       run_id=self.rig.run_id, candidate_sha=sha, policy_hash='e' * 64,
                                                       expires_at=exp))                   # wrong policy
        self.assertEqual(res.status.value, 'SUCCEEDED')
        r = self.rig.step()
        self.assertEqual((r.kind, r.detail), ('blocked', 'REVIEW_REJECTED/approval.policy_mismatch'))
        t = self.rig.tasks()['t-model']
        self.assertEqual((t.state, t.hold), (T.BLOCKED, True))

    def test_final_suite_failure_stops(self):
        self.rig.materialize()
        self.rig.fx.full = ('FAILED', 'tests.failed')
        self.rig.drive_to_end()
        run = self.rig.run()
        self.assertEqual(run.state.value, 'STOPPED')
        self.assertEqual(self.rig.rt.control('demo', self.rig.run_id).stop_reason, 'final_suite_failed')

    def test_operator_intents(self):
        self.rig.materialize()
        self.rig.drive()                                                                   # REVIEWING, waiting
        self.assertEqual(send_intent(self.rig, 'run.pause').status.value, 'ACCEPTED')
        self.assertEqual(self.rig.step().kind, 'paused')
        self.assertEqual(self.rig.run().state.value, 'PAUSED')
        self.assertEqual(self.rig.step().kind, 'paused')                                  # no auto-resume
        self.assertEqual(send_intent(self.rig, 'run.resume').status.value, 'ACCEPTED')
        self.assertEqual(self.rig.step().kind, 'running')                                 # fresh preflight
        self.assertEqual(send_intent(self.rig, 'run.cancel').status.value, 'ACCEPTED')
        r = self.rig.step()
        self.assertEqual((r.kind, r.detail), ('stopped', 'operator_cancel'))
        ts = self.rig.tasks()
        self.assertIs(ts['t-model'].state, T.REVIEWING)                                    # R1: keeps its state
        self.assertIs(ts['t-store'].state, T.BACKLOG)
        self.assertEqual(self.rig.step().kind, 'terminal')

    def test_cancel_cancels_ready_and_implementing(self):
        self.rig.materialize()
        self.rig.step(); self.rig.step(); self.rig.step()                                  # running, promoted, started
        self.assertIs(self.rig.tasks()['t-model'].state, T.IMPLEMENTING)
        send_intent(self.rig, 'run.cancel')
        self.assertEqual(self.rig.step().kind, 'stopped')
        self.assertIs(self.rig.tasks()['t-model'].state, T.CANCELLED)
        self.assertTrue(self.rig.rt.lease('demo', self.rig.run_id, 't-model').released)

    def test_lease_expiry_discards_the_outcome(self):
        self.rig.materialize()
        self.rig.step(); self.rig.step(); self.rig.step()                                  # IMPLEMENTING, lease 120 min
        self.rig.clock.now += timedelta(minutes=121)
        r = self.rig.step()
        self.assertEqual((r.kind, r.detail.split('/')[0]), ('blocked', 'LEASE_EXPIRED'))
        t = self.rig.tasks()['t-model']
        self.assertEqual((t.state, t.hold), (T.BLOCKED, False))                            # retried later

    def test_preflight_failure_at_start_stops(self):
        self.rig.materialize()
        from mtac.domain.manifest import ManifestKind
        self.rig.store.register_manifest(cf.manifest('demo', ManifestKind.POLICY, {'p.txt': b'changed'}))
        r = self.rig.step()
        self.assertEqual(r.kind, 'stopped')
        self.assertTrue(r.detail.startswith('preflight_'))

    def test_cancel_after_approval_publishes_no_gate(self):
        self.rig.materialize()
        sha = self.rig.drive()[-1].detail
        self.rig.approve(sha)
        send_intent(self.rig, 'run.cancel')
        self.assertEqual(self.rig.step().kind, 'stopped')
        topics = [e.topic for e in self.rig.events()]
        self.assertNotIn('gate.passed', topics)
        self.assertNotIn('gate.failed', topics)

    def test_intent_landing_inside_the_review_step_prevents_the_gate(self):
        # N1: the stop intent commits after the step read the run but before the gate transaction
        self.rig.materialize()
        sha = self.rig.drive()[-1].detail
        self.rig.approve(sha)
        original = self.rig.sched._cumulative

        def racing(*a, **kw):
            send_intent(self.rig, 'run.cancel')
            return original(*a, **kw)
        self.rig.sched._cumulative = racing
        r = self.rig.step()
        del self.rig.sched._cumulative
        self.assertEqual(r.kind, 'stopping')
        topics = [e.topic for e in self.rig.events()]
        self.assertNotIn('gate.passed', topics)
        self.assertNotIn('gate.failed', topics)
        self.assertIs(self.rig.tasks()['t-model'].state, T.REVIEWING)

    def test_a_lease_lost_during_an_effect_discards_the_outcome(self):
        # N2: the post-effect fenced commit refuses an outcome whose lease expired while the effect ran
        self.rig.materialize()
        self.rig.step(); self.rig.step(); self.rig.step()                                  # IMPLEMENTING
        impl = self.rig.fx.implement

        def slow_implement(**kw):
            out = impl(**kw)
            self.rig.clock.now += timedelta(minutes=121)
            return out
        self.rig.fx.implement = slow_implement
        r = self.rig.step()
        self.assertEqual(r.detail.split('/')[0], 'LEASE_EXPIRED')
        self.assertIs(self.rig.tasks()['t-model'].state, T.BLOCKED)
        self.assertNotIn(T.TESTING, [c.to_state for c in self.rig.rt.checkpoints('demo', self.rig.run_id)])
        self.rig.fx.implement = impl
        self.rig.clock.now += timedelta(minutes=1)
        self.assertEqual(self.rig.step().kind, 'promoted')                                 # bounded retry
        rig2 = Rig(self)                                                                   # same during verification
        rig2.materialize()
        rig2.step(); rig2.step(); rig2.step(); rig2.step()                                 # TESTING
        v2 = rig2.fx.verify

        def slow_verify2(**kw):
            out = v2(**kw)
            rig2.clock.now += timedelta(minutes=121)
            return out
        rig2.fx.verify = slow_verify2
        r = rig2.step()
        self.assertEqual(r.detail.split('/')[0], 'LEASE_EXPIRED')
        self.assertIs(rig2.tasks()['t-model'].state, T.BLOCKED)

    def test_an_engine_cancel_claim_without_a_cancelled_token_is_not_a_cancel(self):
        # N3: only the core's token makes a cancel
        self.rig.materialize()
        self.rig.fx.impl[('t-model', 1)] = 'provider.cancelled'
        res = self.rig.drive()
        self.assertEqual((res[-1].kind, res[-1].detail), ('stopped', 'unclassified'))
        self.assertIsNot(self.rig.tasks()['t-model'].state, T.CANCELLED)

    def test_cancel_before_open_stops_without_running(self):
        self.rig.materialize()
        self.assertEqual(send_intent(self.rig, 'run.cancel').status.value, 'ACCEPTED')
        r = self.rig.step()
        self.assertEqual((r.kind, r.detail), ('stopped', 'operator_cancel'))
        self.assertNotIn('RUNNING', [e.payload.get('to') for e in self.rig.events() if e.topic == 'run.state_changed'])

    def test_cancel_during_the_effect_cancels_the_task(self):
        # W-4 / TD-011 item 1 (R3): a stop intent committed while the provider runs sets the core's token; the
        # provider stops and the task goes IMPLEMENTING→CANCELLED, then the run stops
        self.rig.materialize()
        self.rig.step(); self.rig.step(); self.rig.step()                                  # IMPLEMENTING
        seen = {}

        def cancellable(**kw):
            send_intent(self.rig, 'run.cancel')
            deadline = time.monotonic() + 10
            while not kw['token'].cancelled and time.monotonic() < deadline:
                time.sleep(0.01)
            seen['token'] = kw['token'].cancelled
            return ImplementResult(reason='provider.cancelled', provider_ref='session-c')
        self.rig.fx.implement = cancellable
        r = self.rig.step()
        self.assertTrue(seen['token'])                                                     # the core's watcher
        self.assertEqual(r.detail.split('/')[0], 'CANCELLED')
        t = self.rig.tasks()['t-model']
        self.assertEqual((t.state, t.attempts_used), (T.CANCELLED, 1))
        last = [c for c in self.rig.rt.checkpoints('demo', self.rig.run_id) if c.task_id == 't-model'][-1]
        self.assertEqual((last.from_state, last.to_state), (T.IMPLEMENTING, T.CANCELLED))
        self.assertTrue(self.rig.rt.lease('demo', self.rig.run_id, 't-model').released)
        self.assertEqual(self.rig.step().kind, 'stopped')
        self.assertEqual(self.rig.run().state.value, 'STOPPED')

    def test_no_effect_under_an_expired_lease(self):
        self.rig.materialize()
        self.rig.step(); self.rig.step(); self.rig.step()                                  # IMPLEMENTING
        self.rig.clock.now += timedelta(minutes=121)
        self.rig.fx.calls.clear()
        r = self.rig.step()
        self.assertEqual(r.detail.split('/')[0], 'LEASE_EXPIRED')
        self.assertEqual(self.rig.fx.calls, [])                                            # the provider never ran

    def test_invalid_non_integrity_verdict_is_unclassified(self):
        self.rig.materialize()
        self.rig.fx.verdict[('t-model', 1)] = ('INVALID', 'candidate.base_mismatch')
        res = self.rig.drive()
        self.assertEqual((res[-1].kind, res[-1].detail), ('stopped', 'unclassified'))

    def test_classification_table(self):
        self.assertIs(classify('tests.failed'), F.TEST_FAILURE)
        self.assertIs(classify('suite.tampered'), F.INTEGRITY)
        self.assertIs(classify('candidate.symlink'), F.SECURITY)
        self.assertIs(classify('candidate.empty'), F.EMPTY_CANDIDATE)
        self.assertIs(classify('candidate_exists'), F.UNCLASSIFIED)
        self.assertIs(classify('anything.else'), F.UNCLASSIFIED)


class Workers(unittest.TestCase):
    """W-2 / TD-010: fencing between scheduler workers sharing one store (each with its own worker id)."""

    def setUp(self):
        self.rig = Rig(self)
        self.rig.materialize()
        self.a = self.rig.sched                                                            # worker 'core.scheduler'
        self.b = Scheduler(self.rig.core, self.rig.store, self.rig.rt, self.rig.gov, self.rig.fx, self.rig.clock,
                           self.rig.ids, 'core.scheduler/w2', jitter=lambda: 0.5, poll_s=0.05, security=SECURITY)
        for _ in range(3):
            self.a.step('demo', self.rig.run_id)                                           # running, promoted, started
        self.assertIs(self.rig.tasks()['t-model'].state, T.IMPLEMENTING)

    def snapshot(self):
        return (len(self.rig.events()), self.rig.rt.checkpoints('demo', self.rig.run_id), self.rig.tasks(),
                self.rig.rt.lease('demo', self.rig.run_id, 't-model'))

    def test_a_live_foreign_lease_makes_the_other_worker_wait(self):
        before = self.snapshot()
        self.rig.fx.calls.clear()
        r = self.b.step('demo', self.rig.run_id)
        self.assertEqual((r.kind, r.detail), ('busy', 'lease_held'))
        self.assertEqual(self.rig.fx.calls, [])                                            # no second effect
        self.assertEqual(self.snapshot(), before)                                          # nothing written
        self.assertEqual(self.b.drive('demo', self.rig.run_id)[-1].kind, 'busy')           # drive stops on busy

    def test_a_superseded_worker_commit_is_refused_by_the_fence_and_discarded(self):
        impl = self.rig.fx.implement
        seen = {}

        def slow_implement(**kw):
            out = impl(**kw)
            if kw['attempt'].ordinal == 1:                    # worker A's effect outlives its lease ...
                self.rig.fx.implement = impl
                self.rig.clock.now += timedelta(minutes=121)
                r1 = self.b.step('demo', self.rig.run_id)     # ... B takes the abandoned attempt over
                r2 = self.b.step('demo', self.rig.run_id)     # BLOCKED→READY (retry)
                r3 = self.b.step('demo', self.rig.run_id)     # B starts attempt 2 under fence 2
                seen['b'] = (r1.detail.split('/')[0], r2.kind, r3.kind)
                seen['after_b'] = self.snapshot()
            return out
        self.rig.fx.implement = slow_implement
        r = self.a.step('demo', self.rig.run_id)                                           # A's late commit
        self.assertEqual(seen['b'], ('LEASE_EXPIRED', 'promoted', 'started'))
        self.assertEqual((r.kind, r.detail), ('superseded', 'stale_fence'))
        self.assertEqual(self.snapshot(), seen['after_b'])                                 # A wrote nothing
        lease = self.rig.rt.lease('demo', self.rig.run_id, 't-model')
        self.assertEqual((lease.holder, lease.fence), ('core.scheduler/w2', 2))
        task = self.rig.tasks()['t-model']
        self.assertEqual((task.state, task.attempts_used), (T.IMPLEMENTING, 2))
        self.assertEqual(self.a.step('demo', self.rig.run_id).kind, 'busy')                # A now waits for B
        self.assertEqual(self.b.step('demo', self.rig.run_id).kind, 'captured')            # B's attempt goes on

    def test_an_operator_stop_during_the_effect_discards_the_outcome(self):
        impl = self.rig.fx.implement

        def stopped_meanwhile(**kw):
            out = impl(**kw)
            send_intent(self.rig, 'run.cancel')
            self.assertEqual(self.b.step('demo', self.rig.run_id).kind, 'stopped')         # cancels and releases
            return out
        self.rig.fx.implement = stopped_meanwhile
        r = self.a.step('demo', self.rig.run_id)
        self.assertEqual((r.kind, r.detail), ('superseded', 'stale_fence'))
        self.assertIs(self.rig.tasks()['t-model'].state, T.CANCELLED)
        self.assertNotIn(T.TESTING, [c.to_state for c in self.rig.rt.checkpoints('demo', self.rig.run_id)])

    def test_a_stop_by_another_worker_during_verification_discards_the_outcome(self):
        # TD-010 A1 (m1): a TESTING task keeps its lease when the run stops (TD-003 R1); its late commit must not
        # change the task of an ended run
        self.assertEqual(self.a.step('demo', self.rig.run_id).kind, 'captured')            # TESTING
        verify = self.rig.fx.verify

        def stopped_meanwhile(**kw):
            out = verify(**kw)
            send_intent(self.rig, 'run.cancel')
            self.assertEqual(self.b.step('demo', self.rig.run_id).kind, 'stopped')
            return out
        self.rig.fx.verify = stopped_meanwhile
        r = self.a.step('demo', self.rig.run_id)
        self.assertEqual((r.kind, r.detail), ('superseded', 'run_ended'))
        self.assertIs(self.rig.tasks()['t-model'].state, T.TESTING)                        # R1: keeps its state
        topics = [e.topic for e in self.rig.events()]
        self.assertEqual(topics[-1], 'run.stopped')                                        # nothing after the stop
        self.assertNotIn('approval.required', topics)

    def test_the_same_worker_resumes_its_own_attempt_after_a_restart(self):
        self.rig.reopen()                                                                  # same worker id
        self.assertEqual(self.rig.step().kind, 'captured')
        self.assertEqual(self.rig.tasks()['t-model'].attempts_used, 1)


class Rec01(unittest.TestCase):
    """REC-01: every committed transition is durable with its event and checkpoint; after every step the journal
    alone replays to the stored run state and to each task's state, revision, attempts and candidate. Randomized
    interleavings of outcomes, operator intents, approvals, clock advances (lease expiry, approval expiry), crashes
    inside a commit (rolled back) and real restarts (database closed and reopened). Two oracles: the durable store
    read back independently of the scheduler (state, revision, attempts, candidate, hold, chain head), and an
    independent expected-state model of the journal built from the spec's task edges (TD-011)."""

    def check(self, rig):
        events = rig.events()
        stored = {t: s.state.value for t, s in rig.tasks().items() if s.state is not T.BACKLOG}
        self.assertEqual(projection(events, rig.run_id), stored)
        cps = rig.rt.checkpoints('demo', rig.run_id)
        run_state, replayed = replay(events, rig.run_id)
        self.assertEqual(run_state, rig.run().state.value)
        for tid, s in rig.tasks().items():
            r = replayed.get(tid)
            if r is None:
                self.assertEqual((s.state, s.revision, s.attempts_used), (T.BACKLOG, 1, 0))
                continue
            last_cand = [c.candidate_sha for c in cps if c.task_id == tid and c.candidate_sha]
            self.assertEqual((r['state'], r['revision'], r['attempts'], r['candidate']),
                             (s.state.value, s.revision, s.attempts_used, last_cand[-1] if last_cand else None))
        task_events = [e for e in events if e.run_id == rig.run_id and e.topic in TASK_TOPICS]
        self.assertEqual(len(cps), len(task_events))                                     # one per transition
        by_seq = {e.sequence: e for e in events}
        for c in cps:
            e = by_seq[c.journal_seq]
            self.assertEqual((e.task_id, e.topic in TASK_TOPICS), (c.task_id, True))
            if c.to_state in (T.TESTING, T.VERIFYING, T.REVIEWING, T.ACCEPTED, T.QUARANTINED):
                self.assertIsNotNone(c.candidate_sha)
        self.assertEqual([c.seq for c in cps], list(range(1, len(cps) + 1)))
        ts = rig.tasks().values()
        self.assertLessEqual(sum(t.state in PIPELINE for t in ts), 1)
        self.assertTrue(all(t.attempts_used <= 3 for t in ts))
        control = rig.rt.control('demo', rig.run_id)                                     # TD-011 item 2
        hold, head = replay_extra(events, rig.run_id, control.base_commit)
        self.assertEqual(head, control.chain_head)
        for tid, s in rig.tasks().items():
            self.assertEqual(hold.get(tid, False), s.hold, tid)
        deps = {tid: s.depends_on for tid, s in rig.tasks().items()}                     # TD-011 item 3
        self.assertEqual(model_violations(events, rig.run_id, deps), [])

    def test_randomized_interleavings(self):
        for seed in range(12):
            with self.subTest(seed=seed):
                rng = random.Random(seed)
                rig = Rig(self)
                rig.materialize()
                for t in TASKS:
                    for n in (1, 2, 3):
                        roll = rng.random()
                        if roll < 0.15:
                            rig.fx.impl[(t, n)] = rng.choice(['provider.failed', 'candidate.empty',
                                                              'provider.timed_out'])
                        elif roll < 0.3:
                            rig.fx.verdict[(t, n)] = ('FAILED', rng.choice(['tests.failed', 'tests.skipped']))
                for _ in range(120):
                    if not rig.run().active:
                        break
                    roll = rng.random()
                    if roll < 0.05:
                        send_intent(rig, 'run.pause')
                    elif roll < 0.1:
                        send_intent(rig, 'run.resume')
                    elif roll < 0.12:
                        send_intent(rig, 'run.cancel')
                    elif roll < 0.17:
                        intents = rig.rt.control('demo', rig.run_id)
                        rig.reopen()                                                      # real restart
                        after = rig.rt.control('demo', rig.run_id)                        # TD-011 item 4
                        self.assertEqual((after.stop_intent, after.pause_intent),
                                         (intents.stop_intent, intents.pause_intent))
                    elif roll < 0.22:
                        rig.clock.now += timedelta(minutes=rng.choice((5, 61, 125)))     # leases, approvals
                    crash = rng.random() < 0.1
                    if crash:
                        def power_loss(*a, **kw):
                            raise OSError('power loss')
                        rig.rt.add_checkpoint = power_loss
                    try:
                        r = rig.step()
                    except OSError:
                        r = None                                                         # rolled back
                    finally:
                        if crash:
                            del rig.rt.add_checkpoint
                    if r is not None and r.kind == 'awaiting_approval' and rng.random() < 0.8:
                        rig.approve(r.detail)
                    self.check(rig)
                self.check(rig)

    def test_the_model_detects_violations(self):
        # TD-011 item 3: the model is not vacuous - tampered journals are caught
        rig = Rig(self)
        rig.materialize()
        rig.drive_to_end()
        events = rig.events()
        deps = {tid: s.depends_on for tid, s in rig.tasks().items()}
        self.assertEqual(model_violations(events, rig.run_id, deps), [])
        no_approval = [e for e in events if e.topic != 'approval.granted']
        self.assertIn('accepted_without_approval_and_gate',
                      {v[0] for v in model_violations(no_approval, rig.run_id, deps)})
        acc = [e for e in events if e.topic == 'task.accepted' and e.task_id == 't-model'][0]
        no_dep = [e for e in events if e is not acc]
        self.assertIn('dependency', {v[0] for v in model_violations(no_dep, rig.run_id, deps)})
        started = [e for e in events if e.topic == 'task.started'][0]
        self.assertIn('edge', {v[0] for v in model_violations(list(events) + [started], rig.run_id, deps)})
        no_gate = [e for e in events if e.topic != 'gate.passed']
        self.assertIn('accepted_without_approval_and_gate',
                      {v[0] for v in model_violations(no_gate, rig.run_id, deps)})

    def test_every_model_rule_fires(self):
        # TD-010 A1 (m7): each rule on a small hand-made journal
        R, n = 'run-x', iter(range(1, 1000))

        def ev(topic, task=None, **payload):
            return SimpleNamespace(run_id=R, topic=topic, task_id=task, payload=payload, sequence=next(n))

        def mv(task, a, b, action=None, sha=None):
            topic = 'task.blocked' if b == 'BLOCKED' else 'task.accepted' if b == 'ACCEPTED' else 'task.state_changed'
            return ev(topic, task, **{'from': a, 'to': b, 'action': action, 'candidate_sha': sha})

        def start(task):
            return ev('task.started', task, revision=1, status='IMPLEMENTING')

        def fires(journal, deps):
            return {v[0] for v in model_violations(journal, R, deps)}
        one = {'a': ()}
        def attempt():
            return [start('a'), mv('a', 'IMPLEMENTING', 'BLOCKED', 'RETRY'), mv('a', 'BLOCKED', 'READY')]
        base = [mv('a', 'BACKLOG', 'READY')]
        self.assertEqual(fires(base + attempt(), one), set())
        self.assertIn('retry', fires(base + [start('a'), mv('a', 'IMPLEMENTING', 'BLOCKED', 'BLOCK_TASK'),
                                             mv('a', 'BLOCKED', 'READY')], one))
        self.assertIn('attempts', fires(base + attempt() + attempt() + attempt() + [start('a')], one))
        two = {'a': (), 'b': ()}
        self.assertIn('pipeline', fires([mv('a', 'BACKLOG', 'READY'), mv('b', 'BACKLOG', 'READY'), start('a'),
                                         start('b')], two))
        self.assertIn('completed_early', fires(base + [ev('run.completed')], one))
        self.assertIn('from_mismatch', fires(base + [mv('a', 'TESTING', 'VERIFYING')], one))
        self.assertIn('after_run_end', fires(base + [ev('run.stopped'), start('a')], one))

    def test_a_crash_in_the_gate_commit_leaves_no_gate_event(self):
        rig = Rig(self)
        rig.materialize()
        sha = rig.drive()[-1].detail
        rig.approve(sha)

        def crash(*a, **kw):
            raise OSError('power loss')
        rig.rt.add_checkpoint = crash
        with self.assertRaises(OSError):
            rig.step()                                                                     # gate + ACCEPTED fails
        del rig.rt.add_checkpoint
        topics = [e.topic for e in rig.events()]
        self.assertNotIn('gate.passed', topics)                                            # MT-CP §4: all or nothing
        self.assertIs(rig.tasks()['t-model'].state, T.REVIEWING)
        self.assertEqual(rig.step().kind, 'accepted')
        self.assertEqual([e.topic for e in rig.events()].count('gate.passed'), 1)
        self.check(rig)

    def test_a_failed_commit_leaves_nothing_behind(self):
        rig = Rig(self)
        rig.materialize()
        rig.step(); rig.step()                                                             # running, promoted
        before = (len(rig.events()), rig.rt.checkpoints('demo', rig.run_id), rig.tasks())
        original = rig.rt.add_checkpoint

        def crash(*a, **kw):
            raise OSError('power loss')
        rig.rt.add_checkpoint = crash
        with self.assertRaises(OSError):
            rig.step()                                                                     # READY→IMPLEMENTING fails
        rig.rt.add_checkpoint = original
        self.assertEqual((len(rig.events()), rig.rt.checkpoints('demo', rig.run_id), rig.tasks()), before)
        self.assertEqual(rig.rt.attempts('demo', rig.run_id, 't-model'), ())
        self.assertIsNone(rig.rt.lease('demo', rig.run_id, 't-model'))
        self.assertEqual(rig.step().kind, 'started')                                       # a fresh step proceeds


class SecretAndChain(unittest.TestCase):
    """WP-P07-03/05: TD-015 item 3 + R6 (secret refusals inside and outside an attempt) and R7 (broken chain)."""

    def test_a_secret_in_a_verification_result_is_a_security_failure_of_the_attempt(self):
        rig = Rig(self)
        rig.materialize()
        rig.fx.verdict[('t-model', 1)] = ('FAILED', 'token=' + 'Zx9' * 4)    # synthetic, credential-shaped
        res = rig.drive()
        self.assertEqual((res[-2].kind, res[-2].detail), ('blocked', 'SECURITY/payload.secret'))
        self.assertEqual(res[-1].kind, 'stopped')
        self.assertEqual((rig.tasks()['t-model'].state, rig.run().state.value), (T.BLOCKED, 'STOPPED'))
        ev = [e for e in rig.events() if e.topic == 'security.policy_violation']
        self.assertEqual([(e.schema_version, e.payload['kind'], e.payload['finding'], e.payload['task_id'])
                          for e in ev], [(3, 'SECRET', 'payload.secret', 't-model')])
        self.assertFalse(any('Zx9' in json.dumps(tc.thaw_json(e.payload)) for e in rig.events()))   # never stored
        self.assertEqual(len([c for c in rig.fx.calls if c[0] == 'verify']), 1)                     # not re-run

    def test_a_secret_outside_an_attempt_sets_the_stop_intent(self):
        rig = Rig(self)
        rig.materialize()
        real = rig.gov.decide_task_gate

        def leaking(*a, **k):
            raise ContractError('payload_secret', 'payload')
        rig.gov.decide_task_gate = leaking
        res = rig.drive()
        self.assertEqual(res[-1].kind, 'awaiting_approval')
        rig.approve(res[-1].detail)
        res = rig.drive()
        self.assertIn(('stopping', 'payload_secret'), [(r.kind, r.detail) for r in res])
        self.assertEqual((res[-1].kind, res[-1].detail), ('stopped', 'payload_secret'))
        self.assertEqual(rig.tasks()['t-model'].state, T.REVIEWING)          # the gate outcome was rolled back
        rig.gov.decide_task_gate = real

    def test_a_broken_chain_at_the_task_gate_stops_the_run(self):            # R7, TD-013 item 5
        rig = Rig(self)
        rig.materialize()
        res = rig.drive()
        self.assertEqual(res[-1].kind, 'awaiting_approval')
        rig.approve(res[-1].detail)
        c = sqlite3.connect(rig.db)
        try:
            c.execute('DROP TRIGGER IF EXISTS event_journal_append_only_u')
            c.execute("UPDATE event_journal SET payload_json='{}' WHERE topic='task.started'")
            c.commit()
        finally:
            c.close()
        res = rig.drive()
        self.assertEqual(res[0].detail, 'REVIEW_REJECTED/evidence.chain_broken')
        self.assertEqual((res[-1].kind, res[-1].detail), ('stopped', 'evidence_chain_broken'))
        self.assertEqual(rig.run().state.value, 'STOPPED')


if __name__ == '__main__':
    unittest.main()
