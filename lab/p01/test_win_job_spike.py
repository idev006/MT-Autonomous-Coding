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
        # depth 2 => root, sleeper, subtree root, subtree sleeper
        self.assertEqual(len(reported), 4)
        self.assertEqual(reported[0], proc.pid)
        self.assertTrue(set(reported) <= set(self.job.pids()))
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

    def test_breakaway_is_denied(self):
        proc = self.job.spawn(fixture('breakaway'), stdout=subprocess.PIPE, text=True)
        self.addCleanup(proc.stdout.close)
        out = proc.stdout.read()
        proc.wait(10)
        if out.startswith('ESCAPED'):
            subprocess.run(['taskkill', '/F', '/PID', out.split()[1]], capture_output=True)
        self.assertTrue(out.startswith('DENIED 5'), out)   # ERROR_ACCESS_DENIED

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
