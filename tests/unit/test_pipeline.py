"""WP-P06-09: the scheduler over the real effects (Engineering engine through EngineHost.execute, gateway with the
recorded-stream Codex double under the real JobObjectRunner, Git candidates, trusted verifier with scope). Reuses
the multi-task proof composition. Offline and synthetic; harness approvals are not owner approvals."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import p06_proof_rig as mp                                                              # noqa: E402
from mtac import bootstrap                                                                 # noqa: E402
from mtac.core.pipeline import gateway_reason, verdict_digest                             # noqa: E402
from mtac.core.scheduler import classify                                                   # noqa: E402
from mtac.domain.lease import FailureClass as F                                            # noqa: E402
from mtac.ports.messages import ErrorClass, ErrorInfo                                      # noqa: E402


class R:
    def __init__(self, code=None):
        self.error = ErrorInfo(code, ErrorClass.BLOCKED, 'x') if code else None


class V:
    reason = 'tests.failed'


class O:
    def __init__(self, report):
        self.observation = type('Obs', (), {'report': report})()


def report(results, control='ctl.C.test_nonce'):
    import json
    return json.dumps({'schema': 'mtac-oracle-report-v1', 'control': control, 'complete': True,
                       'results': [{'id': control, 'outcome': 'failed'}] +
                       [{'id': i, 'outcome': o} for i, o in results.items()]}).encode()


class ReasonMapping(unittest.TestCase):
    """TD-003 item 7: the real effects' reason codes land on the table's classes."""

    def test_gateway_refusals(self):
        cases = {'provider_unavailable': F.PROVIDER_UNAVAILABLE, 'provider_not_registered': F.PROVIDER_UNAVAILABLE,
                 'provider_version_changed': F.PROVIDER_UNAVAILABLE,
                 'provider_capabilities_changed': F.PROVIDER_UNAVAILABLE, 'paid_spend_denied': F.SECURITY,
                 'cancelled': F.CANCELLED}
        for refused, cls in cases.items():
            with self.subTest(refused=refused):
                self.assertIs(classify(gateway_reason(refused, R())), cls)
        self.assertIs(classify(gateway_reason(None, R('engineering.cancelled'))), F.CANCELLED)
        self.assertIs(classify(gateway_reason(None, R('engineering.invalid_request'))), F.UNCLASSIFIED)

    def test_digest_names_the_failing_tests(self):
        a = verdict_digest(V(), O(report({'m.A.test_a': 'failed', 'm.A.test_b': 'passed'})))
        b = verdict_digest(V(), O(report({'m.A.test_a': 'passed', 'm.A.test_b': 'failed'})))
        c = verdict_digest(V(), O(report({'m.A.test_b': 'passed', 'm.A.test_a': 'failed'}, control='ctl.X.t2')))
        self.assertNotEqual(a, b)                                       # different failure: not "identical"
        self.assertEqual(a, c)                                          # same failure, another nonce: identical
        self.assertEqual(verdict_digest(V(), O(None)), 'tests.failed')


class PipelineTests(unittest.TestCase):
    def proof(self, scenario):
        d = Path(tempfile.mkdtemp(prefix='mtac p06 ทดสอบ '))
        self.addCleanup(shutil.rmtree, d, True)
        p = mp.Proof(d / 'root', scenario)
        self.addCleanup(p.close)
        p.start()
        return p

    def test_restart_rebuilds_candidates_from_the_journal(self):
        p = self.proof({})
        first = p.drive(approve=False)
        self.assertEqual(first[-1][0], 'awaiting_approval')
        verifier = bootstrap.build_verification(p.platform, p.core, p.execution)
        p.sched = bootstrap.build_scheduler(p.core, p.execution, verifier, p.oracle_dir,
                                            p.platform.paths.data_dir())           # no in-memory candidates
        p.approve(first[-1][2])
        rest = p.drive()
        report = p.report(first + rest)
        self.assertEqual((report['run_state'], report['final_suite_passed']), ('COMPLETED', True))
        self.assertEqual([v['scope'] for v in report['verifications']], ['TASK'] * 3 + ['FULL'])
        self.assertTrue(report['rec01']['replay_equals_stored'])

    def test_empty_candidates_use_the_bounded_retries_then_the_task_is_held(self):
        # TD-003 item 7: EMPTY_CANDIDATE is RETRY; with max_attempts 3 the third empty attempt blocks the task.
        p = self.proof({'t-model': {'1': 'none', '2': 'none', '3': 'none'}})
        report = p.report(p.drive())
        t = report['tasks']['t-model']
        self.assertEqual((t['state'], t['attempts_used'], t['hold']), ('BLOCKED', 3, True))
        self.assertEqual(len({a['base_commit'] for a in t['attempts']}), 1)
        self.assertEqual((report['run_state'], report['stop_reason']), ('STOPPED', 'no_eligible_tasks'))
        self.assertEqual(report['verifications'], [])                                  # nothing to verify
        self.assertNotIn('candidate.created', report['event_topics'])


if __name__ == '__main__':
    unittest.main()
