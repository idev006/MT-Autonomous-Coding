"""WP-P05-00 TRACE-01 carry-in (G03 C-4): the run-start preflight re-checks the frozen requirement baseline against the
trusted record of requirement versions, and binds the SSOT manifest like the policy and acceptance manifests.
Both stores are exercised; synthetic, offline."""
import os
import sqlite3
import sys
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import contract_fixtures as cf                                                            # noqa: E402
import test_core as tc                                                                    # noqa: E402
from test_sqlite_store import dump, temp_db                                               # noqa: E402
from mtac.domain.contract import check_baseline                                           # noqa: E402
from mtac.domain.manifest import Manifest, ManifestKind                                   # noqa: E402
from mtac.domain.requirement import Requirement, RequirementState, revise, transition     # noqa: E402
from mtac.infrastructure.memory_store import MemoryStore                                  # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                  # noqa: E402
from mtac.ports.messages import ContractError, ResultStatus                               # noqa: E402

WINDOWS = os.name == 'nt'
S = RequirementState


def deferred(req):
    return transition(req, S.DEFERRED, actor=cf.OWNER, expected_revision=req.revision, ref='MAC-APP-099')[0]


class PreflightBaselineTests:
    """Run start through the real facade; subclasses pick the store."""

    def make_rig(self):
        return tc.Rig()

    def setUp(self):
        self.r = self.make_rig()

    def current(self, project='demo'):
        with self.r.store.read() as r:
            return r.requirements(project)

    def assert_refused(self, code):
        before = self.r.snapshot()
        res = self.r.start()
        self.assertEqual(res.status, ResultStatus.REJECTED, res)
        self.assertEqual(res.error.code, code)
        self.assertEqual(self.r.snapshot(), before)                   # nothing recorded: no run, no event, no receipt

    def test_matching_baseline_starts(self):
        self.assertEqual(self.r.start().status, ResultStatus.ACCEPTED)

    def test_revised_requirement_makes_the_contract_stale(self):
        req = self.current()[0]
        new, _ = revise(req, statement='A room cannot be booked twice, even by the same person.',
                        intent_ids=req.intent_ids, actor=cf.OWNER, expected_revision=req.revision)
        self.r.store.register_requirement(new)
        self.assert_refused('contract.stale_baseline')

    def test_revised_and_reapproved_requirement_still_needs_a_new_contract(self):
        req = self.current()[0]
        new, _ = revise(req, statement='Bookings never overlap.', intent_ids=req.intent_ids, actor=cf.OWNER,
                        expected_revision=req.revision)
        self.r.store.register_requirement(new)
        for to in (S.CONFIRMED, S.APPROVED):                          # each step is recorded in order
            new, _ = transition(new, to, actor=cf.OWNER, expected_revision=new.revision, ref='MAC-APP-099')
            self.r.store.register_requirement(new)
        self.assertTrue(check_baseline(cf.demo_contract('demo', requirements=(cf.requirement_ref(new),)),
                                       self.current(), self.r.clock()) == ())
        self.assert_refused('contract.stale_baseline')                # the frozen contract names version 1

    def test_lost_approval_makes_the_contract_stale(self):
        self.r.store.register_requirement(deferred(self.current()[0]))
        self.assert_refused('contract.stale_baseline')

    def test_expired_approval_makes_the_contract_stale(self):
        req = self.current()[0]
        a = replace(req.approval, expires_at=self.r.clock() + timedelta(hours=1))
        self.r.store.register_requirement(replace(req, revision=req.revision + 1, approval=a))
        contract = cf.demo_contract('demo')
        self.assertEqual(check_baseline(contract, self.current(), self.r.clock()), ())       # still valid now
        self.r.clock.now += timedelta(hours=2)
        self.assertEqual(check_baseline(contract, self.current(), self.r.clock()),
                         (('r-booking', 'requirement_not_approved'),))
        self.assert_refused('contract.stale_baseline')

    def test_missing_requirement_makes_the_contract_stale(self):
        other = Requirement('demo', 'r-other', 'Some other need.', ('i-x',), S.CAPTURED)
        self.r.store.register_requirement(other)                      # unrelated rows do not satisfy the frozen id
        with self.r.store.transaction() as tx:
            ids = [q.id for q in tx.requirements('demo')]
        self.assertEqual(sorted(ids), ['r-booking', 'r-other'])
        contract = cf.demo_contract('demo', requirements=(cf.requirement_ref(
            replace(cf.demo_requirement('demo'), id='r-never-recorded')),))
        self.r.store.register_contract(contract)
        res = self.r.start(contract_hash=contract.hash)
        self.assertEqual(res.error.code, 'contract.stale_baseline')

    def test_another_projects_requirement_does_not_satisfy_the_baseline(self):
        self.r.store.register_requirement(deferred(self.current()[0]))
        # 'other' still holds an approved r-booking with the same statement; it must not count for 'demo'
        self.assertEqual(self.current('other')[0].state, S.APPROVED)
        self.assert_refused('contract.stale_baseline')

    def test_replaced_ssot_manifest_makes_the_contract_stale(self):
        self.r.store.register_manifest(Manifest('demo', ManifestKind.SSOT, (('ssot/requirements.md', 'a' * 64),)))
        self.assert_refused('contract.stale_ssot')

    def test_restored_ssot_manifest_starts_again(self):
        self.r.store.register_manifest(Manifest('demo', ManifestKind.SSOT, (('ssot/requirements.md', 'a' * 64),)))
        self.assertEqual(self.r.start().error.code, 'contract.stale_ssot')
        self.r.store.register_manifest(cf.ssot_manifest('demo'))
        self.assertEqual(self.r.start(key='k-2').status, ResultStatus.ACCEPTED)


