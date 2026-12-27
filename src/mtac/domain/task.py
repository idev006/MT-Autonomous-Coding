"""Runtime task lifecycle and DAG rules (WP-P06-01; blueprint §7; specs/v060/state-machines.json `task`; DAG-01).

A runtime task is the run-time image of one task of an APPROVED plan (domain/plan.py, PLAN-01). Only the trusted core
moves it; undeclared transitions are denied, and the edge set is identical to the spec (a test keeps them identical).

DAG-01: the dependency graph is validated before a run uses it: unknown, duplicate and self dependencies and cycles
are refused with every finding. A task whose dependency ended CANCELLED or QUARANTINED can never become ready
(`blocked_by_dependency`); the scheduler reports it rather than waiting forever (blueprint §7: no infinite loop).
Selection is deterministic: plan order, then task id.
"""
from dataclasses import dataclass, replace
from enum import Enum

from datetime import datetime

from mtac.domain.common import HEX64, DomainError, check_aware, check_id

MAX_ATTEMPTS = 3          # blueprint §7 "default max 3 total attempts per task"; persistence.sql attempt.ordinal 1..3


class TaskState(Enum):
    BACKLOG = 'BACKLOG'
    READY = 'READY'
    IMPLEMENTING = 'IMPLEMENTING'
    TESTING = 'TESTING'
    VERIFYING = 'VERIFYING'
    REVIEWING = 'REVIEWING'
    ACCEPTED = 'ACCEPTED'
    BLOCKED = 'BLOCKED'
    QUARANTINED = 'QUARANTINED'
    CANCELLED = 'CANCELLED'


T = TaskState
TASK_EDGES = frozenset({
    (T.BACKLOG, T.READY), (T.READY, T.IMPLEMENTING), (T.IMPLEMENTING, T.TESTING), (T.TESTING, T.VERIFYING),
    (T.VERIFYING, T.REVIEWING), (T.REVIEWING, T.ACCEPTED), (T.IMPLEMENTING, T.BLOCKED), (T.TESTING, T.BLOCKED),
    (T.VERIFYING, T.QUARANTINED), (T.REVIEWING, T.BLOCKED), (T.BLOCKED, T.READY), (T.READY, T.CANCELLED),
    (T.IMPLEMENTING, T.CANCELLED),
})
TASK_TERMINAL = frozenset({T.ACCEPTED, T.CANCELLED, T.QUARANTINED})
# A task in one of these states holds the run's single candidate pipeline (TD-007 rev 3, M2): no other task starts
# until it reaches BLOCKED or a terminal state. 'In flight' (an effect executing) is a step-local notion
# of the scheduler, never a stored state (TD-003 R1).
PIPELINE = frozenset({T.IMPLEMENTING, T.TESTING, T.VERIFYING, T.REVIEWING})
DEAD = frozenset({T.CANCELLED, T.QUARANTINED})


def _ids(values, subject):
    if not isinstance(values, tuple) or len(set(values)) != len(values):
        raise DomainError('invalid_ids', subject)
    for v in values:
        check_id(v, subject)
    return values


@dataclass(frozen=True)
class TaskRecord:
    project_id: str
    run_id: str
    task_id: str
    plan_order: int                 # position in the approved plan's topological order (deterministic selection)
    requirement_ids: tuple
    depends_on: tuple
    state: TaskState
    revision: int
    attempts_used: int = 0
    max_attempts: int = MAX_ATTEMPTS
    last_failure: str = None        # digest of the last failure (TD-003: identical failures stop), or None
    not_before: datetime = None     # earliest next start after a NETWORK_TRANSIENT backoff (TD-003 R6), or None
    hold: bool = False              # blocked for good until a recorded human action clears it (TD-003 T1)

    def __post_init__(self):
        check_id(self.project_id, 'project_id')
        check_id(self.run_id, 'run_id')
        check_id(self.task_id, 'task_id')
        if type(self.plan_order) is not int or self.plan_order < 0:
            raise DomainError('invalid_order', 'plan_order')
        if not _ids(self.requirement_ids, 'requirement_ids'):
            raise DomainError('invalid_ids', 'requirement_ids')
        _ids(self.depends_on, 'depends_on')
        if self.task_id in self.depends_on:
            raise DomainError('self_dependency', 'depends_on')
        if not isinstance(self.state, TaskState):
            raise DomainError('invalid_state', 'state')
        if type(self.revision) is not int or self.revision < 1:
            raise DomainError('invalid_revision', 'revision')
        if type(self.max_attempts) is not int or not 1 <= self.max_attempts <= MAX_ATTEMPTS:
            raise DomainError('invalid_max_attempts', 'max_attempts')
        if type(self.attempts_used) is not int or not 0 <= self.attempts_used <= self.max_attempts:
            raise DomainError('invalid_attempts', 'attempts_used')
        if self.last_failure is not None and (not isinstance(self.last_failure, str)
                                              or not HEX64.match(self.last_failure)):
            raise DomainError('invalid_hash', 'last_failure')
        if self.not_before is not None:
            check_aware(self.not_before, 'not_before')
        if type(self.hold) is not bool:
            raise DomainError('invalid_flag', 'hold')
        if self.hold and self.state is not T.BLOCKED:
            raise DomainError('hold_needs_blocked', 'hold')

    @property
    def terminal(self):
        return self.state in TASK_TERMINAL

    @property
    def attempts_left(self):
        return self.max_attempts - self.attempts_used


