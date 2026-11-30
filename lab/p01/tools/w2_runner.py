"""P01 W2 (8 GB target host) runner, executed by run_w2.ps1 inside the offline bundle's venv.

Records: system facts (RAM, CPU, OS, antivirus product names, whether Python exists on the host
PATH), the offline lab suite + 4 spec suites (Codex hidden), TP-T07-03 cancel latency (30/mode),
TP-T11-01/03/04 resource probe, and the frozen Qt smoke app x5 with a minimal environment.
User name, profile path and computer name are replaced before anything is written. Lab tool.
"""
import argparse
import ctypes
import ctypes.wintypes as w
import datetime
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

KEEP = re.compile(r'( \.\.\. |^FAIL:|^ERROR:|^AssertionError|^Ran |^OK|^FAILED)')


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [('dwLength', w.DWORD), ('dwMemoryLoad', w.DWORD), ('ullTotalPhys', ctypes.c_ulonglong),
                ('ullAvailPhys', ctypes.c_ulonglong), ('ullTotalPageFile', ctypes.c_ulonglong),
                ('ullAvailPageFile', ctypes.c_ulonglong), ('ullTotalVirtual', ctypes.c_ulonglong),
                ('ullAvailVirtual', ctypes.c_ulonglong), ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]


def mem():
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return {'total_mb': m.ullTotalPhys // 2**20, 'avail_mb': m.ullAvailPhys // 2**20, 'load_pct': m.dwMemoryLoad}


def redact(text):
    for k in ('USERPROFILE', 'USERNAME', 'COMPUTERNAME', 'USERDOMAIN'):
        v = os.environ.get(k)
        if v and len(v) > 2:
            text = text.replace(v, '<%s>' % k).replace(v.replace('\\', '\\\\'), '<%s>' % k)
    return text


def ps(cmd):
    return subprocess.run(['powershell', '-NoProfile', '-Command', cmd], capture_output=True, text=True,
                          timeout=120).stdout.strip()


def sysinfo():
    orig_path = os.environ.get('W2_ORIG_PATH', '')
    found = {}
    for exe in ('python', 'python3', 'py'):
        hit = shutil.which(exe, path=orig_path)
        found[exe] = bool(hit) and 'WindowsApps' not in (hit or '')
    return {
        'utc': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'platform': platform.platform(), 'machine': platform.machine(), 'python_bundle': platform.python_version(),
        'os': ps("(Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber,"
                 "OSArchitecture | ConvertTo-Json -Compress)"),
        'cpu': ps("(Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors "
                  "| ConvertTo-Json -Compress)"),
        'memory_at_start': mem(),
        'antivirus': ps("(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct "
                        "-ErrorAction SilentlyContinue | Select-Object -ExpandProperty displayName) -join ', '"),
        'host_python_on_path': found,
        'disk_free_gb': round(shutil.disk_usage(os.getcwd()).free / 2**30, 1),
    }


def run(label, argv, cwd, env):
    t0 = time.perf_counter()
    p = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace',
                       timeout=3600)
    text = p.stdout + '\n' + p.stderr
    ran = re.findall(r'^Ran (\d+) tests?', text, re.M)
    skipped = re.findall(r'skipped=(\d+)', text)
    return {'label': label, 'exit': p.returncode, 'ran': int(ran[-1]) if ran else None,
            'skipped': int(skipped[-1]) if skipped else 0, 'seconds': round(time.perf_counter() - t0, 1),
            'kept_lines': [l for l in text.splitlines() if KEEP.search(l)][-60:], 'stdout': p.stdout}


def frozen_runs(exe, n):
    keep = ('SystemRoot', 'SystemDrive', 'windir', 'ComSpec', 'PATHEXT', 'TEMP', 'TMP', 'USERPROFILE', 'APPDATA',
            'LOCALAPPDATA', 'USERNAME', 'OS', 'NUMBER_OF_PROCESSORS', 'PROCESSOR_ARCHITECTURE')
    env = {k: v for k, v in os.environ.items() if k.upper() in {x.upper() for x in keep}}
    env['PATH'] = os.path.join(os.environ['SystemRoot'], 'System32')
    rows = []
    for _ in range(n):
        t0 = time.perf_counter()
        p = subprocess.run([exe], env=env, cwd=os.environ['SystemRoot'], capture_output=True, text=True, timeout=180)
        line = (p.stdout.strip().splitlines() or ['{}'])[-1]
        r = json.loads(line) if line.startswith('{') else {'raw': line[:200]}
        r.update({'exit': p.returncode, 'wall_ms': round((time.perf_counter() - t0) * 1000, 1)})
        rows.append(r)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--frozen', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    src, out = Path(a.src), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    env = dict(os.environ, MTAC_CODEX_EXE=str(src / 'no-codex-on-w2'), PYTHONDONTWRITEBYTECODE='1')
    result = {'runner': 'lab/p01/tools/w2_runner.py', 'sysinfo': sysinfo(), 'steps': []}
    lab = src / 'lab' / 'p01'
    result['steps'].append(run('lab offline suite', [py, '-m', 'unittest', 'discover', '-s', str(lab), '-v'], src, env))
    for t in ('validate.py', 'test_persistence.py', 'test_studio_policy.py', 'test_engine_boundaries.py'):
        result['steps'].append(run('specs/' + t, [py, t] + (['-v'] if t != 'validate.py' else []),
                                   src / 'specs' / 'v060', env))
    bench = run('bench_cancel 30', [py, str(lab / 'tools' / 'bench_cancel.py'), '30'], src, env)
    result['cancel_latency'] = json.loads(bench['stdout']) if bench['exit'] == 0 else {'error': bench['kept_lines']}
    res = run('resource_probe all', [py, str(lab / 'tools' / 'resource_probe.py'), 'all'], src, env)
    result['resources'] = json.loads(res['stdout']) if res['exit'] == 0 else {'error': res['stdout'][-2000:]}
    result['memory_after_resources'] = mem()
    result['frozen_smoke'] = frozen_runs(a.frozen, 5)
    result['memory_at_end'] = mem()
    for s in result['steps']:
        s.pop('stdout', None)
    bench.pop('stdout', None)
    srcs = sorted(lab.rglob('*.py')) + sorted((src / 'specs' / 'v060').glob('*.py'))
    result['source_sha256'] = {f.relative_to(src).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
                               for f in srcs if '__pycache__' not in f.parts}
    text = redact(json.dumps(result, indent=1, default=str))
    (out / 'w2_results.json').write_text(text, encoding='utf-8')
    print('W2 results written:', out / 'w2_results.json')
    print('suite exits:', [(s['label'], s['exit'], s['ran'], s['skipped']) for s in result['steps']])


if __name__ == '__main__':
    main()