class MemoryPreflightBaseline(PreflightBaselineTests, unittest.TestCase):
    pass


class CheckBaselineTests(unittest.TestCase):
    """The domain check on its own, for callers that pass requirements that were not filtered by a store."""

    def setUp(self):
        self.contract, self.now = cf.demo_contract('demo'), tc.Clock()()

    def test_another_projects_identical_requirement_is_not_this_baseline(self):
        foreign = cf.demo_requirement('other')            # same id, statement and so the same content hash
        self.assertEqual(foreign.content_hash, cf.demo_requirement('demo').content_hash)
        self.assertEqual(check_baseline(self.contract, (foreign,), self.now), (('r-booking', 'requirement_missing'),))

    def test_a_new_version_with_the_same_text_is_still_a_change(self):
        req = cf.demo_requirement('demo')
        new, _ = revise(req, statement=req.statement, intent_ids=req.intent_ids, actor=cf.OWNER,
                        expected_revision=req.revision)
        for to in (S.CONFIRMED, S.APPROVED):
            new, _ = transition(new, to, actor=cf.OWNER, expected_revision=new.revision, ref='MAC-APP-099')
        self.assertEqual((new.version, new.content_hash), (2, req.content_hash))
        self.assertEqual(check_baseline(self.contract, (new,), self.now), (('r-booking', 'requirement_changed'),))


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLitePreflightBaseline(PreflightBaselineTests, unittest.TestCase):
    def make_rig(self):
        store = SQLiteStore(temp_db(self))
        self.addCleanup(store.close)
        return tc.Rig(store, dump)


class MissingSsotManifest(unittest.TestCase):
    def test_a_contract_without_an_approved_ssot_manifest_is_refused(self):
        store = MemoryStore()
        store.register_project('demo')
        store.register_manifest(cf.policy_manifest('demo'))
        store.register_manifest(cf.acceptance_manifest('demo'))
        store.register_requirement(cf.demo_requirement('demo'))
        store.register_contract(cf.demo_contract('demo'))
        r = tc.Rig.__new__(tc.Rig)
        r.store, r.clock, r.ids = store, tc.Clock(), tc.Ids()
        r.core = tc.CoreFacade(tc.core_registry(), store, r.clock, r.ids, tc.STATE, lambda: cf.CONFIG_HASH)
        self.assertEqual(r.start().error.code, 'contract.stale_ssot')


