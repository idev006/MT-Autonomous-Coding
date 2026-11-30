"""TP-T11-02 sampler controls on a synthetic job (no provider): a flooding fixture must show CPU,
memory and members; job accounting must keep counting after a member exits."""
import os
import subprocess
import sys
import time
import unittest

WINDOWS = os.name == 'nt'
if WINDOWS:
    from job_sampler import JobSampler, job_cpu_seconds
    from win_job_spike import FIXTURE, JobTree, read_ready


@unittest.skipUnless(WINDOWS, 'Windows only probe')
class JobSamplerTests(unittest.TestCase):
    def test_sampler_sees_cpu_memory_members(self):
        job = JobTree()
        self.addCleanup(job.close)
        proc = job.spawn([sys.executable, '-I', FIXTURE, 'flood'], stdout=subprocess.DEVNULL, stdin=subprocess.PIPE)
        self.addCleanup(proc.wait, 10)
        self.addCleanup(proc.stdin.close)
        s = JobSampler(job, interval=0.5).start()
        time.sleep(3.2)
        r = s.stop()
        job.terminate()
        self.assertGreaterEqual(r['samples'], 5)
        self.assertGreater(r['cpu_pct_of_host']['max'], 2.0)            # flooding child burns CPU
        self.assertGreater(r['working_set_mb']['max'], 5.0)
        self.assertGreaterEqual(r['members']['max'], 2)
        self.assertGreater(r['job_peak_committed_mb'], 1.0)
        self.assertGreater(r['job_cpu_seconds_total'], 0.5)

    def test_accounting_includes_exited_members(self):
        job = JobTree()
        self.addCleanup(job.close)
        p = job.spawn([sys.executable, '-I', '-c', 'import time\nt=time.time()\nwhile time.time()-t<1: pass'])
        p.wait(20)
        cpu, total = job_cpu_seconds(job)
        self.assertEqual(job.active(), 0)
        self.assertGreater(cpu, 0.5)                                    # still counted after exit
        self.assertGreaterEqual(total, 1)


if __name__ == '__main__':
    unittest.main()
