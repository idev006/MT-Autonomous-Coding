"""Run-time records of a P06 run (WP-P06-03; blueprint §7 "attempts, leases, checkpoints"; TD-003, TD-006).

- `RunControl`: what `run.materialize` bound the run to (plan and acceptance design by id, version and hash,
  TD-003 R5), the operator intents (stop/pause, TD-003 item 3), the candidate chain head (TD-006 R13) and whether
  the final full-suite check passed (TD-006 item 4).
- `Attempt`: one READY→IMPLEMENTING start: ordinal 1..3, the fence it ran under, and the chain head it started
  from (the only base its candidate may have, TD-006 R13).
- `Checkpoint`: one write-once row per committed task transition (TD-003 item 8; REC-01).
"""
from dataclasses import dataclass, replace
from datetime import datetime

from mtac.domain.common import HEX64, DomainError, check_aware, check_id, check_ref
from mtac.domain.lease import Action, FailureClass
from mtac.domain.task import MAX_ATTEMPTS, TaskState

SHA1 = __import__('re').compile(r'^[0-9a-f]{40}$')


def _sha(value, subject, nullable=True):
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not (SHA1.match(value) or HEX64.match(value)):
        raise DomainError('invalid_commit', subject)
    return value


def _hash(value, subject):
    if not isinstance(value, str) or not HEX64.match(value):
        raise DomainError('invalid_hash', subject)
    return value


def _version(value, subject):
    if type(value) is not int or value < 1:
        raise DomainError('invalid_version', subject)
    return value


@dataclass(frozen=True)
class RunControl:
    project_id: str
    run_id: str
    plan_id: str
    plan_version: int
    plan_hash: str
    acceptance_id: str
    acceptance_version: int
    acceptance_hash: str
    base_commit: str                  # the contract's base commit (chain start)
    chain_head: str                   # latest ACCEPTED candidate of the run, or base_commit
    stop_intent: bool = False
    pause_intent: bool = False
    final_suite_passed: bool = False
    stop_reason: str = None

    def __post_init__(self):
        check_id(self.project_id, 'project_id')
        check_id(self.run_id, 'run_id')
        check_id(self.plan_id, 'plan_id')
        check_id(self.acceptance_id, 'acceptance_id')
        _version(self.plan_version, 'plan_version')
        _version(self.acceptance_version, 'acceptance_version')
        _hash(self.plan_hash, 'plan_hash')
        _hash(self.acceptance_hash, 'acceptance_hash')
        _sha(self.base_commit, 'base_commit', nullable=False)
        _sha(self.chain_head, 'chain_head', nullable=False)
        for name in ('stop_intent', 'pause_intent', 'final_suite_passed'):
            if type(getattr(self, name)) is not bool:
                raise DomainError('invalid_flag', name)
        if self.stop_reason is not None:
            check_id(self.stop_reason.replace('_', '-'), 'stop_reason')

    def with_(self, **changes):
        return replace(self, **changes)


@dataclass(frozen=True)
class Attempt:
    project_id: str
    run_id: str
    task_id: str
    attempt_id: str
    ordinal: int
    fence: int
    base_commit: str                  # chain head at attempt start (TD-006 R13)
    started_at: datetime

    def __post_init__(self):
        for name in ('project_id', 'run_id', 'task_id', 'attempt_id'):
            check_id(getattr(self, name), name)
        if type(self.ordinal) is not int or not 1 <= self.ordinal <= MAX_ATTEMPTS:
            raise DomainError('invalid_ordinal', 'ordinal')
        if type(self.fence) is not int or self.fence < 1:
            raise DomainError('invalid_fence', 'fence')
        _sha(self.base_commit, 'base_commit', nullable=False)
        check_aware(self.started_at, 'started_at')


@dataclass(frozen=True)
class Checkpoint:
    project_id: str
    run_id: str
    seq: int                          # 1, 2, ... per run, without gaps
    task_id: str
    from_state: TaskState
    to_state: TaskState
    task_revision: int
    attempt_id: str                   # or None (e.g. BACKLOG→READY)
    fence: int                        # or None
    candidate_sha: str                # or None
    provider_ref: str                 # or None
    journal_seq: int                  # sequence of the event committed with it
    action: Action                    # or None for a normal forward step
    failure_class: FailureClass       # or None
    at: datetime

    def __post_init__(self):
        check_id(self.project_id, 'project_id')
        check_id(self.run_id, 'run_id')
        check_id(self.task_id, 'task_id')
        for name in ('seq', 'task_revision', 'journal_seq'):
            if type(getattr(self, name)) is not int or getattr(self, name) < 1:
                raise DomainError('invalid_count', name)
        if not isinstance(self.from_state, TaskState) or not isinstance(self.to_state, TaskState):
            raise DomainError('invalid_state', 'state')
        if self.attempt_id is not None:
            check_id(self.attempt_id, 'attempt_id')
        if self.fence is not None and (type(self.fence) is not int or self.fence < 1):
            raise DomainError('invalid_fence', 'fence')
        _sha(self.candidate_sha, 'candidate_sha')
        if self.provider_ref is not None:
            check_ref(self.provider_ref, 'provider_ref')
        if self.action is not None and not isinstance(self.action, Action):
            raise DomainError('invalid_action', 'action')
        if self.failure_class is not None and not isinstance(self.failure_class, FailureClass):
            raise DomainError('invalid_failure', 'failure_class')
        if (self.failure_class is None) != (self.action is None):
            raise DomainError('action_needs_failure', 'action')
        check_aware(self.at, 'at')
