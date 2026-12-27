"""WP-P06-06: per-task cumulative oracle, verifier lineage and test.completed v2 (TD-006 rev 3 + C1-C3, A2; TD-007
N1/N2). Pure rules first, then the trusted verifier on real processes and real Git (reusing the WP-P03-09 rig).
Synthetic data only; no provider is called."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from mtac.core.governor import task_verification_reason, verification_reason            # noqa: E402
from mtac.domain.common import DomainError                                                 # noqa: E402
from mtac.domain.verification import (VerificationStatus as VS, evaluate, ids_sha256,     # noqa: E402
                                      refs_sha256, resolve_oracles)
import test_verification as tv                                                             # noqa: E402

EXP = frozenset({'test_a.A.test_1', 'test_a.A.test_2', 'test_b.B.test_3'})
MINE = frozenset({'test_a.A.test_1'})


def verdict(results, exit_code, required=MINE, **kw):
    v = evaluate(EXP, tv.NONCE, tv.report(results, **kw), exit_code, required=required)
    return v.status, v.reason


class TaskScopeRules(unittest.TestCase):
    ALL = {'test_a.A.test_1': 'passed', 'test_a.A.test_2': 'passed', 'test_b.B.test_3': 'passed'}

    def test_task_pass_decided_on_the_cumulative_set(self):
        other_failed = dict(self.ALL, **{'test_b.B.test_3': 'failed'})
        self.assertEqual(verdict(other_failed, 1), (VS.PASSED, 'tests.passed'))          # C2: exit agrees (1)
        self.assertEqual(verdict(other_failed, 1, required=None), (VS.FAILED, 'tests.failed'))   # FULL unchanged
        v = evaluate(EXP, tv.NONCE, tv.report(other_failed), 1, required=MINE)
        self.assertEqual((v.counts.passed, v.counts.failed), (2, 1))                     # out-of-set stays counted
        mine_failed = dict(self.ALL, **{'test_a.A.test_1': 'failed'})
        self.assertEqual(verdict(mine_failed, 1), (VS.FAILED, 'tests.failed'))
        self.assertEqual(verdict(dict(self.ALL, **{'test_a.A.test_1': 'skipped'}), 1), (VS.FAILED, 'tests.skipped'))
        self.assertEqual(verdict(dict(self.ALL, **{'test_a.A.test_1': 'expected_failure'}), 1),
                         (VS.FAILED, 'tests.not_passed'))

    def test_every_other_rule_still_holds(self):
        other_failed = dict(self.ALL, **{'test_b.B.test_3': 'failed'})
        self.assertEqual(verdict(other_failed, 0), (VS.INVALID, 'exit.inconsistent'))     # C2: full report decides
        self.assertEqual(verdict(self.ALL, 0, control_outcome='passed'), (VS.INVALID, 'report.control_not_failed'))
        missing = {k: v for k, v in self.ALL.items() if k != 'test_b.B.test_3'}
        self.assertEqual(verdict(missing, 0), (VS.INVALID, 'suite.mismatch'))            # every test exactly once
        extra = dict(self.ALL, **{'test_c.C.test_9': 'passed'})
        self.assertEqual(verdict(extra, 0), (VS.INVALID, 'suite.mismatch'))
        fixture = dict(self.ALL, **{'mtac_fixture.test_b.B.setUpClass': 'error'})
        self.assertEqual(verdict(fixture, 1)[0], VS.FAILED)
        for bad in (frozenset(), frozenset({'test_x.X.test_0'}), {'test_a.A.test_1'}):
            with self.subTest(required=bad), self.assertRaises(DomainError):
                evaluate(EXP, tv.NONCE, tv.report(self.ALL), 0, required=bad)

    def test_resolution_and_hashes(self):
        self.assertEqual(resolve_oracles((('test_a.py', 'A.test_1'),), EXP), MINE)
        self.assertEqual(resolve_oracles((('test_a.py', 'test_a.A.test_1'),), EXP), MINE)
        self.assertEqual(resolve_oracles((('test_a.py', 'test_1'),), EXP), MINE)
        for refs in ((('test_a.py', 'test_9'),), (('test_b.py', 'A.test_1'),), (('test_a.py', 'A'),),
                     (('notes.txt', 'test_1'),), ()):
            with self.subTest(refs=refs), self.assertRaises(DomainError):
                resolve_oracles(refs, EXP)
        amb = frozenset({'test_a.A.test_1', 'test_a.B.test_1'})
        with self.assertRaises(DomainError):
            resolve_oracles((('test_a.py', 'test_1'),), amb)                              # ambiguous
        r1 = (('test_a.py', 'A.test_1'), ('test_b.py', 'B.test_3'))
        self.assertEqual(refs_sha256(r1), refs_sha256(tuple(reversed(r1))))
        self.assertNotEqual(refs_sha256(r1), refs_sha256(r1[:1]))
        self.assertEqual(ids_sha256(EXP), ids_sha256(frozenset(reversed(sorted(EXP)))))


class Run:
    contract_hash = 'c' * 64


class Contract:
    acceptance_manifest_hash = 's' * 64


def payload(status='PASSED', scope='TASK', task_id='t-1', set_hash='1' * 64, sha='a' * 40):
    return {'candidate_sha': sha, 'contract_hash': Run.contract_hash, 'suite_hash': Contract.acceptance_manifest_hash,
            'status': status, 'scope': scope, 'task_id': task_id, 'expected_set_sha256': set_hash}


class GateEvidence(unittest.TestCase):
    """TD-007 N1: latest result for the candidate wins across scopes; G03 gate needs FULL."""

    def task(self, completed, task_id='t-1', set_hash='1' * 64):
        return task_verification_reason(Run, Contract, Contract.acceptance_manifest_hash, completed, 'a' * 40,
                                        task_id, set_hash)

    def full(self, completed):
        return verification_reason(Run, Contract, Contract.acceptance_manifest_hash, completed, 'a' * 40)

    def test_task_gate(self):
        self.assertIsNone(self.task([payload()]))
        self.assertEqual(self.task([]), 'verification.missing')
        self.assertEqual(self.task([payload(), payload('FAILED', 'FULL', None, '2' * 64)]), 'verification.not_passed')
        self.assertEqual(self.task([payload()], task_id='t-2'), 'verification.scope_mismatch')
        self.assertEqual(self.task([payload()], set_hash='3' * 64), 'verification.scope_mismatch')
        self.assertEqual(self.task([payload(scope='FULL', task_id=None)]), 'verification.scope_mismatch')
        self.assertIsNone(self.task([payload('FAILED'), payload()]))                     # a later TASK PASS
        stale = dict(payload(), suite_hash='x' * 64)
        self.assertEqual(self.task([stale]), 'verification.stale')

    def test_g03_gate_needs_full(self):
        self.assertEqual(self.full([payload()]), 'verification.scope_mismatch')          # TASK PASS never enough
        self.assertIsNone(self.full([payload(scope='FULL', task_id=None)]))
        v1 = {k: v for k, v in payload(scope='FULL').items() if k not in ('scope', 'task_id', 'expected_set_sha256')}
        self.assertIsNone(self.full([v1]))                                                 # C3: v1 reads as FULL
        self.assertEqual(self.full([payload(scope='FULL', task_id=None), payload()]), 'verification.scope_mismatch')


PARTIAL = 'def book(free, room):\n    return free - {room}\n'      # passes 2 of 3: never refuses a taken room
MINE_REF = (('test_booking.py', 'Booking.test_books_a_free_room'),)


@unittest.skipUnless(tv.WINDOWS and tv.GIT, 'Windows Job Objects and git required')
class TaskScopeVerifier(unittest.TestCase):
    WHEN = tv.ProtectedVerificationTests.WHEN
    setUp = tv.ProtectedVerificationTests.setUp
    candidate = tv.ProtectedVerificationTests.candidate
    events = tv.ProtectedVerificationTests.events
    completed = tv.ProtectedVerificationTests.completed

    def verify(self, cand, scope=None):
        from mtac.ports.engine import CancellationToken
        self.n += 1
        return self.verifier.verify(cand, 'ver-%d' % self.n, self.oracle, self.paths.data_dir(), 60,
                                    CancellationToken(), self.ids(), scope=scope)

    def scope(self, refs=MINE_REF, base=None, kind='TASK'):
        from mtac.core.verifier import VerificationScope
        if kind == 'FULL':
            return VerificationScope('FULL', base or self.base_sha)
        return VerificationScope('TASK', base or self.base_sha, 't-1', refs)

    def test_task_pass_with_an_out_of_set_failure_then_full_overrides_the_gate(self):
        _, cand = self.candidate({'booking.py': tv.GOOD.replace('    if room not in free:\n        raise '
                                                                 'ValueError(room)\n', '')})
        out = self.verify(cand, self.scope())
        self.assertEqual((out.verdict.status, out.verdict.reason), (VS.PASSED, 'tests.passed'))
        c = self.completed()
        self.assertEqual((c['scope'], c['task_id'], c['expected_set_sha256']), ('TASK', 't-1', refs_sha256(MINE_REF)))
        self.assertEqual((c['passed'], c['failed'], c['exit_code'] != 0), (2, 1, True))   # counted, C2 agreement
        policy = self.tc.P1
        self.assertEqual(self.rig.approve(self.run_id, sha=cand.commit, policy=policy).status.value, 'SUCCEEDED')
        passed, reason, _ = self.governor.decide_task_gate('demo', self.run_id, 't-1', cand.commit,
                                                           refs_sha256(MINE_REF), policy, self.ids())
        self.assertEqual((passed, reason), (True, None))
        gate = dict(self.events('gate.passed')[-1].payload)
        self.assertEqual(gate['evidence_ref'], 'verification:' + c['verification_id'])   # N2: names the v2 result
        passed, reason, _ = self.governor.decide_gate('demo', self.run_id, cand.commit, policy, self.ids())
        self.assertEqual((passed, reason), (False, 'verification.scope_mismatch'))         # G03 gate needs FULL
        full = self.verify(cand, self.scope(kind='FULL'))
        self.assertEqual(full.verdict.status, VS.FAILED)
        self.assertEqual(self.completed()['scope'], 'FULL')
        passed, reason, _ = self.governor.decide_task_gate('demo', self.run_id, 't-1', cand.commit,
                                                           refs_sha256(MINE_REF), policy, self.ids())
        self.assertEqual((passed, reason), (False, 'verification.not_passed'))             # latest result wins

    def test_task_scope_fails_on_its_own_tests_and_on_unknown_oracles(self):
        _, cand = self.candidate({'booking.py': tv.STUB + '# changed\n'})
        self.assertEqual(self.verify(cand, self.scope()).verdict.status, VS.FAILED)
        out = self.verify(cand, self.scope(refs=(('test_booking.py', 'test_not_there'),)))
        self.assertEqual((out.verdict.status, out.verdict.reason), (VS.INVALID, 'suite.missing_oracle'))
        self.assertEqual(self.completed()['scope'], 'TASK')

    def test_lineage_base_must_be_the_recorded_chain_head(self):
        _, cand = self.candidate({'booking.py': tv.GOOD})
        out = self.verify(cand, self.scope(base='f' * 40))
        self.assertEqual((out.verdict.status, out.verdict.reason), (VS.INVALID, 'candidate.base_mismatch'))
        self.assertEqual(self.verify(cand, self.scope()).verdict.status, VS.PASSED)

    def test_the_g03_path_emits_v2_full(self):
        _, cand = self.candidate({'booking.py': tv.GOOD})
        self.assertEqual(self.verify(cand).verdict.status, VS.PASSED)
        c = self.completed()
        self.assertEqual((c['scope'], c['task_id']), ('FULL', None))
        self.assertEqual(c['expected_set_sha256'], ids_sha256(frozenset({
            'test_booking.Booking.test_books_a_free_room', 'test_booking.Booking.test_refuses_a_taken_room',
            'test_booking.Booking.test_thai_room_name'})))
        self.assertEqual(self.events('test.completed')[-1].schema_version, 2)


if __name__ == '__main__':
    unittest.main()
