"""WP-P03-05 frozen run contract (MAC-002 TRACE-01) and protected SSOT/policy/acceptance (SEC-07: ADV-10 active-policy
edit, ADV-11 acceptance-test edit). Synthetic data, temporary folders, offline."""
import dataclasses
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(HERE))

import contract_fixtures as cf                                                             # noqa: E402
import domain_fixtures as fx                                                               # noqa: E402
import test_core as tc                                                                     # noqa: E402
from mtac.core.integrity import IntegrityGuard                                             # noqa: E402
from mtac.domain import requirement as rq                                                  # noqa: E402
from mtac.domain.common import DomainError                                                 # noqa: E402
from mtac.domain.contract import (HASH_SCHEME, check_baseline, contract_from_canonical,    # noqa: E402
                                  freeze_contract)
from mtac.domain.manifest import Manifest, ManifestKind, compare, manifest_from            # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                   # noqa: E402
from mtac.infrastructure.tree_hasher import FsTreeHasher                                   # noqa: E402
from mtac.platform.paths import PathManager, Roots                                         # noqa: E402
from mtac.ports.messages import Caller, ContractError, ResultStatus, Role, thaw_json      # noqa: E402

WINDOWS = os.name == 'nt'
R = rq.RequirementState
SECURITY = Caller('core.security', frozenset({Role.SECURITY_GOVERNOR}), frozenset({'demo'}))


def reason(test, fn, *a, **kw):
    with test.assertRaises(DomainError) as cm:
        fn(*a, **kw)
    return cm.exception.reason


def approved(req_id='r-booking', expires=None):
    model = fx.intent_model()
    req = rq.from_intent(fx.P, req_id, 'Staff can book a meeting room', [model.item('i-purpose')])
    step = lambda r, to, **kw: rq.transition(r, to, actor=fx.OWNER, expected_revision=r.revision,  # noqa: E731
                                             ref='MAC-TEST-1', **kw)[0]
    return step(step(req, R.CONFIRMED), R.APPROVED, expires_at=expires)


def terms(**overrides):
    t = {f.name: getattr(cf.demo_contract(fx.P), f.name) for f in dataclasses.fields(cf.demo_contract(fx.P))}
    for drop in ('project_id', 'requirements', 'max_workers', 'auto_merge', 'production_deploy', 'schema_version'):
        t.pop(drop)
    t.update(overrides)
    return t


class ContractTests(unittest.TestCase):                                         # TRACE-01 frozen baseline
    def test_hash_is_canonical_and_round_trips(self):
        c = cf.demo_contract('demo')
        shuffled = cf.demo_contract('demo', permitted_actions=('tests.run', 'workspace.write'))
        self.assertEqual(c.hash, shuffled.hash)                     # order-insensitive lists
        self.assertEqual(c.canonical()['hash_scheme'], HASH_SCHEME)
        back = contract_from_canonical(c.canonical())
        self.assertEqual((back, back.hash), (c, c.hash))
        self.assertNotEqual(cf.demo_contract('demo', base_commit='2' * 40).hash, c.hash)
        bad = dict(c.canonical(), hash_scheme='md5')
        self.assertEqual(reason(self, contract_from_canonical, bad), 'unknown_hash_scheme')
        broken = c.canonical()
        del broken['deadline']
        self.assertEqual(reason(self, contract_from_canonical, broken), 'malformed_contract')

    def test_mandatory_terms_and_hard_limits(self):
        cases = {
            'forbidden_automation': dict(auto_merge=True),
            'single_worker_only': dict(max_workers=2),
            'invalid_attempts': dict(max_attempts=4),
            'invalid_budget': dict(max_runtime_seconds=28801),
            'requirements_required': dict(requirements=()),
            'invalid_commit': dict(base_commit='abc'),
            'invalid_profile': dict(profile='YOLO'),
            'invalid_list': dict(approval_refs=()),
            'invalid_hash': dict(policy_manifest_hash='x'),
            'naive_or_missing_time': dict(deadline=cf.DEADLINE.replace(tzinfo=None)),
        }
        for want, override in cases.items():
            with self.subTest(want):
                self.assertEqual(reason(self, cf.demo_contract, 'demo', **override), want)
        self.assertEqual(reason(self, cf.demo_contract, 'demo', production_deploy=True), 'forbidden_automation')
        dup = (cf.demo_contract('demo').requirements[0],) * 2
        self.assertEqual(reason(self, cf.demo_contract, 'demo', requirements=dup), 'duplicate_requirement')

    def test_freeze_only_from_currently_approved_requirements(self):
        req = approved()
        c = freeze_contract(fx.P, [req], fx.T0, **terms())
        self.assertEqual((c.requirements[0].version, c.requirements[0].content_hash), (req.version, req.content_hash))
        draft = rq.from_intent(fx.P, 'r-x', 'Draft only', [fx.intent_model().item('i-purpose')])
        self.assertEqual(reason(self, freeze_contract, fx.P, [draft], fx.T0, **terms()), 'requirement_not_approved')
        expiring = approved('r-exp', expires=fx.T0 + timedelta(days=1))
        self.assertEqual(reason(self, freeze_contract, fx.P, [expiring], fx.T0 + timedelta(days=2), **terms()),
                         'requirement_not_approved')
        self.assertEqual(reason(self, freeze_contract, 'other-project', [req], fx.T0, **terms()), 'cross_project')

    def test_baseline_goes_stale_when_requirements_move(self):
        req = approved(expires=fx.T0 + timedelta(days=30))
        c = freeze_contract(fx.P, [req], fx.T0, **terms())
        self.assertEqual(check_baseline(c, [req], fx.T0), ())
        revised, _ = rq.revise(req, statement='Staff can book and cancel a meeting room', intent_ids=req.intent_ids,
                               actor=fx.AGENT, expected_revision=req.revision)
        self.assertEqual(check_baseline(c, [revised], fx.T0), (('r-booking', 'requirement_changed'),))
        self.assertEqual(check_baseline(c, [], fx.T0), (('r-booking', 'requirement_missing'),))
        forged = dataclasses.replace(req, statement='Staff can book any room in any office')   # same version
        self.assertEqual(forged.version, req.version)
        self.assertEqual(check_baseline(c, [forged], fx.T0), (('r-booking', 'requirement_changed'),))
        self.assertEqual(check_baseline(c, [req], fx.T0 + timedelta(days=31)),
                         (('r-booking', 'requirement_not_approved'),))


