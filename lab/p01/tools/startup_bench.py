"""Startup breakdown benchmark: run each target N times, interleaved, and collect the phase timestamps
printed by packaging/qt_window_app.py (ms since process creation). Lab tool.
Usage: startup_bench.py N label=cmd [label=cmd ...]   (cmd is an exe path, or 'py:<script>')
"""
import json
import os
import subprocess
import sys
import time


def pct(xs, q):
    xs = sorted(xs)
    return xs[max(0, int(round(q * len(xs))) - 1)]


def main():
    n = int(sys.argv[1])
    targets = [a.split('=', 1) for a in sys.argv[2:]]
    # optional per-target env: label@ENV=VAL=cmd is not supported; use a suffix '+ascii' on the label
    base = {k: v for k, v in os.environ.items() if k not in ('MTAC_LABEL_ASCII', 'MTAC_UI_FONT')}
    envs = {}
    for label, _ in targets:
        e = dict(base)
        if '+ascii' in label:
            e['MTAC_LABEL_ASCII'] = '1'
        if '+leelawadee' in label:
            e['MTAC_UI_FONT'] = 'Leelawadee UI'
        envs[label] = e
    rows = {label: [] for label, _ in targets}
    for i in range(n):
        for label, cmd in targets:
            argv = [sys.executable, cmd[3:]] if cmd.startswith('py:') else [cmd]
            t0 = time.perf_counter()
            p = subprocess.run(argv, capture_output=True, text=True, timeout=120, cwd=os.environ['SystemRoot'],
                               env=envs[label])
            wall = (time.perf_counter() - t0) * 1000
            line = (p.stdout.strip().splitlines() or ['{}'])[-1]
            r = json.loads(line) if line.startswith('{') else {'raw': line[:200], 'stderr': p.stderr[-300:]}
            r.update({'run': i + 1, 'exit': p.returncode, 'wall_ms': round(wall, 1)})
            rows[label].append(r)
    out = {}
    for label, rs in rows.items():
        ok = [r for r in rs if 'window_exposed' in r]
        summ = {'runs': len(rs), 'ok': len(ok), 'first_run': rs[0]}
        for k in ('script_start', 'imports_done', 'qapp_done', 'window_exposed', 'wall_ms'):
            xs = [r[k] for r in ok]
            if xs:
                summ[k] = {'p50': pct(xs, .5), 'p95': pct(xs, .95), 'max': max(xs), 'min': min(xs)}
        summ['under_3s_window'] = sum(r['window_exposed'] <= 3000 for r in ok)
        out[label] = summ
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
