"""TP-T07-03: cancellation latency distribution for the ADR deadline (raw numbers, not a target claim).

For each fixture mode, N trials: spawn under a JobTree, wait for READY, open an independent Watch,
terminate, and record terminate->zero-active and terminate->all-observed-exited latencies.
Usage: .venv\\Scripts\\python.exe lab/p01/tools/bench_cancel.py [N] > out.json
"""
import json
import os
import platform
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from win_job_spike import FIXTURE, JobTree, Watch, read_ready  # noqa: E402


def pct(xs, q):
    xs = sorted(xs)
    return xs[max(0, int(round(q * len(xs))) - 1)]


def trial(mode, arg=None):
    job = JobTree()
    argv = [sys.executable, '-I', FIXTURE, mode] + ([arg] if arg else [])
    proc = job.spawn(argv, stdout=subprocess.PIPE, stdin=subprocess.PIPE, text=True)
    try:
        pids = [proc.pid] + read_ready(proc)
        watch = Watch(pids, tolerate_gone=True)
        t0 = time.perf_counter()
        zero = job.terminate(deadline=10)
        exited = watch.wait_all_exited(10)
        observed = time.perf_counter() - t0
        watch.close()
        return {'processes': len(pids), 'zero_active_s': zero, 'observed_exit_s': observed, 'all_exited': exited}
    finally:
        job.close()
        for s in (proc.stdout, proc.stdin):
            try:
                s.close()
            except OSError:
                pass
        proc.wait(10)


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    out = {'case': 'TP-T07-03', 'host': 'W1 (not target hardware)', 'trials_per_mode': n,
           'python': platform.python_version(), 'os': platform.platform(), 'modes': {}}
    for mode, arg in (('tree', '2'), ('hang', None), ('flood', None)):
        rows = [trial(mode, arg) for _ in range(n)]
        z = [r['zero_active_s'] for r in rows]
        o = [r['observed_exit_s'] for r in rows]
        out['modes'][mode] = {
            'all_exited_every_trial': all(r['all_exited'] for r in rows),
            'processes_per_tree': sorted({r['processes'] for r in rows}),
            'zero_active_s': {'min': min(z), 'p50': pct(z, .5), 'p95': pct(z, .95), 'max': max(z)},
            'observed_exit_s': {'min': min(o), 'p50': pct(o, .5), 'p95': pct(o, .95), 'max': max(o)},
            'raw_observed_exit_s': [round(x, 6) for x in o]}
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