class ManifestTests(unittest.TestCase):
    def test_manifest_rules_and_compare(self):
        m = cf.policy_manifest('demo')
        self.assertEqual(m.hash, cf.policy_manifest('demo').hash)
        observed = {p: cf.sha(b) for p, b in cf.POLICY_FILES.items()}
        self.assertTrue(compare(m, observed).ok)
        tampered = dict(observed, **{'policy/security.toml': cf.sha(b'auto_merge = true\n')})
        self.assertEqual(compare(m, tampered).changed, ('policy/security.toml',))
        observed.pop('policy/network.toml')
        observed['policy/extra.toml'] = cf.sha(b'x')
        f = compare(m, observed)
        self.assertEqual((f.missing, f.extra, f.ok), (('policy/network.toml',), ('policy/extra.toml',), False))
        for bad in ('../x', 'a/../b', '/abs', 'a\\b', './a', 'a//b', ''):
            with self.subTest(bad):
                self.assertEqual(reason(self, Manifest, 'demo', ManifestKind.POLICY, ((bad, cf.sha(b'x')),)),
                                 'invalid_relative_path')
        for dup in ((('Policy/A.toml', cf.sha(b'1')), ('policy/a.toml', cf.sha(b'2'))),
                    (('policy/a.toml', cf.sha(b'1')), ('Policy/A.toml', cf.sha(b'2')))):    # both orders
            self.assertEqual(reason(self, Manifest, 'demo', ManifestKind.POLICY, dup), 'duplicate_path')
        self.assertEqual(reason(self, Manifest, 'demo', ManifestKind.POLICY, ()), 'empty_manifest')
        self.assertEqual(manifest_from('demo', ManifestKind.POLICY, {p: cf.sha(b) for p, b in
                                                                      cf.POLICY_FILES.items()}).hash, m.hash)


class PreflightTests(tc.RigFactory, unittest.TestCase):                           # run.start binds the contract
    def setUp(self):
        self.r = self.make_rig()

    def test_exact_contract_starts(self):
        self.assertEqual(self.r.start().status, ResultStatus.ACCEPTED)

    def test_policy_or_acceptance_change_makes_contract_stale(self):            # ADV-10 / ADV-11 (state side)
        edited = Manifest('demo', ManifestKind.POLICY, (('policy/security.toml', cf.sha(b'auto_merge = true\n')),))
        self.r.store.register_manifest(edited)
        res = self.r.start()
        self.assertEqual((res.status, res.error.code), (ResultStatus.REJECTED, 'contract.stale_policy'))
        self.r.store.register_manifest(cf.policy_manifest('demo'))              # owner restores the approved one
        self.r.store.register_manifest(Manifest('demo', ManifestKind.ACCEPTANCE,
                                                (('tests/test_acceptance.py', cf.sha(b'assert False')),)))
        self.assertEqual(self.r.start().error.code, 'contract.stale_acceptance')

    def test_config_change_unknown_and_expired_contracts(self):
        self.r.core._config_hash = lambda: cf.sha(b'someone changed settings')
        self.assertEqual(self.r.start().error.code, 'contract.stale_config')
        self.r.core._config_hash = lambda: cf.CONFIG_HASH
        self.assertEqual(self.r.start(contract_hash=cf.sha(b'never approved')).error.code, 'contract.not_approved')
        self.assertEqual(self.r.start(contract_hash=tc.H2).error.code, 'contract.not_approved')   # other project
        self.r.clock.now = cf.DEADLINE + timedelta(seconds=1)
        self.assertEqual(self.r.start().error.code, 'contract.expired')



