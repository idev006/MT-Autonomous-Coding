"""P01 TP-T11-01/03/04 (offline): raw resource measurements on the current host.

  idle SECONDS      RSS/private bytes/CPU of an idle MT-CP pipe server process, sampled every 1 s
  dispatch N        N authenticated ping round trips, separate client and server processes
  startup N         N process starts to 'ready': core lab modules, and a QApplication (PySide6)
  all               idle 300 + dispatch 100 + startup 30, as one JSON document

Numbers are measurements, not target claims: AES-009 comparison is valid only on the 8 GB target
host (W2). Processes are started through the venv python.exe redirector (recorded). Lab tool.
"""
import ctypes
import ctypes.wintypes as w
import json
import os
import platform
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

PROCESS_QUERY_INFORMATION, PROCESS_VM_READ = 0x0400, 0x0010


class PMC(ctypes.Structure):
    _fields_ = [('cb', w.DWORD), ('PageFaultCount', w.DWORD), ('PeakWorkingSetSize', ctypes.c_size_t),
                ('WorkingSetSize', ctypes.c_size_t), ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPagedPoolUsage', ctypes.c_size_t), ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                ('QuotaNonPagedPoolUsage', ctypes.c_size_t), ('PagefileUsage', ctypes.c_size_t),
                ('PeakPagefileUsage', ctypes.c_size_t), ('PrivateUsage', ctypes.c_size_t)]


k32 = ctypes.WinDLL('kernel32', use_last_error=True)
psapi = ctypes.WinDLL('psapi', use_last_error=True)
k32.OpenProcess.restype = w.HANDLE
k32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
psapi.GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(PMC), w.DWORD]
k32.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4


def sample(h):
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb)
    c, e, k, u = (w.FILETIME() for _ in range(4))
    k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u))
    cpu = ((k.dwHighDateTime << 32 | k.dwLowDateTime) + (u.dwHighDateTime << 32 | u.dwLowDateTime)) / 1e7
    return pmc.WorkingSetSize, pmc.PrivateUsage, cpu


def stats(xs):
    xs = sorted(xs)
    return {'n': len(xs), 'min': xs[0], 'p50': xs[len(xs) // 2], 'p95': xs[max(0, int(round(.95 * len(xs))) - 1)],
            'max': xs[-1], 'mean': sum(xs) / len(xs)}


def start_server():
    p = subprocess.Popen([sys.executable, '-I', os.path.abspath(__file__), 'serve', str(os.getpid())],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=HERE)
    info = json.loads(p.stdout.readline())
    return p, info


def serve(parent_pid):
    from mtcp_pipe_spike import Broker, MtcpServer
    from win_pipe_spike import current_user_sid, sddl_allow
    me = current_user_sid()
    broker = Broker()
    srv = MtcpServer(broker, sddl_allow(me), instances=2, idle_s=600).start()
    sid, key = broker.issue(int(parent_pid), me, ttl_s=3600)
    print(json.dumps({'path': srv.path, 'server_pid': os.getpid(), 'sid': sid, 'key': key.hex()}), flush=True)
    sys.stdin.read()                                   # until the parent closes stdin
    srv.stop()


def idle(seconds):
    p, info = start_server()
    h = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, info['server_pid'])
    rss, priv, cpu_pct = [], [], []
    ncpu = os.cpu_count()
    try:
        time.sleep(2)                                   # settle after start
        _, _, cpu0 = sample(h)
        t0 = time.perf_counter()
        for _ in range(int(seconds)):
            time.sleep(1.0)
            r, pv, cpu = sample(h)
            t1 = time.perf_counter()
            rss.append(r / 2**20)
            priv.append(pv / 2**20)
            cpu_pct.append(100.0 * (cpu - cpu0) / ((t1 - t0) * ncpu))
            cpu0, t0 = cpu, t1
    finally:
        k32.CloseHandle(h)
        p.stdin.close()
        p.wait(15)
        p.stdout.close()
    return {'case': 'TP-T11-01', 'process': 'MT-CP pipe server (2 instances, idle)', 'interval_s': 1,
            'working_set_mb': stats(rss), 'private_mb': stats(priv),
            'cpu_pct_of_host_capacity': stats(cpu_pct), 'logical_cpus': ncpu}


