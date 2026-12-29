"""WP-P07-04/05: evidence manifest and the mandatory quality gate (TD-016 rev 2 + R7; QA-02; MAC-013 EVD-01; SEC-T11).
Synthetic, offline; memory and SQLite stores.

Oracles: a passing gate persists a manifest whose stored canonical form re-derives its hash and whose fields bind to
the candidate, verification and journal chain head, and publishes `evidence.recorded` before `gate.passed` in one
commit. Each mandatory condition fails the gate with its own reason, in the documented order: an approval row without
its chained event, an open security violation since the run started, a broken chain from the run's first event, and
evidence that does not bind to a recorded candidate.
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mtac.domain.common import canonical_hash                                   # noqa: E402
from mtac.domain.evidence import EvidenceManifest, binding_findings, manifest_from_canonical  # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                        # noqa: E402
from mtac.ports.messages import Caller, ContractError, Role                     # noqa: E402
from mtac.ports.store import ApprovalRecord                                     # noqa: E402
import test_core as tc                                                          # noqa: E402

SECURITY = Caller('core.security', frozenset({Role.SECURITY_GOVERNOR}), frozenset({'demo'}))
WINDOWS = os.name == 'nt'


def violation(kind='RUNTIME', finding='runtime.modified'):
    return {'kind': kind, 'finding': finding, 'manifest_kind': None, 'manifest_hash': None, 'changed': None,
            'missing': None, 'extra': None, 'task_id': None, 'attempt_id': None}


class _Gate:
    def setUp(self):
        self.r = self.make_rig()
        self.run_id = self.r.start().result['run_id']
        self.assertEqual(self.r.approve(self.run_id).status.value, 'SUCCEEDED')

    def gate(self, sha=tc.SHA_A):
        return self.r.governor.decide_gate('demo', self.run_id, sha, tc.P1, self.r.ids())

    def events(self):
        return self.r.core.events(tc.OWNER, 'project:demo', 0, 500)

    def manifests(self):
        with self.r.store.read() as rd:
            return rd.evidence_manifests('demo', self.run_id)

    # --- pass: manifest recorded and bound (EVD-01) -----------------------------------------------------------------
    def test_pass_records_a_bound_manifest_before_gate_passed(self):
        self.r.verified(self.run_id)
        passed, reason, seq = self.gate()
        self.assertEqual((passed, reason), (True, None))
        evs = self.events()
        self.assertEqual([e.topic for e in evs[-2:]], ['evidence.recorded', 'gate.passed'])
        rec = tc.thaw_json(evs[-2].payload)
        (h, canon), = self.manifests()
        self.assertEqual((h, canonical_hash(canon)), (rec['manifest_hash'], rec['manifest_hash']))   # re-derivable
        m = manifest_from_canonical(canon)
        self.assertEqual(m.manifest_hash, h)
        self.assertEqual((m.candidate_sha, m.candidate_tree, m.base_commit, m.verification_id, m.scope),
                         (tc.SHA_A, '7' * 40, '6' * 40, 'ver-1', 'FULL'))
        self.assertEqual((m.counts, m.exit_code, m.report_sha256), ((1, 1, 1, 0, 0, 0, 0), 0, 'c' * 64))
        self.assertEqual((m.reviewer, m.remote_sha, m.base_tree), (None, None, None))     # not observed: not invented
        with self.r.store.read() as rd:                                    # chain head before evidence.recorded
            self.assertEqual(m.chain_seq, evs[-2].sequence - 1)
            self.assertEqual(m.chain_head, rd.chain_anchor('project:demo', m.chain_seq))
            self.assertEqual(rd.chain_rows('project:demo', evs[-2].sequence)[0].prev_hash, m.chain_head)

    def test_manifest_is_write_once_and_hash_checked(self):
        self.r.verified(self.run_id)
        self.gate()
        (h, canon), = self.manifests()
        with self.r.store.transaction() as tx, self.assertRaises(ContractError) as cm:
            tx.put_evidence_manifest(h, 'demo', self.run_id, canon, self.r.clock())
        self.assertEqual(cm.exception.reason, 'manifest_exists')
        bad = dict(canon, exit_code=1)
        with self.r.store.transaction() as tx, self.assertRaises(ContractError) as cm:
            tx.put_evidence_manifest(h, 'demo', self.run_id, bad, self.r.clock())
        self.assertEqual(cm.exception.reason, 'manifest_hash_mismatch')

    def test_only_the_governor_records_evidence(self):
        with self.assertRaises(ContractError):
            self.r.core.publish(tc.VERIFIER, 'evidence.recorded', 'demo', self.run_id,
                                {'manifest_hash': 'a' * 64, 'candidate_sha': tc.SHA_A, 'verification_id': 'v',
                                 'chain_seq': 1, 'chain_head': 'b' * 64}, self.r.ids())

    # --- mandatory conditions (QA-02) -------------------------------------------------------------------------------
    def test_approval_row_without_its_chained_event_is_refused(self):
        self.r = self.make_rig()                                # a run with no approval submitted
        run2 = self.r.start().result['run_id']
        self.r.verified(run2)
        with self.r.store.transaction() as tx:                  # a row written behind the core's back (MAJOR-8)
            run = tx.get_run('demo', run2)
            now = self.r.clock()
            tx.add_approval(ApprovalRecord('apr-forged', 'demo', run2, run.contract_hash, tc.SHA_A, tc.P1,
                                           now + timedelta(hours=1), 'owner', now))
        passed, reason, _ = self.r.governor.decide_gate('demo', run2, tc.SHA_A, tc.P1, self.r.ids())
        self.assertEqual((passed, reason), (False, 'approval.unrecorded'))
        self.assertEqual(self.manifests(), ())

    def test_a_row_below_run_started_cannot_pose_as_this_runs_approval(self):          # review MAJOR-A
        r = self.make_rig()
        r.core.publish(SECURITY, 'security.policy_violation', 'demo', None, violation(), r.ids())   # seq 1
        run_id = r.start().result['run_id']
        r.verified(run_id)
        now = r.clock()
        exp = now + timedelta(hours=1)
        with r.store.transaction() as tx:                       # a forged row ...
            run = tx.get_run('demo', run_id)
            tx.add_approval(ApprovalRecord('apr-forged', 'demo', run_id, run.contract_hash, tc.SHA_A, tc.P1, exp,
                                           'owner', now))
        self.forge_old_row(r, run_id, {'approval_id': 'apr-forged', 'candidate_sha': tc.SHA_A, 'policy_hash': tc.P1,
                                       'expires_at': exp.strftime('%Y-%m-%dT%H:%M:%SZ')})   # ... and its "event"
        passed, reason, _ = r.governor.decide_gate('demo', run_id, tc.SHA_A, tc.P1, r.ids())
        self.assertEqual((passed, reason), (False, 'approval.unrecorded'))

    def test_open_violation_since_run_start_fails_the_gate(self):
        self.r.verified(self.run_id)
        self.r.core.publish(SECURITY, 'security.policy_violation', 'demo', None, violation(), self.r.ids())
        self.assertEqual(self.gate()[:2], (False, 'security.open_violation'))

    def test_violation_before_the_run_started_does_not_count(self):
        r = self.make_rig()
        r.core.publish(SECURITY, 'security.policy_violation', 'demo', None, violation('SECRET', 'payload.secret'),
                       r.ids())
        run_id = r.start().result['run_id']
        r.approve(run_id, rev=1)
        r.verified(run_id)
        self.assertEqual(r.governor.decide_gate('demo', run_id, tc.SHA_A, tc.P1, r.ids())[:2], (True, None))

    def test_unrecorded_candidate_fails_binding(self):
        self.r._captured.add((self.run_id, tc.SHA_A))           # verification without candidate.created
        self.r.verified(self.run_id)
        self.assertEqual(self.gate()[:2], (False, 'evidence.binding'))

    def test_conflicting_candidate_trees_fail_binding(self):
        self.r.verified(self.run_id)
        tc.record_candidate(self.r.core, self.r.ids, self.run_id, tc.SHA_A, tree='8' * 40)
        self.assertEqual(self.gate()[:2], (False, 'evidence.binding'))

    def test_broken_chain_fails_the_gate_and_records_nothing(self):
        self.r.verified(self.run_id)
        self.tamper()
        passed, reason, _ = self.gate()
        self.assertEqual((passed, reason), (False, 'evidence.chain_broken'))
        self.assertEqual(self.manifests(), ())


class MemoryGate(tc.RigFactory, _Gate, unittest.TestCase):
    def forge_old_row(self, r, run_id, payload):
        from mtac.ports.messages import freeze_json
        rows = r.store._state.streams['project:demo']
        rows[0] = replace(rows[0], topic='approval.granted', run_id=run_id, payload=freeze_json(payload))

    def tamper(self):
        rows = self.r.store._state.chain['project:demo']
        rows[1] = replace(rows[1], payload={'edited': True})


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteGate(_Gate, unittest.TestCase):
    def make_rig(self):
        d = Path(tempfile.mkdtemp(prefix='mtac gate '))
        self.addCleanup(shutil.rmtree, d, True)
        self.path = d / 'gate.sqlite3'
        store = SQLiteStore(self.path)
        self.addCleanup(store.close)
        rig = tc.Rig(store)
        rig.store_path = self.path
        return rig

    def forge_old_row(self, r, run_id, payload):
        import json
        c = sqlite3.connect(r.store_path)
        try:
            c.execute('DROP TRIGGER IF EXISTS event_journal_append_only_u')
            c.execute("UPDATE event_journal SET topic='approval.granted', run_id=?, payload_json=? "
                      "WHERE seq=1 AND stream_id='project:demo'", (run_id, json.dumps(payload)))
            c.commit()
        finally:
            c.close()

    def tamper(self):
        c = sqlite3.connect(self.path)
        try:
            c.execute('DROP TRIGGER IF EXISTS event_journal_append_only_u')
            c.execute("UPDATE event_journal SET payload_json='{}' WHERE topic='candidate.created' AND stream_id='project:demo'")
            c.commit()
        finally:
            c.close()


class BindingRules(unittest.TestCase):
    V = dict(tc.completed(tc.SHA_A), contract_hash=tc.H)

    def test_each_finding(self):
        v, s = self.V, self.V['suite_hash']
        self.assertEqual(binding_findings('FULL', v, tc.SHA_A, tc.H, s, ['7' * 40]), ())
        self.assertEqual(binding_findings('FULL', v, tc.SHA_B, tc.H, s, ['7' * 40]), ('verification_candidate',))
        self.assertEqual(binding_findings('FULL', v, tc.SHA_A, tc.H2, s, ['7' * 40]), ('verification_contract',))
        self.assertEqual(binding_findings('FULL', v, tc.SHA_A, tc.H, '1' * 64, ['7' * 40]), ('verification_suite',))
        self.assertEqual(binding_findings('FULL', dict(v, expected=0, reported=0, passed=0), tc.SHA_A, tc.H, s,
                                          ['7' * 40]), ('zero_tests',))
        odd = dict(v, skipped=1)
        self.assertEqual(binding_findings('FULL', odd, tc.SHA_A, tc.H, s, ['7' * 40]), ('nonpass_counts',))
        self.assertEqual(binding_findings('TASK', odd, tc.SHA_A, tc.H, s, ['7' * 40]), ())      # TD-006 C2
        self.assertEqual(binding_findings('FULL', v, tc.SHA_A, tc.H, s, []), ('candidate_unrecorded',))

    def test_manifest_rejects_a_non_passing_record(self):
        with self.assertRaises(Exception):
            EvidenceManifest(*(['demo', 'run', None, 'FULL'] + [None] * 26 + ['FAILED']))


if __name__ == '__main__':
    unittest.main()
