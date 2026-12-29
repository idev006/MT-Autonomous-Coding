"""Run scheduler (WP-P06-07; blueprint §7 "Run Lifecycle and Scheduling"; TD-003 rev 2 + R1–R6, T1/T2; TD-006 rev 3 +
A2; TD-007 rev 3 + N1; TD-008 rev 3 + A1).

A core service, not a `dispatch` handler. Only a foreground caller drives it (tests, the offline proof harness): no
timer, no service, no auto-start, no auto-resume (ADR-007, `unattended_runs`). P10 moves the same loop into the worker.

Each `step()`:
1. reads its state in one short read transaction;
2. performs at most one effect outside any transaction (agent execution + capture, or one verification, or the
   gate decision through the governor);
3. commits the outcome in one short write transaction: task transitions (one durable event and one checkpoint each,
   MT-CP §4), lease, attempt and run-control rows, run revision. Never the project revision (TD-003 R4).
Commits after an effect check the lease fence and expiry first; a refused commit discards the outcome and blocks the
task with LEASE_EXPIRED (TD-003 item 6). The gate commit is guarded by task revision and exact candidate (R2).

Only legal spec edges are used (TD-003 item 5). The single candidate pipeline (TD-007 M2): no task starts while
another is IMPLEMENTING, TESTING, VERIFYING or REVIEWING. Accepted candidates form one chain; each attempt starts from
the chain head recorded in its attempt row (TD-006 R13), and its verification uses the cumulative oracle set (R14).
"""
import hashlib
import threading
from dataclasses import dataclass
from datetime import timedelta, timezone
from typing import Protocol

from mtac.core import design_workflow as dw
from mtac.core.errors import Rejected
from mtac.communication.codec import format_timestamp
from mtac.core.verifier import VerificationScope
from mtac.domain import acceptance as ac
from mtac.domain.common import DomainError
from mtac.domain.lease import Action, FailureClass as F, backoff, check_fence, decide, grant_lease, release
from mtac.domain.plan import PlanState
from mtac.domain.run import RunState, transition_run
from mtac.domain.runtime import Attempt, Checkpoint, RunControl
from mtac.domain.task import (MAX_ATTEMPTS, PIPELINE, TaskRecord, TaskState as T, next_ready, promotable,
                              run_progress, transition_task)
from mtac.domain.verification import refs_sha256
from mtac.ports.engine import CancellationToken
from mtac.ports.messages import ContractError

# --- failure classification: the one table (TD-003 item 7) -------------------------------------------------------
_EXACT = {
    'provider.failed': F.BUILD_FAILURE, 'provider.timed_out': F.TIMEOUT, 'provider.cancelled': F.CANCELLED,
    'provider.auth_failed': F.AUTH_INVALID, 'provider.quota_exhausted': F.QUOTA_EXHAUSTED,
    'candidate.empty': F.EMPTY_CANDIDATE, 'gateway.provider_unavailable': F.PROVIDER_UNAVAILABLE,
    'gateway.provider_not_registered': F.PROVIDER_UNAVAILABLE,
    'gateway.provider_version_changed': F.PROVIDER_UNAVAILABLE,
    'gateway.provider_capabilities_changed': F.PROVIDER_UNAVAILABLE, 'gateway.paid_spend_denied': F.SECURITY,
    'provider.network_transient': F.NETWORK_TRANSIENT, 'engine.schema_invalid': F.SCHEMA_INVALID,
    'store.locked': F.DB_LOCK, 'disk.full': F.DISK_FULL,
    'tests.failed': F.TEST_FAILURE, 'tests.skipped': F.TEST_FAILURE, 'tests.not_passed': F.TEST_FAILURE,
    'tests.fixture_error': F.TEST_FAILURE, 'tests.import_error': F.BUILD_FAILURE,
    'verification.timeout': F.TIMEOUT, 'verification.cancelled': F.CANCELLED,
}
INTEGRITY_REASONS = frozenset({'suite.tampered', 'suite.tampered_during_run', 'suite.copy_tampered_during_run',
                               'candidate.changed_during_run', 'candidate.unverified',
                               'runtime.modified_during_run'})                 # TD-017 R1/R10: after the collector
RUNTIME_SECURITY = frozenset({'runtime.unsealed', 'runtime.modified'})          # before staging / at run start


def classify(reason):
    """Failure class of an actual reason code; anything unknown is UNCLASSIFIED (fail closed)."""
    if reason in _EXACT:
        return _EXACT[reason]
    if reason in INTEGRITY_REASONS:
        return F.INTEGRITY
    if reason in RUNTIME_SECURITY:
        return F.SECURITY
    if reason.startswith('candidate.'):          # capture refused: git metadata, links, paths outside the workspace
        return F.SECURITY
    return F.UNCLASSIFIED