def dispatch(n):
    from mtcp_pipe_spike import MtcpClient
    p, info = start_server()
    try:
        c = MtcpClient(info['path'], info['server_pid'], info['sid'], bytes.fromhex(info['key'])).connect()
        c.hello()
        for _ in range(10):                             # warm-up, excluded
            c.call('ping', {})
        lat = []
        for i in range(n):
            t0 = time.perf_counter()
            r = c.call('ping', {'i': i})
            lat.append((time.perf_counter() - t0) * 1000)
            assert r['type'] == 'reply'
        c.close()
    finally:
        p.stdin.close()
        p.wait(15)
        p.stdout.close()
    return {'case': 'TP-T11-04', 'what': 'authenticated MT-CP ping round trip, client and server in separate '
            'processes, HMAC both ways', 'warmup': 10, 'latency_ms': stats(lat)}


def startup(n):
    scripts = {
        'core_lab_modules': 'import sys; sys.path.insert(0, %r); import mtcp_pipe_spike, event_normalizer, '
                            'launch_policy, provider_policy_spike, poc; print("ready", flush=True)' % HERE,
        'qt_application': 'from PySide6.QtWidgets import QApplication; a = QApplication([]); '
                          'print("ready", flush=True)',
    }
    out = {'case': 'TP-T11-03', 'note': 'first sample is the coldest; OS file cache not flushed (warm runs)'}
    for name, code in scripts.items():
        xs = []
        for _ in range(n):
            t0 = time.perf_counter()
            p = subprocess.Popen([sys.executable, '-I', '-c', code], stdout=subprocess.PIPE, text=True)
            line = p.stdout.readline().strip()
            xs.append((time.perf_counter() - t0) * 1000)
            p.stdout.close()
            p.wait(30)
            assert line == 'ready', line
        out[name] = {'first_ms': xs[0], 'ms': stats(xs)}
    return out


def cpu_control():
    """Positive control: the same sampler must see a busy single-threaded process near 100/ncpu %."""
    p = subprocess.Popen([sys.executable, '-I', '-c', 'import os,time\nprint(os.getpid(),flush=True)\n'
                          't=time.time()\nwhile time.time()-t<4: pass'], stdout=subprocess.PIPE, text=True)
    pid = int(p.stdout.readline())
    h = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    try:
        time.sleep(0.5)
        _, _, c0 = sample(h)
        t0 = time.perf_counter()
        time.sleep(2.0)
        r, _, c1 = sample(h)
        pct = 100.0 * (c1 - c0) / ((time.perf_counter() - t0) * os.cpu_count())
    finally:
        k32.CloseHandle(h)
        p.wait(10)
        p.stdout.close()
    return {'busy_process_cpu_pct_of_host': pct, 'expected_about': 100.0 / os.cpu_count(),
            'working_set_mb': r / 2**20}


def main():
    mode = sys.argv[1]
    if mode == 'serve':
        return serve(sys.argv[2])
    env = {'host': 'W1 (not target hardware)', 'python': platform.python_version(), 'os': platform.platform(),
           'launcher': 'venv python.exe redirector'}
    if mode == 'idle':
        r = idle(int(sys.argv[2]))
    elif mode == 'dispatch':
        r = dispatch(int(sys.argv[2]))
    elif mode == 'startup':
        r = startup(int(sys.argv[2]))
    elif mode == 'control':
        r = cpu_control()
    else:
        r = {'sampler_control': cpu_control(), 'idle': idle(300), 'dispatch': dispatch(100), 'startup': startup(30)}
    print(json.dumps(dict(env, result=r), indent=1))


if __name__ == '__main__':
    main()
