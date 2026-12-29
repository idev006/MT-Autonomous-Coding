"""WP-P07-06: runtime seal check points (TD-017 rev 2 item 3 + R1, R3, R10; SEC-T11). Synthetic, offline.

Oracles: the verifier checks the seal before staging (finding: INVALID `runtime.unsealed`/`runtime.modified`, nothing
staged or run) and after the collector (finding: INVALID `runtime.modified_during_run`); the scheduler classifies the
first as SECURITY (task BLOCKED with hold, RUNTIME violation, run stopped) and the second as INTEGRITY (QUARANTINED);
the run-start preflight stops the run with a run-level RUNTIME violation in the same commit; the manifest records the
seal hash; the product composition wires the real checker and only an explicit R3 seam turns it off.
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mtac import bootstrap                                                              # noqa: E402
from mtac.domain.task import TaskState as T                                             # noqa: E402
from mtac.domain.seal import SealCheck                                                  # noqa: E402
from mtac.infrastructure.runtime_seal import (UNSEALED_FOR_TESTS, PassingSealChecker,  # noqa: E402
                                              RuntimeSealChecker)
from mtac.platform.paths import Roots                                                   # noqa: E402
import test_core as tc                                                                  # noqa: E402
import test_scheduler as ts                                                             # noqa: E402
import test_verification as tv                                                          # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


class FakeSeal:
    def __init__(self, *results):
        self.results, self.calls = list(results), 0

    def check(self):
        self.calls += 1
        return self.results.pop(0) if self.results else SealCheck(None)

    def seal_hash(self):
        return 'b' * 64


class VerifierSeal(unittest.TestCase):
    def setUp(self):
        self.pv = tv.ProtectedVerificationTests('setUp')
        self.pv.setUp()
        self.addCleanup(self.pv.doCleanups)

    def test_finding_before_staging_runs_nothing(self):
        for reason in ('runtime.unsealed', 'runtime.modified'):
            with self.subTest(reason=reason):
                _, cand = self.pv.candidate({'booking.py': tv.GOOD})
                self.pv.verifier._seal = seal = FakeSeal(SealCheck(reason, changed=1))
                before = len(self.pv.events('test.started'))
                out = self.pv.verify(cand)
                self.assertEqual((out.verdict.status.value, out.verdict.reason), ('INVALID', reason))
                self.assertEqual((seal.calls, len(self.pv.events('test.started'))), (1, before))
                self.assertIsNone(out.observation)

    def test_finding_after_the_collector_is_integrity(self):
        _, cand = self.pv.candidate({'booking.py': tv.GOOD})
        self.pv.verifier._seal = seal = FakeSeal(SealCheck(None), SealCheck('runtime.modified', extra=1))
        out = self.pv.verify(cand)
        self.assertEqual((out.verdict.status.value, out.verdict.reason), ('INVALID', 'runtime.modified_during_run'))
        self.assertEqual(seal.calls, 2)
        self.assertIsNotNone(out.observation)                                    # the collector did run

    def test_intact_seal_is_checked_twice_and_passes(self):
        _, cand = self.pv.candidate({'booking.py': tv.GOOD})
        self.pv.verifier._seal = seal = FakeSeal()
        self.assertEqual(self.pv.verify(cand).verdict.status.value, 'PASSED')
        self.assertEqual(seal.calls, 2)


class SchedulerSeal(unittest.TestCase):
    def violations(self, rig):
        return [e for e in rig.events() if e.topic == 'security.policy_violation']

    def test_run_start_finding_stops_the_run_with_a_runtime_violation(self):
        rig = ts.Rig(self)
        rig.materialize()
        rig.sched._seal = FakeSeal(SealCheck('runtime.unsealed'))
        res = rig.step()
        self.assertEqual((res.kind, res.detail), ('stopped', 'runtime_unsealed'))
        self.assertEqual(rig.run().state.value, 'STOPPED')
        (v,) = self.violations(rig)
        self.assertEqual((v.schema_version, v.payload['kind'], v.payload['finding'], v.payload['task_id']),
                         (3, 'RUNTIME', 'runtime.unsealed', None))
        stopped = [e for e in rig.events() if e.topic == 'run.stopped'][0]
        self.assertEqual(stopped.sequence, v.sequence + 1)                     # one commit, in order
        self.assertEqual(rig.fx.calls, [])                                       # no attempt ran

    def test_verifier_finding_before_staging_is_security(self):
        rig = ts.Rig(self)
        rig.materialize()
        rig.fx.verdict[('t-model', 1)] = ('INVALID', 'runtime.modified')
        res = rig.drive()
        self.assertEqual(res[-1].kind, 'stopped')
        t = rig.tasks()['t-model']
        self.assertEqual((t.state, t.hold), (T.BLOCKED, True))
        self.assertEqual([(e.payload['kind'], e.payload['finding']) for e in self.violations(rig)],
                         [('RUNTIME', 'runtime.modified')])

    def test_verifier_finding_after_the_collector_quarantines(self):
        rig = ts.Rig(self)
        rig.materialize()
        rig.fx.verdict[('t-model', 1)] = ('INVALID', 'runtime.modified_during_run')
        rig.drive()
        self.assertEqual(rig.tasks()['t-model'].state, T.QUARANTINED)

    def test_classification_table(self):
        from mtac.core.scheduler import classify
        from mtac.domain.lease import FailureClass as F
        self.assertEqual([classify(r) for r in ('runtime.unsealed', 'runtime.modified',
                                                'runtime.modified_during_run')],
                         [F.SECURITY, F.SECURITY, F.INTEGRITY])


class ManifestSealHash(tc.RigFactory, unittest.TestCase):
    def test_the_manifest_records_the_seal_hash(self):
        r = self.make_rig()
        r.governor._seal_hash = lambda: 'b' * 64
        run_id = r.start().result['run_id']
        r.approve(run_id)
        r.verified(run_id)
        self.assertTrue(r.governor.decide_gate('demo', run_id, tc.SHA_A, tc.P1, r.ids())[0])
        with r.store.read() as rd:
            (_, canon), = rd.evidence_manifests('demo', run_id)
        self.assertEqual(canon['runtime_seal_sha256'], 'b' * 64)


class Composition(unittest.TestCase):                                            # TD-017 item 3, R3
    def platform(self):
        base = Path(tempfile.mkdtemp(prefix='mtac seal comp '))
        self.addCleanup(shutil.rmtree, base, True)
        roots = Roots(app_dir=ROOT / 'src' / 'mtac', config_dir=base / 'config', data_dir=base / 'data',
                      cache_dir=base / 'cache', logs_dir=base / 'logs', temp_dir=base / 'tmp',
                      workspace_root=base / 'ws')
        return bootstrap.build_platform(roots)

    def build(self, **kw):
        core = bootstrap.build_core(self.platform(), owner_sid='S-1-5-21-1-2-3-1001', **kw)
        self.addCleanup(core.close)
        return core

    def test_product_composition_wires_the_real_checker(self):
        core = self.build()
        self.assertIsInstance(core.seal, RuntimeSealChecker)
        self.assertEqual(core.seal.check().reason, 'runtime.unsealed')         # no seal written: fail closed
        ex = SimpleNamespace(candidates=object(), runner=None, gateway=None)
        verifier = bootstrap.build_verification(self.platform(), core, ex)
        self.assertIs(verifier._seal, core.seal)

    def test_only_the_explicit_seam_turns_it_off(self):
        self.assertIsInstance(self.build(runtime_seal=UNSEALED_FOR_TESTS).seal, PassingSealChecker)



class SealCommand(unittest.TestCase):                                            # `mtac runtime seal`
    def platform(self):
        base = Path(tempfile.mkdtemp(prefix='mtac seal cmd '))
        self.addCleanup(shutil.rmtree, base, True)
        trusted = base / 'trusted'
        roots = Roots(app_dir=ROOT / 'src' / 'mtac', config_dir=trusted / 'config', data_dir=trusted / 'data',
                      cache_dir=trusted / 'cache', logs_dir=trusted / 'logs', temp_dir=trusted / 'tmp',
                      workspace_root=base / 'ws', trusted_root=trusted)
        return bootstrap.build_platform(roots)

    def test_owner_seals_and_another_account_is_refused(self):
        from mtac.ports.messages import ContractError
        platform = self.platform()
        with self.assertRaises(ContractError) as cm:
            bootstrap.build_core(platform, owner_sid='S-1-5-21-1-2-3-1001').close()   # someone else owns it
            bootstrap.runtime_seal_command(platform, sid='S-1-5-21-9-9-9-1001')
        self.assertEqual(cm.exception.reason, 'auth_denied')
        seal_hash, files = bootstrap.runtime_seal_command(platform, sid='S-1-5-21-1-2-3-1001')
        checker = RuntimeSealChecker(platform.paths.trusted_root())
        self.assertEqual((checker.seal_hash(), files > 1000), (seal_hash, True))

    def test_cli_mapping(self):
        import io
        import json
        from mtac.ports.messages import ContractError
        from mtac.shells import cli

        def run(sealer):
            out = io.StringIO()
            code = cli.main(['runtime', 'seal'], lambda: None, out, runtime_sealer=sealer)
            return code, json.loads(out.getvalue())

        self.assertEqual(run(lambda: ('a' * 64, 7)), (0, {'status': 'SUCCEEDED', 'seal_sha256': 'a' * 64, 'files': 7,
                                                          'note': 'Record this hash outside MTAC (e.g. with the '
                                                                  'install receipt).'}))

        def denied():
            raise ContractError('auth_denied', 'caller')
        self.assertEqual(run(denied)[1]['error']['code'], 'auth.denied')
        self.assertEqual(run(None)[1]['error']['code'], 'cli.seal_unavailable')


if __name__ == '__main__':
    unittest.main()