def transition_task(task, target, expected_revision, **changes):
    """The one way a runtime task changes state. Extra fields (attempts_used, last_failure) change only with it."""
    if task.revision != expected_revision:
        raise DomainError('stale_revision', 'task')
    if (task.state, target) not in TASK_EDGES:
        raise DomainError('illegal_transition', 'task')
    if target is T.READY and task.state is T.BLOCKED:
        if task.hold:
            raise DomainError('task_on_hold', 'task')
        if task.attempts_left < 1:
            raise DomainError('attempts_exhausted', 'task')       # spec: "attempts remaining"
    if set(changes) - {'attempts_used', 'last_failure', 'not_before', 'hold'}:
        raise DomainError('unexpected_field', 'task')
    if changes.get('hold') and target is not T.BLOCKED:
        raise DomainError('hold_needs_blocked', 'hold')
    return replace(task, state=target, revision=task.revision + 1, **changes)


def clear_hold(task, expected_revision):
    """The recorded human action that releases a held BLOCKED task (TD-003 T1). The caller records who and why."""
    if task.revision != expected_revision:
        raise DomainError('stale_revision', 'task')
    if task.state is not T.BLOCKED or not task.hold:
        raise DomainError('not_on_hold', 'task')
    return replace(task, hold=False, revision=task.revision + 1)


def dag_findings(tasks):
    """DAG-01: every finding as (task id, reason); empty when the graph is a valid DAG."""
    found, by_id = [], {}
    for t in tasks:
        if t.task_id in by_id:
            found.append((t.task_id, 'duplicate_task'))
        by_id[t.task_id] = t
    for t in tasks:
        for d in t.depends_on:
            if d not in by_id:
                found.append((t.task_id, 'unknown_dependency'))
    if found:
        return sorted(set(found))
    color = {}

    def visit(start):                                   # iterative DFS; a back edge marks every node on the cycle
        stack = [(start, iter(sorted(by_id[start].depends_on)))]
        color[start], path = 1, [start]
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                color[node] = 2
                stack.pop()
                path.pop()
            elif color.get(nxt) == 1:
                for n in path[path.index(nxt):]:
                    found.append((n, 'dependency_cycle'))
            elif nxt not in color:
                color[nxt] = 1
                path.append(nxt)
                stack.append((nxt, iter(sorted(by_id[nxt].depends_on))))

    for tid in sorted(by_id):
        if tid not in color:
            visit(tid)
    return sorted(set(found))


def validate_dag(tasks):
    findings = dag_findings(tasks)
    if findings:
        raise DomainError('invalid_dag', 'tasks', findings)
    return tuple(sorted(tasks, key=lambda t: (t.plan_order, t.task_id)))


def _states(tasks):
    return {t.task_id: t.state for t in tasks}


def blocked_by_dependency(tasks):
    """Non-terminal tasks that can never run: some dependency (transitively) ended CANCELLED or QUARANTINED."""
    states, by_id, dead = _states(tasks), {t.task_id: t for t in tasks}, set()
    changed = True
    while changed:
        changed = False
        for t in tasks:
            if t.task_id not in dead and not t.terminal and any(
                    states[d] in DEAD or d in dead for d in t.depends_on):
                dead.add(t.task_id)
                changed = True
    return tuple(sorted(dead, key=lambda i: (by_id[i].plan_order, i)))


def promotable(tasks):
    """BACKLOG tasks whose dependencies are all ACCEPTED (spec BACKLOG→READY: dependencies ready)."""
    states = _states(tasks)
    return tuple(t for t in validate_dag(tasks)
                 if t.state is T.BACKLOG and all(states[d] is T.ACCEPTED for d in t.depends_on))


def pipeline_busy(tasks):
    return any(t.state in PIPELINE for t in tasks)


def next_ready(tasks, now):
    """The one task the scheduler may lease next (one worker, blueprint §7; one candidate in the pipeline, TD-007),
    or None. Deterministic. A task waiting out a backoff (`not_before` > now) is skipped."""
    states = _states(tasks)
    if pipeline_busy(tasks):
        return None
    for t in validate_dag(tasks):
        if t.state is T.READY and all(states[d] is T.ACCEPTED for d in t.depends_on):
            if t.not_before is None or (now is not None and now >= t.not_before):
                return t
    return None


def run_progress(tasks):
    """'complete' when every task is ACCEPTED; 'active' while some unaccepted task can still progress; otherwise
    'stuck' (blueprint §7 "no eligible tasks": blocked without attempts, cancelled/quarantined, or behind one).
    A task can progress when it is not terminal, is not BLOCKED without attempts left, and every dependency is
    ACCEPTED or can itself progress."""
    by_id = {t.task_id: t for t in validate_dag(tasks)}
    memo = {}

    def viable(tid):
        if tid not in memo:
            t = by_id[tid]
            if t.state is T.ACCEPTED:
                memo[tid] = True
            elif t.terminal or (t.state is T.BLOCKED and (t.hold or t.attempts_left < 1)):
                memo[tid] = False
            else:
                memo[tid] = all(viable(d) for d in t.depends_on)
        return memo[tid]

    if all(t.state is T.ACCEPTED for t in tasks):
        return 'complete'
    return 'active' if any(t.state is not T.ACCEPTED and viable(t.task_id) for t in tasks) else 'stuck'
