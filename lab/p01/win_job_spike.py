"""P01 T07 probe: Windows process-tree cancellation with a Job Object.

Disposable feasibility code, standard library only. A Job Object is lifecycle
control, NOT a sandbox: it gives no filesystem, credential or egress isolation
(T06/T09 are separate). Not production code; do not promote into src/.

Race-free assignment: the root process is created CREATE_SUSPENDED, assigned to
the job, then its threads are resumed, so no descendant can start outside it.
"""
import ctypes
import ctypes.wintypes as w
import json
import os
import subprocess
import sys
import time

if os.name != 'nt':  # pragma: no cover - import guard for non-Windows hosts
    raise ImportError('Windows only probe')

CREATE_SUSPENDED = 0x00000004
CREATE_BREAKAWAY_FROM_JOB = 0x01000000
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JobObjectBasicAccountingInformation = 1
JobObjectBasicProcessIdList = 3
JobObjectExtendedLimitInformation = 9
TH32CS_SNAPTHREAD = 0x00000004
THREAD_SUSPEND_RESUME = 0x0002
SYNCHRONIZE = 0x00100000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 0x102
INVALID_HANDLE_VALUE = w.HANDLE(-1).value


class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [('PerProcessUserTimeLimit', w.LARGE_INTEGER),
                ('PerJobUserTimeLimit', w.LARGE_INTEGER),
                ('LimitFlags', w.DWORD),
                ('MinimumWorkingSetSize', ctypes.c_size_t),
                ('MaximumWorkingSetSize', ctypes.c_size_t),
                ('ActiveProcessLimit', w.DWORD),
                ('Affinity', ctypes.c_size_t),
                ('PriorityClass', w.DWORD),
                ('SchedulingClass', w.DWORD)]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ulonglong) for n in (
        'ReadOperationCount', 'WriteOperationCount', 'OtherOperationCount',
        'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]


class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [('BasicLimitInformation', JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ('IoInfo', IO_COUNTERS),
                ('ProcessMemoryLimit', ctypes.c_size_t),
                ('JobMemoryLimit', ctypes.c_size_t),
                ('PeakProcessMemoryUsed', ctypes.c_size_t),
                ('PeakJobMemoryUsed', ctypes.c_size_t)]


class JOBOBJECT_BASIC_ACCOUNTING_INFORMATION(ctypes.Structure):
    _fields_ = [('TotalUserTime', w.LARGE_INTEGER),
                ('TotalKernelTime', w.LARGE_INTEGER),
                ('ThisPeriodTotalUserTime', w.LARGE_INTEGER),
                ('ThisPeriodTotalKernelTime', w.LARGE_INTEGER),
                ('TotalPageFaultCount', w.DWORD),
                ('TotalProcesses', w.DWORD),
                ('ActiveProcesses', w.DWORD),
                ('TotalTerminatedProcesses', w.DWORD)]


class THREADENTRY32(ctypes.Structure):
    _fields_ = [('dwSize', w.DWORD), ('cntUsage', w.DWORD),
                ('th32ThreadID', w.DWORD), ('th32OwnerProcessID', w.DWORD),
                ('tpBasePri', w.LONG), ('tpDeltaPri', w.LONG), ('dwFlags', w.DWORD)]


k32 = ctypes.WinDLL('kernel32', use_last_error=True)
_sig = {
    'CreateJobObjectW': (w.HANDLE, [w.LPVOID, w.LPCWSTR]),
    'SetInformationJobObject': (w.BOOL, [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]),
    'QueryInformationJobObject': (w.BOOL, [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, w.LPDWORD]),
    'AssignProcessToJobObject': (w.BOOL, [w.HANDLE, w.HANDLE]),
    'TerminateJobObject': (w.BOOL, [w.HANDLE, w.UINT]),
    'CloseHandle': (w.BOOL, [w.HANDLE]),
    'CreateToolhelp32Snapshot': (w.HANDLE, [w.DWORD, w.DWORD]),
    'Thread32First': (w.BOOL, [w.HANDLE, ctypes.POINTER(THREADENTRY32)]),
    'Thread32Next': (w.BOOL, [w.HANDLE, ctypes.POINTER(THREADENTRY32)]),
    'OpenThread': (w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]),
    'ResumeThread': (w.DWORD, [w.HANDLE]),
    'OpenProcess': (w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]),
    'WaitForSingleObject': (w.DWORD, [w.HANDLE, w.DWORD]),
}
for _name, (_res, _args) in _sig.items():
    _fn = getattr(k32, _name)
    _fn.restype, _fn.argtypes = _res, _args


def _check(ok, what):
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error(), what)
    return ok


