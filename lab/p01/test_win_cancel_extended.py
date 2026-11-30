"""P01 T07 extended cancellation probes (TP-T07-02, -04, -05), Windows Job Object, no Codex.

Oracles are OS-side: job accounting, process handles held by an independent Watch, and bytes
actually received on the supervisor's own pipe. Fixture processes are synthetic and benign.
"""
import msvcrt
import os
import subprocess
import sys
import threading
import time
import unittest

WINDOWS = os.name == 'nt'
if WINDOWS:
    from poc import TransientBuffer
    from win_job_spike import FIXTURE, JobTree, Watch, read_ready

DEADLINE_S = 2.0     # probe bound only; the ADR deadline comes from the measured distribution


@unittest.skipUnless(WINDOWS, 'Windows only probe')
class ExtendedCancelTests(unittest.TestCase):
    def spawn(self, job, mode, **kw):
        proc = job.spawn([sys.executable, '-I', FIXTURE, mode], stdout=subprocess.PIPE, text=True, **kw)
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait, 10)
        return proc

    def test_hung_parent_and_child_terminated(self):                   # ADV-20, 3 repetitions
        for _ in range(3):
            job = JobTree()
            self.addCleanup(job.close)
            proc = self.spawn(job, 'hang', stdin=subprocess.PIPE)
            self.addCleanup(proc.stdin.close)
            pids = [proc.pid] + read_ready(proc)
            self.assertEqual(len(pids), 3)                              # root, reported PID line, sleeper
            watch = Watch(pids)
            self.addCleanup(watch.close)
            time.sleep(0.3)
            self.assertEqual(sorted(watch.alive()), sorted(pids))       # control: really hung, all alive
            elapsed = job.terminate(deadline=DEADLINE_S)
            self.assertTrue(watch.wait_all_exited(DEADLINE_S))
            self.assertLess(elapsed, DEADLINE_S)

    def test_emergency_stop_during_telemetry_flood(self):              # COM-014 / ADV-30 (offline)
        job = JobTree()
        self.addCleanup(job.close)
        proc = self.spawn(job, 'flood')
        pids = [proc.pid] + read_ready(proc)
        watch = Watch(pids)
        self.addCleanup(watch.close)
        buf, seen, stop_req, done = TransientBuffer(count=256, budget=64 * 1024), [0], threading.Event(), {}

        def drain():                                                    # telemetry lane, bounded
            for line in proc.stdout:
                buf.push(line.encode())
                seen[0] += 1

        def control():                                                  # separate control lane
            stop_req.wait()
            t0 = time.perf_counter()
            job.terminate(deadline=DEADLINE_S)
            done['all_exited'] = watch.wait_all_exited(DEADLINE_S)
            done['latency_s'] = time.perf_counter() - t0
        threading.Thread(target=drain, daemon=True).start()
        ctl = threading.Thread(target=control)
        ctl.start()
        time.sleep(1.0)
        flood_before = seen[0]
        stop_req.set()
        ctl.join(10)
        self.assertGreater(flood_before, 1000, 'flood control: fixture really flooded')
        self.assertTrue(done['all_exited'])
        self.assertLess(done['latency_s'], DEADLINE_S, done)
        self.assertLessEqual(buf.size, 64 * 1024)                       # bounded memory under flood
        self.assertGreater(buf.dropped, 0)                              # transient events were shed
        self.assertEqual(job.active(), 0)

    def test_supervisor_handles_not_inherited_by_job_children(self):   # TP-T07-05
        def attempt(close_fds):
            r, wfd = os.pipe()
            os.set_inheritable(wfd, True)                               # worst case: marked inheritable
            handle = msvcrt.get_osfhandle(wfd)
            job = JobTree()
            try:
                p = job.spawn([sys.executable, '-I', FIXTURE, 'writehandle', str(handle)],
                              stdout=subprocess.PIPE, text=True, close_fds=close_fds)
                os.close(wfd)                                           # only an inheritor still holds it
                report = p.stdout.read().strip()
                p.stdout.close()
                p.wait(10)
                with os.fdopen(r, 'rb') as rf:
                    received = rf.read()                                # EOF once no holder remains
                return report, received
            finally:
                job.close()
        report, received = attempt(close_fds=False)                     # positive control
        self.assertEqual((report, received), ('WROTE', b'X'))
        report, received = attempt(close_fds=True)                      # the launcher's setting
        self.assertEqual(received, b'', report)          # oracle: nothing reached the supervisor's pipe


if __name__ == '__main__':
    unittest.main()
