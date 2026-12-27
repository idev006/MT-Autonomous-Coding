"""WP-P06-02: task leases with fencing and the failure taxonomy (blueprint §7; MT-CP §4; TD-003 items 6–7)."""
import random
import unittest
from datetime import datetime, timedelta, timezone

from mtac.domain.common import DomainError
from mtac.domain.lease import (FIXED, LEASE_FLOOR, RETRYABLE, Action, FailureClass, Lease, backoff, check_fence,
                               decide, grant_lease, release)

T0 = datetime(2026, 12, 28, 20, 0, tzinfo=timezone.utc)
DEADLINE = T0 + timedelta(hours=8)
F, A = FailureClass, Action


def grant(current=None, now=T0, budget=30, deadline=DEADLINE):
    return grant_lease(current, project_id='p1', task_id='t-1', run_id='run-1', holder='core.scheduler',
                       now=now, budget_minutes=budget, run_deadline=deadline)


class Leases(unittest.TestCase):
    def test_first_lease_has_fence_one_and_floor(self):
        l1 = grant(budget=5)
        self.assertEqual(l1.fence, 1)
        self.assertEqual(l1.expires_at, T0 + LEASE_FLOOR)                 # budget below the 20 min floor
        self.assertEqual(grant(budget=45).expires_at, T0 + timedelta(minutes=45))

    def test_expiry_capped_by_run_deadline(self):
        self.assertEqual(grant(deadline=T0 + timedelta(minutes=3)).expires_at, T0 + timedelta(minutes=3))
        with self.assertRaises(DomainError) as cm:
            grant(deadline=T0)
        self.assertEqual(cm.exception.reason, 'deadline_passed')

    def test_live_lease_is_never_stolen(self):
        l1 = grant()
        with self.assertRaises(DomainError) as cm:
            grant(l1, now=T0 + timedelta(minutes=1))
        self.assertEqual(cm.exception.reason, 'lease_held')

    def test_fence_grows_strictly_after_expiry_or_release(self):
        l1 = grant()
        l2 = grant(l1, now=l1.expires_at)                                  # expired at exactly expires_at
        self.assertEqual(l2.fence, 2)
        l3 = grant(release(l2), now=T0 + timedelta(minutes=40))
        self.assertEqual(l3.fence, 3)

    def test_check_fence(self):
        l1 = grant()
        self.assertIs(check_fence(l1, 1, T0 + timedelta(minutes=1)), l1)
        for fence in (0, 2, '1', None, True):
            with self.subTest(fence=fence), self.assertRaises(DomainError) as cm:
                check_fence(l1, fence, T0)
            self.assertEqual(cm.exception.reason, 'stale_fence')
        with self.assertRaises(DomainError) as cm:
            check_fence(l1, 1, l1.expires_at)
        self.assertEqual(cm.exception.reason, 'lease_expired')
        with self.assertRaises(DomainError) as cm:
            check_fence(release(l1), 1, T0)
        self.assertEqual(cm.exception.reason, 'stale_fence')
        with self.assertRaises(DomainError):
            check_fence(None, 1, T0)

    def test_superseded_holder_cannot_commit(self):
        """Fence race: holder 1 stalls past expiry, holder 2 takes the task; holder 1's late commit is refused."""
        l1 = grant()
        late = l1.expires_at + timedelta(seconds=1)
        l2 = grant(l1, now=late)
        with self.assertRaises(DomainError) as cm:
            check_fence(l2, l1.fence, late)
        self.assertEqual(cm.exception.reason, 'stale_fence')
        self.assertIs(check_fence(l2, l2.fence, late), l2)

    def test_invalid_inputs(self):
        with self.assertRaises(DomainError):
            grant(budget=0)
        with self.assertRaises(DomainError):
            grant(now=datetime(2026, 12, 28))                              # naive time
        with self.assertRaises(DomainError):
            Lease('p1', 't-1', 'run-1', 'core.scheduler', 0, DEADLINE)


class Taxonomy(unittest.TestCase):
    def test_every_class_has_exactly_one_rule(self):
        self.assertEqual(set(FIXED) | RETRYABLE, set(FailureClass))
        self.assertFalse(set(FIXED) & RETRYABLE)

    def test_fixed_actions_match_td003(self):
        expect = {F.QUOTA_EXHAUSTED: A.SAFE_STOP, F.PROVIDER_UNAVAILABLE: A.SAFE_STOP, F.RUN_DEADLINE: A.SAFE_STOP,
                  F.AUTH_INVALID: A.STOP_RUN, F.DISK_FULL: A.STOP_RUN, F.UNCLASSIFIED: A.STOP_RUN,
                  F.INTEGRITY: A.QUARANTINE, F.SECURITY: A.BLOCK_AND_STOP, F.REVIEW_REJECTED: A.BLOCK_TASK,
                  F.SSOT_CONFLICT: A.BLOCK_TASK, F.CANCELLED: A.CANCEL}
        for cls, action in expect.items():
            with self.subTest(cls=cls):
                self.assertIs(decide(cls, digest='x', previous_digest=None, attempts_left=2), action)

    def test_fixed_actions_ignore_attempts(self):
        """No quota, auth or storage failure is ever retried, whatever attempts remain (no automatic quota retry)."""
        for cls in FIXED:
            self.assertIsNot(decide(cls, digest='x', previous_digest=None, attempts_left=3), A.RETRY)

    def test_retryable(self):
        for cls in RETRYABLE:
            with self.subTest(cls=cls):
                self.assertIs(decide(cls, digest='a', previous_digest='b', attempts_left=1), A.RETRY)
                self.assertIs(decide(cls, digest='a', previous_digest='b', attempts_left=0), A.BLOCK_TASK)

    def test_identical_failures_stop(self):
        for cls in (F.TEST_FAILURE, F.BUILD_FAILURE):
            self.assertIs(decide(cls, digest='d', previous_digest='d', attempts_left=2), A.BLOCK_TASK)
            self.assertIs(decide(cls, digest='d', previous_digest=None, attempts_left=2), A.RETRY)
        self.assertIs(decide(F.TIMEOUT, digest='d', previous_digest='d', attempts_left=2), A.RETRY)

    def test_unknown_class_refused(self):
        with self.assertRaises(DomainError):
            decide('TEST_FAILURE', digest='d', previous_digest=None, attempts_left=1)

    def test_backoff_bounds(self):
        rng = random.Random(1)
        for n in range(1, 12):
            u = 0.5 + rng.random() * 0.5
            if u >= 1.0:
                continue
            d = backoff(n, u)
            cap = min(timedelta(seconds=30) * 2 ** (n - 1), timedelta(minutes=10))
            self.assertTrue(cap * 0.5 <= d < cap, (n, d))
        self.assertEqual(backoff(1, 0.5), timedelta(seconds=15))
        self.assertEqual(backoff(30, 0.5), timedelta(minutes=5))
        for bad in ((0, 0.5), (1, 1.0), (1, 0.49), (1, 1)):
            with self.assertRaises(DomainError):
                backoff(*bad)


if __name__ == '__main__':
    unittest.main()
