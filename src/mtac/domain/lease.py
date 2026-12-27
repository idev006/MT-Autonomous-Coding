"""Task leases with fencing, and the failure taxonomy (WP-P06-02; blueprint §7; MT-CP §4; TD-003).

Lease (blueprint §7 "task lease with fencing token and expiry"): one active lease per task. The fence is a per-task
integer that grows strictly (first lease 1). Every effect of an attempt — state transition, candidate capture,
checkpoint — names its fence; the core refuses it when the fence is not the task's current one or the lease expired
(`stale_fence`, `lease_expired`). A superseded holder therefore can never commit (MT-CP §4 "validate fenced lease").

Failure taxonomy (blueprint §7): each failure class maps to exactly one action. The scheduler never retries a quota,
authentication or storage failure, and never falls back to another provider (ADR-017, ADR-028).
"""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import Enum
from types import MappingProxyType

from mtac.domain.common import DomainError, check_aware, check_id, check_ref


LEASE_FLOOR = timedelta(minutes=20)    # TD-003 item 6: attempt timeout 900 s + verification 300 s


@dataclass(frozen=True)
class Lease:
    project_id: str
    task_id: str
    run_id: str
    holder: str                 # the scheduler's Caller principal id (TD-003)
    fence: int
    expires_at: datetime
    released: bool = False

    def __post_init__(self):
        check_id(self.project_id, 'project_id')
        check_id(self.task_id, 'task_id')
        check_id(self.run_id, 'run_id')
        check_ref(self.holder, 'holder')
        if type(self.fence) is not int or self.fence < 1:
            raise DomainError('invalid_fence', 'fence')
        check_aware(self.expires_at, 'expires_at')
        if type(self.released) is not bool:
            raise DomainError('invalid_flag', 'released')

    def live(self, now):
        return not self.released and now < self.expires_at


def grant_lease(current, *, project_id, task_id, run_id, holder, now, budget_minutes, run_deadline):
    """A new lease for a task. `current` is the task's latest lease or None; a live one is never stolen."""
    check_aware(now, 'now')
    check_aware(run_deadline, 'run_deadline')
    if type(budget_minutes) is not int or budget_minutes < 1:
        raise DomainError('invalid_budget', 'budget_minutes')
    if current is not None and current.live(now):
        raise DomainError('lease_held', 'task')
    expires = min(now + max(timedelta(minutes=budget_minutes), LEASE_FLOOR), run_deadline)
    if expires <= now:
        raise DomainError('deadline_passed', 'run')
    return Lease(project_id, task_id, run_id, holder, (current.fence + 1) if current else 1, expires)


def check_fence(current, fence, now):
    """The guard on every fenced effect: the presented fence must be the task's live lease."""
    if current is None or type(fence) is not int or fence != current.fence:
        raise DomainError('stale_fence', 'lease')
    if current.released:
        raise DomainError('stale_fence', 'lease')
    if not now < current.expires_at:
        raise DomainError('lease_expired', 'lease')
    return current


def release(lease):
    return replace(lease, released=True)


class FailureClass(Enum):
    TEST_FAILURE = 'TEST_FAILURE'
    BUILD_FAILURE = 'BUILD_FAILURE'
    TIMEOUT = 'TIMEOUT'
    EMPTY_CANDIDATE = 'EMPTY_CANDIDATE'
    LEASE_EXPIRED = 'LEASE_EXPIRED'
    SCHEMA_INVALID = 'SCHEMA_INVALID'
    DB_LOCK = 'DB_LOCK'
    NETWORK_TRANSIENT = 'NETWORK_TRANSIENT'
    QUOTA_EXHAUSTED = 'QUOTA_EXHAUSTED'
    PROVIDER_UNAVAILABLE = 'PROVIDER_UNAVAILABLE'
    RUN_DEADLINE = 'RUN_DEADLINE'
    AUTH_INVALID = 'AUTH_INVALID'
    DISK_FULL = 'DISK_FULL'
    UNCLASSIFIED = 'UNCLASSIFIED'
    INTEGRITY = 'INTEGRITY'
    SECURITY = 'SECURITY'
    REVIEW_REJECTED = 'REVIEW_REJECTED'
    SSOT_CONFLICT = 'SSOT_CONFLICT'
    CANCELLED = 'CANCELLED'


class Action(Enum):
    RETRY = 'RETRY'                  # task → BLOCKED, then back to READY while attempts remain
    BLOCK_TASK = 'BLOCK_TASK'        # task → BLOCKED and stays (identical failure, no attempts left, needs a human)
    BLOCK_AND_STOP = 'BLOCK_AND_STOP'  # task → BLOCKED, not retried, run gets stop intent (security, TD-003 item 5)
    SAFE_STOP = 'SAFE_STOP'          # checkpoint, run → STOPPED; no automatic retry (quota/provider/deadline)
    STOP_RUN = 'STOP_RUN'            # run → STOPPED, fail closed (auth, disk, unclassified)
    QUARANTINE = 'QUARANTINE'        # VERIFYING → QUARANTINED and run stop intent (integrity)
    CANCEL = 'CANCEL'                # task → CANCELLED


F, A = FailureClass, Action
RETRYABLE = frozenset({F.TEST_FAILURE, F.BUILD_FAILURE, F.TIMEOUT, F.EMPTY_CANDIDATE, F.LEASE_EXPIRED,
                       F.SCHEMA_INVALID, F.DB_LOCK, F.NETWORK_TRANSIENT})
FIXED = MappingProxyType({
    F.QUOTA_EXHAUSTED: A.SAFE_STOP, F.PROVIDER_UNAVAILABLE: A.SAFE_STOP, F.RUN_DEADLINE: A.SAFE_STOP,
    F.AUTH_INVALID: A.STOP_RUN, F.DISK_FULL: A.STOP_RUN, F.UNCLASSIFIED: A.STOP_RUN,
    F.INTEGRITY: A.QUARANTINE, F.SECURITY: A.BLOCK_AND_STOP,
    F.REVIEW_REJECTED: A.BLOCK_TASK, F.SSOT_CONFLICT: A.BLOCK_TASK, F.CANCELLED: A.CANCEL})
IDENTICAL_STOPS = frozenset({F.TEST_FAILURE, F.BUILD_FAILURE})   # blueprint §7 "identical failures stop"


def decide(failure, *, digest, previous_digest, attempts_left):
    """Action for one failed attempt (TD-003 item 7). `attempts_left` is counted after this attempt."""
    if not isinstance(failure, FailureClass):
        raise DomainError('invalid_failure', 'failure')
    if failure in FIXED:
        return FIXED[failure]
    if failure in IDENTICAL_STOPS and previous_digest is not None and digest == previous_digest:
        return A.BLOCK_TASK
    return A.RETRY if attempts_left > 0 else A.BLOCK_TASK


BACKOFF_BASE = timedelta(seconds=30)
BACKOFF_CAP = timedelta(minutes=10)


def backoff(attempt_number, u):
    """NETWORK_TRANSIENT delay: min(30 s * 2^(n-1), 10 min) * u, u in [0.5, 1) from an injected random source."""
    if type(attempt_number) is not int or attempt_number < 1:
        raise DomainError('invalid_attempt', 'attempt_number')
    if not isinstance(u, float) or not 0.5 <= u < 1.0:
        raise DomainError('invalid_jitter', 'u')
    return min(BACKOFF_BASE * (2 ** (attempt_number - 1)), BACKOFF_CAP) * u