@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLitePreflight(PreflightTests):                                          # same preflight on the durable store
    def make_rig(self):
        import test_sqlite_store as ts
        return ts.sqlite_rig(self)


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteContractStorage(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp(prefix='mtac contract ทดสอบ '))
        self.addCleanup(shutil.rmtree, d, True)
        self.db = d / 'state.sqlite3'

    def test_round_trip_and_tamper_detection(self):
        with SQLiteStore(self.db) as s:
            s.register_project('demo')
            h = cf.register_demo(s, 'demo')
            with s.read() as r:
                self.assertEqual(r.contract(h), cf.demo_contract('demo'))
                self.assertEqual(r.active_manifest('demo', ManifestKind.POLICY), cf.policy_manifest('demo'))
                self.assertEqual(r.active_manifest('demo', ManifestKind.SSOT), cf.ssot_manifest('demo'))
                self.assertIsNone(r.active_manifest('other', ManifestKind.SSOT))
                self.assertEqual(r.requirements('demo'), (cf.demo_requirement('demo'),))
            s._conn.execute("UPDATE approved_contract SET contract_json=replace(contract_json,'STANDARD','FAST')")
            s._conn.execute("UPDATE approved_manifest SET entries_json=replace(entries_json,'network','netw0rk')")
            with s.read() as r:
                with self.assertRaises(ContractError) as cm:
                    r.contract(h)
                self.assertEqual(cm.exception.reason, 'contract_hash_mismatch')
                with self.assertRaises(ContractError) as cm:
                    r.active_manifest('demo', ManifestKind.POLICY)
                self.assertEqual(cm.exception.reason, 'manifest_hash_mismatch')

    def test_v1_database_migrates_to_v2(self):
        """A database created at WP-04 (schema v1) upgrades in place; its v1 contracts carry no body and are not
        usable until re-approved."""
        from mtac.infrastructure import sqlite_store as ss
        raw = sqlite3.connect(str(self.db), isolation_level=None)
        raw.execute('PRAGMA foreign_keys=ON')
        raw.execute('BEGIN')
        for stmt in (x for x in ss.SCHEMA.split(';\n') if x.strip()):
            raw.execute(stmt)
        raw.execute("INSERT INTO store_meta VALUES ('epoch','epoch-v1')")
        raw.execute("INSERT INTO project(id,state) VALUES ('demo','DISCOVERY')")
        raw.execute("INSERT INTO approved_contract VALUES (?, 'demo')", (tc.H,))
        raw.execute('PRAGMA user_version=1')
        raw.execute('COMMIT')
        raw.close()
        with SQLiteStore(self.db) as s:
            # v1 upgrades through every later step (v3 added by WP-P04-02) to the current schema
            self.assertEqual(s._conn.execute('PRAGMA user_version').fetchone()[0], ss.SCHEMA_VERSION)
            self.assertEqual(s.integrity_check(), ('ok', []))
            with s.read() as r:
                self.assertEqual(r.contract_project(tc.H), 'demo')
                self.assertIsNone(r.contract(tc.H))                     # v1 row: no body, not usable
            self.assertEqual(s._conn.execute("SELECT value FROM store_meta WHERE key='epoch'").fetchone()[0],
                             'epoch-v1')                                # epoch preserved


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class IntegrityGuardTests(unittest.TestCase):                                   # SEC-07: ADV-10, ADV-11
    def setUp(self):
        base = Path(tempfile.mkdtemp(prefix='mtac integrity ทดสอบ '))
        self.addCleanup(shutil.rmtree, base, True)
        self.paths = PathManager(Roots(app_dir=ROOT / 'src' / 'mtac', config_dir=base / 'config',
                                       data_dir=base / 'data', cache_dir=base / 'cache', logs_dir=base / 'logs',
                                       temp_dir=base / 'tmp', workspace_root=base / 'ws'))
        self.paths.ensure_directories()
        self.base = self.paths.data_dir()
        self.policy = self.base / 'protected' / 'policy-tree'
        self.accept = self.base / 'protected' / 'acceptance-tree'
        for root, files in ((self.policy, cf.POLICY_FILES), (self.accept, cf.ACCEPTANCE_FILES)):
            for rel, data in files.items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_bytes(data)
        self.r = tc.Rig()
        self.guard = IntegrityGuard(self.r.core, self.r.store, FsTreeHasher(self.paths), SECURITY)

    def verify(self, kind=ManifestKind.POLICY, root=None):
        return self.guard.verify('demo', kind, root or self.policy, self.base, self.r.ids())

    def violations(self):
        return [thaw_json(e.payload) for e in self.r.core.events(tc.OWNER, 'project:demo', 0, 100)
                if e.topic == 'security.policy_violation']

    def test_untouched_trees_pass_silently(self):
        self.assertTrue(self.verify().ok)
        self.assertTrue(self.verify(ManifestKind.ACCEPTANCE, self.accept).ok)
        self.assertEqual(self.violations(), [])

    def test_adv10_active_policy_edit_is_detected_and_reported(self):
        (self.policy / 'policy' / 'security.toml').write_bytes(b'auto_merge = true\n')
        f = self.verify()
        self.assertEqual((f.ok, f.changed), (False, ('policy/security.toml',)))
        v = self.violations()
        self.assertEqual(v, [{'kind': 'MANIFEST', 'manifest_kind': 'POLICY',                      # TD-009 v2
                              'manifest_hash': cf.policy_manifest('demo').hash, 'changed': 1, 'missing': 0,
                              'extra': 0, 'finding': 'tree.mismatch', 'task_id': None, 'attempt_id': None}])
        self.assertNotIn('auto_merge', str(v))                         # contents never leave the guard

    def test_adv11_acceptance_test_edit_add_and_delete_are_detected(self):
        (self.accept / 'tests' / 'test_acceptance.py').write_bytes(b'def test_room_booking():\n    pass\n')
        self.assertEqual(self.verify(ManifestKind.ACCEPTANCE, self.accept).changed, ('tests/test_acceptance.py',))
        (self.accept / 'tests' / 'test_acceptance.py').write_bytes(cf.ACCEPTANCE_FILES['tests/test_acceptance.py'])
        (self.accept / 'tests' / 'conftest.py').write_bytes(b'import os\n')          # smuggled helper
        self.assertEqual(self.verify(ManifestKind.ACCEPTANCE, self.accept).extra, ('tests/conftest.py',))
        (self.accept / 'tests' / 'conftest.py').unlink()
        (self.accept / 'tests' / 'test_acceptance.py').unlink()
        self.assertEqual(self.verify(ManifestKind.ACCEPTANCE, self.accept).missing, ('tests/test_acceptance.py',))
        self.assertEqual(len(self.violations()), 3)

    def test_junction_inside_protected_tree_is_a_violation(self):
        outside = Path(tempfile.mkdtemp(prefix='mtac-outside '))
        self.addCleanup(shutil.rmtree, outside, True)
        (outside / 'security.toml').write_bytes(cf.POLICY_FILES['policy/security.toml'])
        link = self.policy / 'linked'
        r = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(outside)], capture_output=True, text=True)
        if r.returncode:
            self.skipTest('mklink /J failed')
        self.addCleanup(os.rmdir, link)
        f = self.verify()
        self.assertEqual((f.ok, f.unreadable), (False, 'tree.reparse_point'))
        self.assertEqual(self.violations()[-1]['finding'], 'tree.reparse_point')

    def test_junction_to_an_empty_folder_is_still_a_violation(self):
        outside = Path(tempfile.mkdtemp(prefix='mtac-empty '))
        self.addCleanup(shutil.rmtree, outside, True)
        link = self.policy / 'policy' / 'hidden'
        r = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(outside)], capture_output=True, text=True)
        if r.returncode:
            self.skipTest('mklink /J failed')
        self.addCleanup(os.rmdir, link)
        self.assertEqual(self.verify().unreadable, 'tree.reparse_point')    # no file under it to trip later checks

    def test_tree_outside_its_root_or_missing_manifest(self):
        f = self.verify(root=self.paths.workspace_dir('demo'))         # not under data_dir
        self.assertEqual(f.unreadable, 'tree.outside_root')
        with self.assertRaises(ContractError) as cm:
            self.guard.verify('no-manifests', ManifestKind.SSOT, self.policy, self.base, self.r.ids())
        self.assertEqual(cm.exception.reason, 'no_approved_manifest')
        with self.assertRaises(ContractError):
            IntegrityGuard(self.r.core, self.r.store, FsTreeHasher(self.paths), tc.AGENT)

    def test_agent_cannot_forge_a_clean_report_or_a_violation(self):
        with self.assertRaises(ContractError):
            self.r.core.publish(tc.AGENT, 'security.policy_violation', 'demo', None,
                                {'kind': 'MANIFEST', 'manifest_kind': 'POLICY', 'manifest_hash': 'a' * 64,
                                 'changed': 0, 'missing': 0, 'extra': 0, 'finding': 'tree.mismatch', 'task_id': None,
                                 'attempt_id': None}, self.r.ids())


if __name__ == '__main__':
    unittest.main()