def _resume_all_threads(pid):
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
    if snap in (None, INVALID_HANDLE_VALUE):
        raise ctypes.WinError(ctypes.get_last_error(), 'CreateToolhelp32Snapshot')
    resumed = 0
    try:
        entry = THREADENTRY32()
        entry.dwSize = ctypes.sizeof(THREADENTRY32)
        more = k32.Thread32First(snap, ctypes.byref(entry))
        while more:
            if entry.th32OwnerProcessID == pid:
                th = _check(k32.OpenThread(THREAD_SUSPEND_RESUME, False, entry.th32ThreadID), 'OpenThread')
                try:
                    if k32.ResumeThread(th) == 0xFFFFFFFF:
                        raise ctypes.WinError(ctypes.get_last_error(), 'ResumeThread')
                    resumed += 1
                finally:
                    k32.CloseHandle(th)
            more = k32.Thread32Next(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    if resumed == 0:
        raise RuntimeError('no thread resumed for pid %d' % pid)
    return resumed


class JobTree:
    """Owns one Job Object; every spawned root and its descendants live in it."""

    def __init__(self, kill_on_close=True):
        self.handle = _check(k32.CreateJobObjectW(None, None), 'CreateJobObjectW')
        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        if kill_on_close:
            info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        _check(k32.SetInformationJobObject(self.handle, JobObjectExtendedLimitInformation,
                                           ctypes.byref(info), ctypes.sizeof(info)),
               'SetInformationJobObject')

    def spawn(self, argv, **kwargs):
        flags = kwargs.pop('creationflags', 0) | CREATE_SUSPENDED
        proc = subprocess.Popen(argv, creationflags=flags, **kwargs)
        try:
            _check(k32.AssignProcessToJobObject(self.handle, int(proc._handle)), 'AssignProcessToJobObject')
            _resume_all_threads(proc.pid)
        except BaseException:
            proc.kill()
            raise
        return proc

    def accounting(self):
        info = JOBOBJECT_BASIC_ACCOUNTING_INFORMATION()
        _check(k32.QueryInformationJobObject(self.handle, JobObjectBasicAccountingInformation,
                                             ctypes.byref(info), ctypes.sizeof(info), None),
               'QueryInformationJobObject')
        return info

    def active(self):
        return self.accounting().ActiveProcesses

    def pids(self, capacity=256):
        class PIDLIST(ctypes.Structure):
            _fields_ = [('NumberOfAssignedProcesses', w.DWORD),
                        ('NumberOfProcessIdsInList', w.DWORD),
                        ('ProcessIdList', ctypes.c_size_t * capacity)]
        lst = PIDLIST()
        _check(k32.QueryInformationJobObject(self.handle, JobObjectBasicProcessIdList,
                                             ctypes.byref(lst), ctypes.sizeof(lst), None),
               'QueryInformationJobObject(pids)')
        return [int(lst.ProcessIdList[i]) for i in range(lst.NumberOfProcessIdsInList)]

    def terminate(self, exit_code=1, deadline=10.0):
        """Terminate the whole tree; return elapsed seconds until zero active processes."""
        start = time.monotonic()
        _check(k32.TerminateJobObject(self.handle, exit_code), 'TerminateJobObject')
        while self.active():
            if time.monotonic() - start > deadline:
                raise TimeoutError('job still has %d active processes' % self.active())
            time.sleep(0.005)
        return time.monotonic() - start

    def close(self):
        if self.handle:
            k32.CloseHandle(self.handle)
            self.handle = None


class Watch:
    """Independent observer: holds process handles opened while the PIDs are alive,
    so PID reuse after exit cannot produce a false 'still running' or 'exited'."""

    def __init__(self, pids, tolerate_gone=False):
        """tolerate_gone: a PID that already exited between listing and OpenProcess
        (ERROR_INVALID_PARAMETER) is recorded in .gone instead of raising."""
        self.handles, self.gone = {}, []
        for pid in pids:
            h = k32.OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not h:
                err = ctypes.get_last_error()
                if tolerate_gone and err == 87:
                    self.gone.append(pid)
                    continue
                raise ctypes.WinError(err, 'OpenProcess %d' % pid)
            self.handles[pid] = h

    def alive(self):
        return [pid for pid, h in self.handles.items() if k32.WaitForSingleObject(h, 0) == WAIT_TIMEOUT]

    def wait_all_exited(self, deadline=10.0):
        start = time.monotonic()
        while self.alive():
            if time.monotonic() - start > deadline:
                return False
            time.sleep(0.005)
        return True

    def close(self):
        for h in self.handles.values():
            k32.CloseHandle(h)
        self.handles.clear()


FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'win_tree_fixture.py')


def read_ready(proc, timeout=20.0):
    """Read 'PID n' lines until READY. Returns reported PIDs."""
    pids, start = [], time.monotonic()
    for line in proc.stdout:
        line = line.strip()
        if line.startswith('PID '):
            pids.append(int(line[4:]))
        elif line == 'READY':
            return pids
        if time.monotonic() - start > timeout:
            break
    raise RuntimeError('fixture did not report READY')


def measure(trials=20, depth=2):
    """Cancellation latency samples for the P01 decision packet (raw numbers, not a target claim)."""
    samples = []
    for _ in range(trials):
        job = JobTree()
        proc = job.spawn([sys.executable, '-I', FIXTURE, 'tree', str(depth)],
                         stdout=subprocess.PIPE, text=True)
        reported = read_ready(proc)
        watch = Watch(reported)
        try:
            elapsed = job.terminate()
            exited = watch.wait_all_exited()
            samples.append({'processes': len(reported),
                            'terminate_to_zero_active_s': round(elapsed, 6), 'all_exited': exited})
        finally:
            watch.close()
            job.close()
            proc.wait(5)
    lat = sorted(s['terminate_to_zero_active_s'] for s in samples)
    p95 = lat[max(0, int(round(0.95 * len(lat))) - 1)]
    return {'trials': trials, 'depth': depth, 'all_exited': all(s['all_exited'] for s in samples),
            'processes_per_tree': sorted({s['processes'] for s in samples}),
            'min_s': lat[0], 'p50_s': lat[len(lat) // 2], 'p95_s': p95, 'max_s': lat[-1]}


if __name__ == '__main__':
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    print(json.dumps(measure(n), indent=2))
