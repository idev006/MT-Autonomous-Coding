"""WP-P06-09: the scheduler over the real effects (Engineering engine through EngineHost.execute, gateway with the
recorded-stream Codex double under the real JobObjectRunner, Git candidates, trusted verifier with scope). Reuses
the multi-task proof composition. Offline and synthetic; harness approvals are not owner approvals."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'lab' / 'p06'))

import multi_task_proof as mp                                                              # noqa: E402
from mtac import bootstrap                                                                 # noqa: E402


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