class RequirementStoreTests:
    """The requirement record, on each store."""

    def make_store(self):
        s = MemoryStore()
        s.register_project('demo')
        s.register_project('other')
        return s

    def setUp(self):
        self.s = self.make_store()
        self.req = cf.demo_requirement('demo')

    def test_round_trip_and_latest_revision_wins(self):
        self.s.register_requirement(self.req)
        later = deferred(self.req)
        self.s.register_requirement(later)
        with self.s.read() as r:
            self.assertEqual(r.requirements('demo'), (later,))
            self.assertEqual(r.requirements('other'), ())

    def test_revisions_must_follow_in_order(self):
        self.s.register_requirement(self.req)
        for bad in (self.req, replace(self.req, revision=self.req.revision + 2),
                    replace(self.req, revision=self.req.revision - 1)):
            with self.assertRaises(ContractError) as cm:
                self.s.register_requirement(bad)
            self.assertEqual(cm.exception.reason, 'requirement_write_rejected')
        with self.s.read() as r:
            self.assertEqual(r.requirements('demo'), (self.req,))

    def test_refusals(self):
        with self.assertRaises(ContractError) as cm:
            self.s.register_requirement('r-booking')
        self.assertEqual(cm.exception.reason, 'not_a_requirement')
        with self.assertRaises(ContractError) as cm:
            self.s.register_requirement(cf.demo_requirement('unknown'))
        self.assertEqual(cm.exception.reason, 'unknown_project')
        with self.s.read() as r, self.assertRaises(ContractError) as cm:
            r.put_requirement(self.req)
        self.assertEqual(cm.exception.reason, 'read_only')

    def test_projects_are_separate(self):
        self.s.register_requirement(self.req)
        self.s.register_requirement(cf.demo_requirement('other', 'A different statement for the other project.'))
        with self.s.read() as r:
            self.assertEqual([q.project_id for q in r.requirements('demo')], ['demo'])
            self.assertEqual(r.requirements('other')[0].statement, 'A different statement for the other project.')

    def test_a_failed_transaction_records_nothing(self):
        with self.assertRaises(RuntimeError):
            with self.s.transaction() as tx:
                tx.put_requirement(self.req)
                raise RuntimeError('boom')
        with self.s.read() as r:
            self.assertEqual(r.requirements('demo'), ())


class MemoryRequirementStore(RequirementStoreTests, unittest.TestCase):
    pass


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteRequirementStore(RequirementStoreTests, unittest.TestCase):
    def make_store(self):
        s = SQLiteStore(temp_db(self))
        self.addCleanup(s.close)
        s.register_project('demo')
        s.register_project('other')
        return s

    def test_rows_are_append_only(self):
        self.s.register_requirement(self.req)
        for sql in ("UPDATE requirement_version SET statement='changed'", 'DELETE FROM requirement_version'):
            with self.assertRaises(sqlite3.IntegrityError) as cm:
                self.s._conn.execute(sql)
            self.assertIn('append_only', str(cm.exception))

    def test_the_database_refuses_out_of_order_and_unapproved_rows(self):
        self.s.register_requirement(self.req)
        cols = ('project_id,id,revision,version,state,statement,intent_ids_json,confirmation_ref,approval_json,'
                'conflict_ids_json,content_hash')
        row = ['demo', 'r-booking', 1, 1, 'CAPTURED', 's', '["i"]', None, None, '[]', 'a' * 64]
        with self.assertRaises(sqlite3.IntegrityError) as cm:          # revision not above the last one
            self.s._conn.execute('INSERT INTO requirement_version(%s) VALUES (?,?,?,?,?,?,?,?,?,?,?)' % cols, row)
        self.assertIn('requirement_out_of_order', str(cm.exception))
        row[2], row[4] = 9, 'APPROVED'                                  # APPROVED without an approval
        with self.assertRaises(sqlite3.IntegrityError):
            self.s._conn.execute('INSERT INTO requirement_version(%s) VALUES (?,?,?,?,?,?,?,?,?,?,?)' % cols, row)

    def test_altered_text_is_detected_on_read(self):
        self.s.register_requirement(self.req)
        self.s._conn.execute('DROP TRIGGER requirement_version_write_once_u')        # an attacker with file access
        self.s._conn.execute("UPDATE requirement_version SET statement='Double bookings are fine.'")
        with self.s.read() as r, self.assertRaises(ContractError) as cm:
            r.requirements('demo')
        self.assertEqual(cm.exception.reason, 'requirement_hash_mismatch')

    def test_the_approval_survives_a_restart(self):
        a = replace(self.req.approval, expires_at=tc.Clock()() + timedelta(days=1))
        req = replace(self.req, approval=a)
        self.s.register_requirement(req)
        path = Path(self.s._conn.execute('PRAGMA database_list').fetchone()[2])
        self.s.close()
        with SQLiteStore(path) as again, again.read() as r:
            self.assertEqual(r.requirements('demo'), (req,))


if __name__ == '__main__':
    unittest.main()
