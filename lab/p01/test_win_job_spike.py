"""P01 T07 Windows Job Object probes. Skipped (not passed) on non-Windows hosts."""
import os
import subprocess
import sys
import unittest

WINDOWS = os.name == 'nt'
if WINDOWS:
    from win_job_spike import FIXTURE, JobTree, Watch, read_ready


def fixture(*args):
    return [sys.executable, '-I', FIXTURE, *args]


@unittest.skipUnless(WINDOWS, 'Windows only probe')
class JobTreeTests(unittest.TestCase):
    def setUp(self):
        self.job = JobTree(kill_on_close=True)
        self.watch = None

    def tearDown(self):
        if self.watch:
            self.watch.close()
        self.job.close()

    def start_tree(self, depth=2):
        proc = self.job.spawn(fixture('tree', str(depth)), stdout=subprocess.PIPE, text=True)
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait, 10)         # runs after tearDown closed the job
        reported = read_ready(proc)
        self.watch = Watch(reported)
        return proc, reported

    def test_descendants_are_in_job_and_alive_before_stop(self):
        proc, reported = self.start_tree(depth=2)
        # depth 2 => root, sleeper, subtree root, subtree sleeper. Under a venv, proc.pid is
        # the redirector and reported[0] its base-interpreter child, so check membership.
        self.assertEqual(len(reported), 4)
        members = set(self.job.pids())
        self.assertIn(proc.pid, members)
        self.assertTrue(set(reported) <= members)
        self.assertEqual(sorted(self.watch.alive()), sorted(reported))
        self.job.terminate()

    def test_terminate_kills_whole_tree(self):
        proc, reported = self.start_tree(depth=3)
        self.assertEqual(len(reported), 6)
        self.assertEqual(len(self.watch.alive()), 6)
        elapsed = self.job.terminate(exit_code=1, deadline=10.0)
        self.assertTrue(self.watch.wait_all_exited(deadline=5.0), self.watch.alive())
        self.assertEqual(self.job.active(), 0)
        self.assertEqual(proc.wait(5), 1)
        self.assertLess(elapsed, 10.0)

    def test_closing_job_handle_kills_tree(self):
        _, reported = self.start_tree(depth=2)
        self.job.close()                       # supervisor drops its last handle
        self.assertTrue(self.watch.wait_all_exited(deadline=10.0), self.watch.alive())

    def test_breakaway_cannot_leave_supervisor_job(self):
        """Security property: no descendant leaves the supervisor's job.
        Base interpreter: CreateProcess(BREAKAWAY) is denied (winerror 5).
        venv redirector: it leaves only the redirector's nested job, so it must still be a
        member of ours and must die on our TerminateJobObject."""
        proc = self.job.spawn(fixture('breakaway'), stdout=subprocess.PIPE, text=True)
        self.addCleanup(proc.stdout.close)
        out = proc.stdout.read().split()
        proc.wait(10)
        if out[0] == 'DENIED':
            self.assertEqual(out[1], '5')                    # ERROR_ACCESS_DENIED
            return
        self.assertEqual(out[0], 'BREAKAWAY_CREATED', out)
        pid = int(out[1])
        self.watch = Watch([pid])
        try:
            self.assertIn(pid, self.job.pids(), 'child escaped the supervisor job')
            self.job.terminate()
            self.assertTrue(self.watch.wait_all_exited(deadline=5.0), 'child survived terminate')
        finally:
            if self.watch.alive():
                subprocess.run(['taskkill', '/F', '/PID', str(pid)], capture_output=True)

    def test_abrupt_supervisor_exit_kills_tree(self):
        sup = subprocess.Popen(fixture('supervise'), stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, text=True)
        self.addCleanup(sup.stdout.close)
        self.addCleanup(sup.stdin.close)
        reported = read_ready(sup)
        self.assertEqual(len(reported), 4)
        self.watch = Watch(reported)
        self.assertEqual(len(self.watch.alive()), 4)
        sup.stdin.write('go\n')
        sup.stdin.flush()
        self.assertEqual(sup.wait(10), 9)
        self.assertTrue(self.watch.wait_all_exited(deadline=10.0), self.watch.alive())


if __name__ == '__main__':
    unittest.main()