STOPPING = {Action.SAFE_STOP, Action.STOP_RUN, Action.BLOCK_AND_STOP, Action.QUARANTINE}


# --- effects seam (the core's own pipeline steps; WP-P06-09 wires the real ones) --------------------------------
def _violation_kind(source):
    """security.policy_violation v3 kind of a SECURITY finding (TD-009; TD-012..018 R2)."""
    if source.startswith('candidate.'):
        return 'CAPTURE'
    if source == 'payload.secret':
        return 'SECRET'
    if source.startswith('runtime.'):
        return 'RUNTIME'
    return 'LAUNCH'


@dataclass(frozen=True)
class ImplementResult:
    candidate_sha: str = None        # captured candidate on success
    reason: str = None               # failure reason code otherwise
    provider_ref: str = None         # provider session reference (evidence pointer only)


@dataclass(frozen=True)
class VerifyResult:
    status: str                      # VerificationStatus value
    reason: str
    verification_id: str
    digest: str = None               # failure digest: identical failures stop (blueprint §7)


class Effects(Protocol):
    def implement(self, *, project_id, run_id, task_id, attempt, brief, budget_minutes, token,
                  correlation_id) -> ImplementResult: ...

    def verify(self, *, project_id, run_id, candidate_sha, attempt_id, scope, token,
               correlation_id) -> VerifyResult: ...


@dataclass(frozen=True)
class StepResult:
    kind: str                        # what the step did or why it did nothing
    task_id: str = None
    detail: str = None


def _utc(dt):
    return format_timestamp(dt.astimezone(timezone.utc).replace(microsecond=0))


class Scheduler:
    def __init__(self, facade, store, runtime, governor, effects, clock, new_id, holder, jitter=None,
                 poll_s=0.5, notify=None, security=None, seal=None):
        """`holder` is the worker id (lease holder, TD-010: stable per worker, distinct between workers). `jitter()` returns u in [0.5, 1) for the
        NETWORK_TRANSIENT backoff (injected random source, TD-003 item 7). `notify()` wakes the relay after each
        step's commits (TD-004 R9); it never blocks or fails the writer."""
        self._notify = notify
        self._security = security                       # TD-009: publishes capture/launch security findings
        self._f, self._s, self._rt, self._gov, self._fx = facade, store, runtime, governor, effects
        self._clock, self._new_id, self._holder = clock, new_id, holder
        self._jitter = jitter or (lambda: 0.5)          # the composition root injects the random source
        self._poll = poll_s
        self._seal = seal                               # TD-017 item 3: runtime seal checker (product composition)

    # ------------------------------------------------------------------ materialize (TD-003 item 1, R5)
    def materialize(self, project_id, run_id, plan_id, acceptance_id):
        """Copy the approved plan's tasks into the run, bound to the plan and acceptance design by id, version and
        hash, with each task's oracle references, brief and budget as they are now. Write-once."""
        with self._s.transaction() as tx:
            run = tx.get_run(project_id, run_id)
            if run is None or run.state is not RunState.INITIALIZING:
                raise ContractError('run.not_initializing', 'run_id')
            contract = tx.contract(run.contract_hash)
            plan = dw.current(tx, 'plan', project_id, plan_id)
            acc = dw.current(tx, 'acceptance', project_id, acceptance_id)
            if plan is None or plan.state is not PlanState.APPROVED:
                raise ContractError('plan_not_approved', 'plan_id')
            a = acc.approval if acc is not None else None
            if acc is None or acc.state is not ac.AcceptanceState.APPROVED or a is None or \
                    (a.version, a.content_hash) != (acc.version, acc.content_hash):
                raise ContractError('acceptance_not_approved', 'acceptance_id')
            if (acc.plan.id, acc.plan.version, acc.plan.content_hash) != (plan.id, plan.version, plan.content_hash):
                raise ContractError('acceptance_plan_mismatch', 'acceptance_id')
            if acc.manifest_hash != contract.acceptance_manifest_hash:
                raise ContractError('acceptance_manifest_mismatch', 'acceptance_id')
            oracles = ac.task_oracles(acc)
            limit = min(MAX_ATTEMPTS, contract.max_attempts)
            tasks, refs, briefs = [], {}, {}
            for i, t in enumerate(plan.tasks):
                r = tuple((o.path, o.test_id) for o in oracles.get(t.id, ()))
                if not r:
                    raise ContractError('no_task_oracle', t.id)
                refs[t.id] = r
                briefs[t.id] = ('%s\n\nScope: %s\nTest strategy: %s\nExpected behaviour: %s' % (
                    t.title, t.ready.scope, t.ready.test_strategy, t.ready.expected_behavior),
                    t.ready.budget_minutes)
                tasks.append(TaskRecord(project_id, run_id, t.id, i, t.requirement_ids, t.depends_on, T.BACKLOG, 1,
                                        max_attempts=limit))
            control = RunControl(project_id, run_id, plan.id, plan.version, plan.content_hash, acc.id, acc.version,
                                 acc.content_hash, contract.base_commit, contract.base_commit)
            self._rt.bind_run(control, tasks, refs, briefs, tx=tx)
        return control

    # ------------------------------------------------------------------ the step
    def step(self, project_id, run_id):
        try:
            return self._step(project_id, run_id)
        except ContractError as exc:
            if exc.reason != 'payload_secret':
                raise
            return self._secret_refused(project_id, run_id)      # the step's own transaction was rolled back
        finally:
            try:
                self._f.flush_audit()                     # TD-014: denials queued inside this step's transactions
            except Exception:                             # noqa: BLE001 - the audit never fails the writer
                pass
            if self._notify is not None:
                try:
                    self._notify()
                except Exception:                         # noqa: BLE001 - a relay fault never fails the writer
                    pass

    def _step(self, project_id, run_id):
        now = self._clock()
        with self._s.read() as r:
            run = r.get_run(project_id, run_id)
            if run is None:
                raise ContractError('run.unknown', 'run_id')
            contract = r.contract(run.contract_hash)
            control = self._rt.control(project_id, run_id, tx=r)
            tasks = self._rt.tasks(project_id, run_id, tx=r)
        if not run.active:
            return StepResult('terminal', detail=run.state.value)
        if control is None:
            return StepResult('not_materialized')
        corr = self._new_id()
        if control.stop_intent:
            return self._stop(project_id, run_id, corr, control.stop_reason or 'stop_intent')
        if now >= contract.deadline:
            return self._stop(project_id, run_id, corr, 'run_deadline')
        if run.state is RunState.INITIALIZING:
            return self._open(project_id, run_id, corr, RunState.RUNNING)
        if run.state is RunState.RUNNING and control.pause_intent:
            return self._run_move(project_id, run_id, corr, RunState.PAUSED, None, 'paused')
        if run.state is RunState.PAUSED:
            if control.pause_intent:
                return StepResult('paused')
            return self._open(project_id, run_id, corr, RunState.RUNNING)
        moved = self._promote(project_id, run_id, tasks, corr)
        if moved:
            return moved
        busy = [t for t in tasks if t.state in PIPELINE]
        if busy:
            t = busy[0]
            if t.state is T.IMPLEMENTING:
                return self._implement(project_id, run_id, t, contract, corr)
            if t.state is T.TESTING:
                return self._test(project_id, run_id, t, control, contract, corr)
            if t.state is T.REVIEWING:
                return self._review(project_id, run_id, t, contract, corr)
            return self._stop_with(project_id, run_id, corr, 'verifying_at_boundary')   # never entered outside a commit
        t = next_ready(tasks, now)
        if t is not None:
            return self._start(project_id, run_id, t, contract, control, corr)
        progress = run_progress(tasks)
        if progress == 'complete':
            return self._finish(project_id, run_id, control, corr)
        if progress == 'stuck':
            return self._stop(project_id, run_id, corr, 'no_eligible_tasks')
        return StepResult('waiting')

    def drive(self, project_id, run_id, max_steps=200):
        """Foreground loop for tests and the offline proof: steps until the run ends, waits for an approval, or
        `max_steps` is reached. Returns the step results."""
        out = []
        for _ in range(max_steps):
            res = self.step(project_id, run_id)
            out.append(res)
            if res.kind in ('terminal', 'stopped', 'completed', 'awaiting_approval', 'paused', 'waiting',
                            'not_materialized', 'busy'):
                break
        return out

    # ------------------------------------------------------------------ run transitions
    def _run_event(self, tx, run, target, reason, corr):
        new = transition_run(run, target, run.revision)
        tx.put_run(new)
        if target is RunState.RUNNING:
            topic = 'run.resumed' if run.state is RunState.PAUSED else 'run.state_changed'
        else:
            topic = {RunState.PAUSED: 'run.paused', RunState.COMPLETED: 'run.completed',
                     RunState.STOPPED: 'run.stopped'}[target]
        self._f.append_state_event(tx, topic, run.project_id, run.run_id,
                                   {'revision': new.revision, 'from': run.state.value, 'to': target.value,
                                    'reason': reason}, corr)
        return new

    def _run_move(self, project_id, run_id, corr, target, reason, kind):
        with self._s.transaction() as tx:
            run = tx.get_run(project_id, run_id)
            self._run_event(tx, run, target, reason, corr)
        return StepResult(kind, detail=reason)

    def _open(self, project_id, run_id, corr, target):
        """INITIALIZING→RUNNING or PAUSED→RUNNING after a fresh preflight; a failed preflight stops the run. The
        runtime seal is part of the preflight (TD-017 item 3, R10): a finding publishes a run-level RUNTIME violation
        and stops the run in one commit."""
        sealed = None
        if self._seal is not None:                      # outside the transaction: the walk takes seconds
            res = self._seal.check()
            if not res.ok:
                sealed = res
        with self._s.transaction() as tx:
            run = tx.get_run(project_id, run_id)
            if sealed is not None:
                if self._security is None:
                    raise ContractError('security_identity_required', 'security')
                self._f.publish(self._security, 'security.policy_violation', project_id, None, {
                    'kind': 'RUNTIME', 'finding': sealed.reason, 'manifest_kind': None, 'manifest_hash': None,
                    'changed': sealed.changed, 'missing': sealed.missing, 'extra': sealed.extra, 'task_id': None,
                    'attempt_id': None}, corr, tx=tx)
                reason = sealed.reason.replace('.', '_')
                self._mark_stop(tx, project_id, run_id, reason)
                self._run_event(tx, run, RunState.STOPPED, reason, corr)
                return StepResult('stopped', detail=reason)
            try:
                self._f.preflight(tx, project_id, run.contract_hash)
            except Rejected as rej:
                reason = 'preflight_' + rej.error.code.replace('contract.', '').replace('.', '_')
                self._mark_stop(tx, project_id, run_id, reason)
                self._run_event(tx, run, RunState.STOPPED, reason[:128], corr)
                return StepResult('stopped', detail=reason)
            self._run_event(tx, run, target, None, corr)
        return StepResult('running')

    def _mark_stop(self, tx, project_id, run_id, reason):
        c = self._rt.control(project_id, run_id, tx=tx)
        if not c.stop_intent:
            self._rt.put_control(c.with_(stop_intent=True, stop_reason=reason), tx=tx)

    def _stop(self, project_id, run_id, corr, reason):
        """R1: READY and IMPLEMENTING tasks are cancelled, the others keep their state, the run stops. Nothing is in
        flight at a step boundary."""
        with self._s.transaction() as tx:
            self._mark_stop(tx, project_id, run_id, reason)
            for t in self._rt.tasks(project_id, run_id, tx=tx):
                if t.state in (T.READY, T.IMPLEMENTING):
                    self._task_move(tx, t, T.CANCELLED, corr, action=Action.CANCEL, failure=F.CANCELLED)
                    self._release(tx, t)
            run = tx.get_run(project_id, run_id)
            self._run_event(tx, run, RunState.STOPPED, reason[:128], corr)
        return StepResult('stopped', detail=reason)

    def _secret_refused(self, project_id, run_id):
        """TD-015 item 3 and R6: a credential-shaped value was refused before persistence. With an attempt active
        (IMPLEMENTING or TESTING) it is a SECURITY failure of that attempt (task BLOCKED with hold, a SECRET violation,
        the run stops, in one commit); otherwise (a run event, the gate step) the run's stop intent is set. The effect
        is not re-run."""
        corr = self._new_id()
        with self._s.transaction() as tx:
            for task in self._rt.tasks(project_id, run_id, tx=tx):
                if task.state in (T.IMPLEMENTING, T.TESTING):
                    attempts = self._rt.attempts(project_id, run_id, task.task_id, tx=tx)
                    if attempts:
                        self._fail(tx, task, attempts[-1], F.SECURITY, corr, source='payload.secret')
                        return StepResult('blocked', task.task_id, 'SECURITY/payload.secret')
            control = self._rt.control(project_id, run_id, tx=tx)
            self._rt.put_control(control.with_(stop_intent=True, stop_reason='payload_secret'), tx=tx)
        return StepResult('stopping', detail='payload_secret')

    def _stop_with(self, project_id, run_id, corr, reason):
        return self._stop(project_id, run_id, corr, reason)

    # ------------------------------------------------------------------ task transitions
    def _task_move(self, tx, task, target, corr, *, attempt=None, fence=None, action=None, failure=None,
                   candidate=None, provider_ref=None, **changes):
        new = transition_task(task, target, task.revision, **changes)
        self._rt.put_task(new, tx=tx)
        attempt_id = attempt.attempt_id if attempt is not None else None
        if target is T.IMPLEMENTING:
            topic, payload = 'task.started', {'revision': new.revision, 'status': 'IMPLEMENTING'}   # spec v1 (M3)
        else:
            topic = {T.BLOCKED: 'task.blocked', T.ACCEPTED: 'task.accepted'}.get(target, 'task.state_changed')
            payload = {'task_id': task.task_id, 'from': task.state.value, 'to': target.value,
                       'revision': new.revision, 'attempt': new.attempts_used, 'fence': fence,
                       'action': action.value if action else None, 'failure_class': failure.value if failure else None,
                       'candidate_sha': candidate}
        seq = self._f.append_state_event(tx, topic, task.project_id, task.run_id, payload, corr,
                                         task_id=task.task_id, attempt_id=attempt_id)
        n = len(self._rt.checkpoints(task.project_id, task.run_id, tx=tx)) + 1
        self._rt.add_checkpoint(Checkpoint(task.project_id, task.run_id, n, task.task_id, task.state, target,
                                           new.revision, attempt_id, fence, candidate, provider_ref, seq, action,
                                           failure, self._clock()), tx=tx)
        return new

    def _release(self, tx, task):
        lease = self._rt.lease(task.project_id, task.run_id, task.task_id, tx=tx)
        if lease is not None and not lease.released:
            self._rt.put_lease(release(lease), tx=tx)

    def _promote(self, project_id, run_id, tasks, corr):
        """BACKLOG→READY when every dependency is ACCEPTED (R6); BLOCKED→READY when the action was RETRY, attempts
        remain and no hold is set (T1). One commit for all of them; one event and checkpoint each."""
        ready = list(promotable(tasks))
        retry = [t for t in tasks if t.state is T.BLOCKED and not t.hold and t.attempts_left > 0]
        if not ready and not retry:
            return None
        with self._s.transaction() as tx:
            for t in ready + retry:
                self._task_move(tx, t, T.READY, corr)
        return StepResult('promoted', detail=','.join(t.task_id for t in ready + retry))

    def _start(self, project_id, run_id, task, contract, control, corr):
        """Lease granted, attempt starts: READY→IMPLEMENTING (one attempt used, TD-003 item 1)."""
        now = self._clock()
        _, budget = self._rt.brief(project_id, run_id, task.task_id)
        with self._s.transaction() as tx:
            current = self._rt.lease(project_id, run_id, task.task_id, tx=tx)
            lease = grant_lease(current, project_id=project_id, task_id=task.task_id, run_id=run_id,
                                holder=self._holder, now=now, budget_minutes=budget, run_deadline=contract.deadline)
            self._rt.put_lease(lease, tx=tx)
            head = self._rt.control(project_id, run_id, tx=tx).chain_head
            attempt = Attempt(project_id, run_id, task.task_id, 'att-' + self._new_id(), task.attempts_used + 1,
                              lease.fence, head, now)
            self._rt.add_attempt(attempt, tx=tx)
            self._task_move(tx, task, T.IMPLEMENTING, corr, attempt=attempt, fence=lease.fence,
                            attempts_used=task.attempts_used + 1, not_before=None)
        return StepResult('started', task.task_id, attempt.attempt_id)

    # ------------------------------------------------------------------ effects with fenced commits
    def _watch(self, project_id, run_id):
        """R3: a CancellationToken that a watcher sets when a stop intent is committed during the effect."""
        token, done = CancellationToken(), threading.Event()

        def poll():
            while not done.wait(self._poll):
                c = self._rt.control(project_id, run_id)
                if c is not None and c.stop_intent:
                    token.cancel('operator_cancel')
                    return
        thread = threading.Thread(target=poll, daemon=True)
        thread.start()
        return token, done

    def _attempt(self, project_id, run_id, task):
        attempts = self._rt.attempts(project_id, run_id, task.task_id)
        return attempts[-1]

    def _fenced(self, tx, task, attempt):
        """TD-010 item 2: (None, None) when this worker holds the live lease under the attempt's fence and the task
        revision is unchanged; otherwise (outcome, reason) with outcome 'busy' (another worker's live lease),
        'expired' (the attempt's lease ran out, own or foreign) or 'superseded' (new fence, released lease or a
        changed task: nothing may be written)."""
        current = self._rt.lease(task.project_id, task.run_id, task.task_id, tx=tx)
        now = self._clock()
        if current is None or current.released or current.fence != attempt.fence:
            return 'superseded', 'stale_fence'
        if not tx.get_run(task.project_id, task.run_id).active:     # TD-010 A1 (m1): stopped by another worker
            return 'superseded', 'run_ended'
        stored = [t for t in self._rt.tasks(task.project_id, task.run_id, tx=tx) if t.task_id == task.task_id][0]
        if stored.revision != task.revision:
            return 'superseded', 'stale_revision'
        if current.holder != self._holder:
            return ('busy', 'lease_held') if current.live(now) else ('expired', 'lease_expired')
        try:
            check_fence(current, attempt.fence, now)
        except DomainError as exc:
            return ('expired' if exc.reason == 'lease_expired' else 'superseded'), exc.reason
        return None, None

    def _refused(self, tx, task, attempt, outcome, reason, corr, *, pre, candidate=None):
        """Apply a TD-010 guard outcome: busy (pre-effect only) and superseded write nothing; expired fails the
        attempt with LEASE_EXPIRED."""
        if outcome == 'expired':
            return self._fail(tx, task, attempt, F.LEASE_EXPIRED, corr, source=reason, candidate=candidate)
        if outcome == 'busy' and not pre:                 # cannot happen: a foreign live lease means a new fence
            outcome, reason = 'superseded', 'stale_fence'
        return StepResult(outcome, task.task_id, reason)

    def _fail(self, tx, task, attempt, failure, corr, *, digest=None, source=None, candidate=None,
              provider_ref=None):
        """Block (or cancel / quarantine) a task for one failed attempt per the failure table."""
        last = failure_digest(failure.value, digest or source or '')      # TaskRecord.last_failure: a digest
        action = decide(failure, digest=last, previous_digest=task.last_failure, attempts_left=task.attempts_left)
        if action is Action.CANCEL and task.state is T.IMPLEMENTING:
            self._task_move(tx, task, T.CANCELLED, corr, attempt=attempt, fence=attempt.fence, action=action,
                            failure=failure, provider_ref=provider_ref)
        elif action is Action.QUARANTINE:
            mid = self._task_move(tx, task, T.VERIFYING, corr, attempt=attempt, fence=attempt.fence,
                                  candidate=candidate)
            self._task_move(tx, mid, T.QUARANTINED, corr, attempt=attempt, fence=attempt.fence, action=action,
                            failure=failure, candidate=candidate)
        else:
            hold = action in (Action.BLOCK_TASK, Action.BLOCK_AND_STOP)
            not_before = None
            if action is Action.RETRY and failure is F.NETWORK_TRANSIENT:
                not_before = self._clock() + backoff(task.attempts_used, self._jitter())
            self._task_move(tx, task, T.BLOCKED, corr, attempt=attempt, fence=attempt.fence, action=action,
                            failure=failure, candidate=candidate, provider_ref=provider_ref, last_failure=last,
                            hold=hold, not_before=not_before)
        if failure is F.SECURITY:                        # TD-003 item 5 row, TD-009: in the same commit
            if self._security is None:
                raise ContractError('security_identity_required', 'security')
            self._f.publish(self._security, 'security.policy_violation', task.project_id, task.run_id, {
                'kind': _violation_kind(source or ''),
                'finding': source or 'unknown', 'manifest_kind': None, 'manifest_hash': None, 'changed': None,
                'missing': None, 'extra': None, 'task_id': task.task_id,
                'attempt_id': attempt.attempt_id if attempt is not None else None}, corr, tx=tx)
        self._release(tx, task)
        if action in STOPPING:
            self._mark_stop(tx, task.project_id, task.run_id, failure.value.lower())
        return StepResult('blocked' if action is not Action.QUARANTINE else 'quarantined', task.task_id,
                          '%s/%s' % (failure.value, action.value) + ('' if source is None else ' ' + source))

    def _implement(self, project_id, run_id, task, contract, corr):
        """Agent execution and capture (one effect) for the IMPLEMENTING attempt, then a fenced commit:
        IMPLEMENTING→TESTING with the candidate, or a failure per the table."""
        attempt = self._attempt(project_id, run_id, task)
        brief, budget = self._rt.brief(project_id, run_id, task.task_id)
        with self._s.transaction() as tx:                # TD-003 item 6, TD-010: no effect under a lost lease
            outcome, reason = self._fenced(tx, task, attempt)
            if outcome is not None:
                return self._refused(tx, task, attempt, outcome, reason, corr, pre=True)
        token, done = self._watch(project_id, run_id)
        try:
            out = self._fx.implement(project_id=project_id, run_id=run_id, task_id=task.task_id, attempt=attempt,
                                     brief=brief, budget_minutes=budget, token=token, correlation_id=corr)
            if out.reason == 'provider.cancelled' and not token.cancelled:
                out = ImplementResult(reason='engine.cancel_claim_unconfirmed', provider_ref=out.provider_ref)
        except ContractError as exc:
            if exc.reason == 'payload_secret':           # TD-015 item 3 / R6: classified by step()
                raise
            out = ImplementResult(reason='effect.error_' + type(exc).__name__)
        except Exception as exc:                          # noqa: BLE001 - an effect bug fails closed, never retried
            out = ImplementResult(reason='effect.error_' + type(exc).__name__)
        finally:
            done.set()
        with self._s.transaction() as tx:
            outcome, reason = self._fenced(tx, task, attempt)
            if outcome is not None:
                return self._refused(tx, task, attempt, outcome, reason, corr, pre=False)
            if out.candidate_sha is None:
                return self._fail(tx, task, attempt, classify(out.reason or 'unknown'), corr,
                                  digest=out.reason, source=out.reason, provider_ref=out.provider_ref)
            self._task_move(tx, task, T.TESTING, corr, attempt=attempt, fence=attempt.fence,
                            candidate=out.candidate_sha, provider_ref=out.provider_ref)
        return StepResult('captured', task.task_id, out.candidate_sha)

    def _candidate(self, project_id, run_id, task_id):
        cps = [c for c in self._rt.checkpoints(project_id, run_id) if c.task_id == task_id and c.candidate_sha]
        return cps[-1].candidate_sha if cps else None

    def _cumulative(self, project_id, run_id, task):
        """R14: this task's references plus those of every task already ACCEPTED in the chain."""
        refs = self._rt.oracle_refs(project_id, run_id)
        accepted = [t.task_id for t in self._rt.tasks(project_id, run_id) if t.state is T.ACCEPTED]
        out = set(refs[task.task_id])
        for tid in accepted:
            out |= set(refs[tid])
        return tuple(sorted(out))

    def _test(self, project_id, run_id, task, control, contract, corr):
        """One TASK-scope verification of the captured candidate, then a fenced commit (TD-003 item 5 table)."""
        attempt = self._attempt(project_id, run_id, task)
        sha = self._candidate(project_id, run_id, task.task_id)
        refs = self._cumulative(project_id, run_id, task)
        scope = VerificationScope('TASK', attempt.base_commit, task.task_id, refs)
        with self._s.transaction() as tx:                # TD-003 item 6, TD-010: no effect under a lost lease
            outcome, reason = self._fenced(tx, task, attempt)
            if outcome is not None:
                return self._refused(tx, task, attempt, outcome, reason, corr, pre=True, candidate=sha)
        token, done = self._watch(project_id, run_id)
        try:
            v = self._fx.verify(project_id=project_id, run_id=run_id, candidate_sha=sha,
                                attempt_id=attempt.attempt_id, scope=scope, token=token, correlation_id=corr)
        except ContractError as exc:
            if exc.reason == 'payload_secret':           # TD-015 item 3 / R6: classified by step()
                raise
            v = VerifyResult('INVALID', 'effect.error_' + type(exc).__name__, 'none')
        except Exception as exc:                          # noqa: BLE001
            v = VerifyResult('INVALID', 'effect.error_' + type(exc).__name__, 'none')
        finally:
            done.set()
        with self._s.transaction() as tx:
            outcome, reason = self._fenced(tx, task, attempt)
            if outcome is not None:
                return self._refused(tx, task, attempt, outcome, reason, corr, pre=False, candidate=sha)
            if v.status != 'PASSED':
                failure = classify(v.reason)
                if v.status == 'INVALID' and failure is not F.INTEGRITY and v.reason not in RUNTIME_SECURITY:
                    failure = F.UNCLASSIFIED                 # stale suite, staging error, unknown oracle: stop run
                return self._fail(tx, task, attempt, failure, corr, digest=v.digest or v.reason, source=v.reason,
                                  candidate=sha)
            mid = self._task_move(tx, task, T.VERIFYING, corr, attempt=attempt, fence=attempt.fence, candidate=sha)
            self._task_move(tx, mid, T.REVIEWING, corr, attempt=attempt, fence=attempt.fence, candidate=sha)
            self._release(tx, task)                          # R2: no lease while waiting for an approval
            self._f.append_state_event(tx, 'approval.required', project_id, run_id, {
                'task_id': task.task_id, 'candidate_sha': sha, 'verification_id': v.verification_id,
                'scope': 'TASK', 'expected_set_sha256': refs_sha256(refs), 'expires_at': _utc(contract.deadline)},
                corr, task_id=task.task_id, attempt_id=attempt.attempt_id)
        return StepResult('reviewing', task.task_id, sha)

    def _review(self, project_id, run_id, task, contract, corr):
        """TD-007: wait for an APPROVER's approval of the exact candidate; then the governor decides the task gate
        (its own durable event) and the outcome commits, guarded by task revision and candidate (R2)."""
        sha = self._candidate(project_id, run_id, task.task_id)
        with self._s.read() as r:
            approvals = [a for a in r.approvals(project_id, run_id) if a.candidate_sha == sha]
        if not approvals:
            return StepResult('awaiting_approval', task.task_id, sha)
        refs = self._cumulative(project_id, run_id, task)
        attempt = self._attempt(project_id, run_id, task)
        with self._s.transaction() as tx:                # MT-CP §4: gate decision, task outcome and checkpoint commit
            stored = [t for t in self._rt.tasks(project_id, run_id, tx=tx) if t.task_id == task.task_id][0]
            if stored.revision != task.revision or self._candidate_tx(tx, task) != sha:
                return StepResult('stale', task.task_id)
            control = self._rt.control(project_id, run_id, tx=tx)
            if control.stop_intent:
                return StepResult('stopping', task.task_id)
            passed, reason, _ = self._gov.decide_task_gate(project_id, run_id, task.task_id, sha, refs_sha256(refs),
                                                           contract.policy_manifest_hash, corr, tx=tx)
            if passed:
                self._task_move(tx, task, T.ACCEPTED, corr, attempt=attempt, candidate=sha)
                self._rt.put_control(control.with_(chain_head=sha), tx=tx)
                return StepResult('accepted', task.task_id, sha)
            self._task_move(tx, task, T.BLOCKED, corr, attempt=attempt, action=Action.BLOCK_TASK,
                            failure=F.REVIEW_REJECTED, candidate=sha,
                            last_failure=failure_digest(F.REVIEW_REJECTED.value, reason or ''),
                            hold=True)
            if reason == 'evidence.chain_broken':          # TD-013 item 5 / R7: the whole run stops
                self._rt.put_control(control.with_(stop_intent=True, stop_reason='evidence_chain_broken'), tx=tx)
        return StepResult('blocked', task.task_id, 'REVIEW_REJECTED/' + (reason or ''))

    def _candidate_tx(self, tx, task):
        cps = [c for c in self._rt.checkpoints(task.project_id, task.run_id, tx=tx)
               if c.task_id == task.task_id and c.candidate_sha]
        return cps[-1].candidate_sha if cps else None

    def _finish(self, project_id, run_id, control, corr):
        """TD-006 item 4: RUNNING→COMPLETED needs a FULL-scope PASS on the chain head; a failure stops the run with
        `final_suite_failed`."""
        head = control.chain_head
        last = [c for c in self._rt.checkpoints(project_id, run_id)
                if c.to_state is T.ACCEPTED and c.candidate_sha == head]
        attempt_id = last[-1].attempt_id if last else None
        base = None
        for t in self._rt.tasks(project_id, run_id):
            for a in self._rt.attempts(project_id, run_id, t.task_id):
                if a.attempt_id == attempt_id:
                    base = a.base_commit
        if attempt_id is None or base is None:
            return self._stop(project_id, run_id, corr, 'final_suite_failed')
        token, done = self._watch(project_id, run_id)
        try:
            v = self._fx.verify(project_id=project_id, run_id=run_id, candidate_sha=head, attempt_id=attempt_id,
                                scope=VerificationScope('FULL', base), token=token, correlation_id=corr)
        except ContractError as exc:
            if exc.reason == 'payload_secret':           # TD-015 item 3 / R6: classified by step()
                raise
            v = VerifyResult('INVALID', 'effect.error_' + type(exc).__name__, 'none')
        except Exception as exc:                          # noqa: BLE001
            v = VerifyResult('INVALID', 'effect.error_' + type(exc).__name__, 'none')
        finally:
            done.set()
        if v.status != 'PASSED':
            return self._stop(project_id, run_id, corr, 'final_suite_failed')
        with self._s.transaction() as tx:
            c = self._rt.control(project_id, run_id, tx=tx)
            if c.stop_intent or c.chain_head != head:
                return StepResult('stale')
            self._rt.put_control(c.with_(final_suite_passed=True), tx=tx)
            run = tx.get_run(project_id, run_id)
            self._run_event(tx, run, RunState.COMPLETED, None, corr)
        return StepResult('completed', detail=head)


def failure_digest(*parts):
    """A stable digest of a failure (for "identical failures stop")."""
    return hashlib.sha256('\x1f'.join(str(p) for p in parts).encode('utf-8')).hexdigest()
