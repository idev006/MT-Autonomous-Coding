"""JobObjectRunner: ProcessRunnerPort on a Windows Job Object (blueprint §8; MAC-007 EXEC-01; ADR-027).

Re-implemented (not promoted) from the P01 T07 spike, whose design was verified on the target host:
- the root process is created CREATE_SUSPENDED, assigned to a fresh Job Object and only then resumed, so no
  descendant can start outside the job; the job has KILL_ON_JOB_CLOSE and no breakaway permission;
- no shell, stdin closed, the environment is exactly what the caller passes (no inheritance), output is read
  line by line on reader threads (UTF-8, invalid bytes replaced) and bounded per line;
- `terminate()` kills the whole job and returns True only once the job reports zero active processes.
A Job Object is lifecycle control, NOT a sandbox: filesystem, credential and egress isolation are ADR-007's job.
"""
import ctypes
import ctypes.wintypes as w
import os
import queue
import subprocess
import threading
import time

CREATE_SUSPENDED = 0x00000004
CREATE_NO_WINDOW = 0x08000000
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JobObjectBasicAccountingInformation = 1
JobObjectExtendedLimitInformation = 9
TH32CS_SNAPTHREAD = 0x00000004
THREAD_SUSPEND_RESUME = 0x0002
INVALID_HANDLE_VALUE = w.HANDLE(-1).value
MAX_LINE = 64 * 1024


class _BasicLimit(ctypes.Structure):
    _fields_ = [('PerProcessUserTimeLimit', w.LARGE_INTEGER), ('PerJobUserTimeLimit', w.LARGE_INTEGER),
                ('LimitFlags', w.DWORD), ('MinimumWorkingSetSize', ctypes.c_size_t),
                ('MaximumWorkingSetSize', ctypes.c_size_t), ('ActiveProcessLimit', w.DWORD),
                ('Affinity', ctypes.c_size_t), ('PriorityClass', w.DWORD), ('SchedulingClass', w.DWORD)]


class _IoCounters(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ulonglong) for n in ('ReadOperationCount', 'WriteOperationCount',
                                                  'OtherOperationCount', 'ReadTransferCount',
                                                  'WriteTransferCount', 'OtherTransferCount')]


class _ExtendedLimit(ctypes.Structure):
    _fields_ = [('BasicLimitInformation', _BasicLimit), ('IoInfo', _IoCounters),
                ('ProcessMemoryLimit', ctypes.c_size_t), ('JobMemoryLimit', ctypes.c_size_t),
                ('PeakProcessMemoryUsed', ctypes.c_size_t), ('PeakJobMemoryUsed', ctypes.c_size_t)]


class _Accounting(ctypes.Structure):
    _fields_ = [('TotalUserTime', w.LARGE_INTEGER), ('TotalKernelTime', w.LARGE_INTEGER),
                ('ThisPeriodTotalUserTime', w.LARGE_INTEGER), ('ThisPeriodTotalKernelTime', w.LARGE_INTEGER),
                ('TotalPageFaultCount', w.DWORD), ('TotalProcesses', w.DWORD), ('ActiveProcesses', w.DWORD),
                ('TotalTerminatedProcesses', w.DWORD)]


class _ThreadEntry(ctypes.Structure):
    _fields_ = [('dwSize', w.DWORD), ('cntUsage', w.DWORD), ('th32ThreadID', w.DWORD),
                ('th32OwnerProcessID', w.DWORD), ('tpBasePri', w.LONG), ('tpDeltaPri', w.LONG), ('dwFlags', w.DWORD)]


_k32 = ctypes.WinDLL('kernel32', use_last_error=True)
for _n, (_r, _a) in {
        'CreateJobObjectW': (w.HANDLE, [w.LPVOID, w.LPCWSTR]),
        'SetInformationJobObject': (w.BOOL, [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]),
        'QueryInformationJobObject': (w.BOOL, [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, w.LPDWORD]),
        'AssignProcessToJobObject': (w.BOOL, [w.HANDLE, w.HANDLE]),
        'TerminateJobObject': (w.BOOL, [w.HANDLE, w.UINT]),
        'CloseHandle': (w.BOOL, [w.HANDLE]),
        'CreateToolhelp32Snapshot': (w.HANDLE, [w.DWORD, w.DWORD]),
        'Thread32First': (w.BOOL, [w.HANDLE, ctypes.POINTER(_ThreadEntry)]),
        'Thread32Next': (w.BOOL, [w.HANDLE, ctypes.POINTER(_ThreadEntry)]),
        'OpenThread': (w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]),
        'ResumeThread': (w.DWORD, [w.HANDLE])}.items():
    getattr(_k32, _n).restype, getattr(_k32, _n).argtypes = _r, _a


def _ok(result, what):
    if not result:
        raise ctypes.WinError(ctypes.get_last_error(), what)
    return result


def _resume_threads(pid):
    snap = _k32.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
    if snap in (None, INVALID_HANDLE_VALUE):
        raise ctypes.WinError(ctypes.get_last_error(), 'CreateToolhelp32Snapshot')
    resumed = 0
    try:
        e = _ThreadEntry()
        e.dwSize = ctypes.sizeof(_ThreadEntry)
        more = _k32.Thread32First(snap, ctypes.byref(e))
        while more:
            if e.th32OwnerProcessID == pid:
                th = _ok(_k32.OpenThread(THREAD_SUSPEND_RESUME, False, e.th32ThreadID), 'OpenThread')
                try:
                    if _k32.ResumeThread(th) == 0xFFFFFFFF:
                        raise ctypes.WinError(ctypes.get_last_error(), 'ResumeThread')
                    resumed += 1
                finally:
                    _k32.CloseHandle(th)
            more = _k32.Thread32Next(snap, ctypes.byref(e))
    finally:
        _k32.CloseHandle(snap)
    if not resumed:
        raise RuntimeError('no thread resumed')
    return resumed


class JobHandle:
    def __init__(self, job, proc):
        self._job, self.proc, self._q, self._open = job, proc, queue.Queue(), 2
        self.pid = proc.pid
        for stream, name in ((proc.stdout, 'stdout'), (proc.stderr, 'stderr')):
            threading.Thread(target=self._reader, args=(stream, name), daemon=True).start()

    def _reader(self, stream, name):
        try:
            while True:
                raw = stream.readline(MAX_LINE)
                if not raw:
                    break
                self._q.put((name, raw.decode('utf-8', 'replace').rstrip('\r\n')))
        except (OSError, ValueError):
            pass
        finally:
            self._q.put(('_closed', name))

    def read(self, timeout_s):
        deadline = time.monotonic() + timeout_s
        while True:
            if self._open == 0:
                return ('eof', None)
            try:
                item = self._q.get(timeout=max(0.0, deadline - time.monotonic()))
            except queue.Empty:
                return None
            if item[0] == '_closed':
                self._open -= 1
                continue
            return item

    def active(self):
        if not self._job:
            return 0
        info = _Accounting()
        _ok(_k32.QueryInformationJobObject(self._job, JobObjectBasicAccountingInformation, ctypes.byref(info),
                                           ctypes.sizeof(info), None), 'QueryInformationJobObject')
        return info.ActiveProcesses

    def terminate(self, deadline_s=10.0):
        if self._job:
            _k32.TerminateJobObject(self._job, 1)
        end = time.monotonic() + deadline_s
        while self.active():
            if time.monotonic() > end:
                return False
            time.sleep(0.005)
        return True

    def wait(self, timeout_s):
        try:
            return self.proc.wait(timeout_s)
        except subprocess.TimeoutExpired:
            return None

    def close(self):
        """Closing the job kills anything still in it (KILL_ON_JOB_CLOSE); the root is then reaped."""
        if self._job:
            _k32.CloseHandle(self._job)
            self._job = None
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            pass
        for s in (self.proc.stdout, self.proc.stderr):
            try:
                s.close()
            except OSError:
                pass


class JobObjectRunner:
    """ProcessRunnerPort. One Job Object per started process tree."""

    def start(self, argv, env, cwd):
        if not isinstance(argv, (list, tuple)) or not argv or not all(isinstance(a, str) for a in argv):
            raise ValueError('argv must be a non-empty list of strings')
        if not isinstance(env, dict):
            raise ValueError('env must be given explicitly (no inheritance)')
        if os.path.splitext(argv[0])[1].lower() in ('.cmd', '.bat'):
            # Windows runs these through cmd.exe, which re-parses the arguments: that is a shell (WP-P03-10 L5-1)
            raise ValueError('shell launcher refused: %s' % os.path.basename(argv[0]))
        job = _ok(_k32.CreateJobObjectW(None, None), 'CreateJobObjectW')
        try:
            info = _ExtendedLimit()
            info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE   # no BREAKAWAY_OK
            _ok(_k32.SetInformationJobObject(job, JobObjectExtendedLimitInformation, ctypes.byref(info),
                                             ctypes.sizeof(info)), 'SetInformationJobObject')
            proc = subprocess.Popen(list(argv), cwd=str(cwd), env=dict(env), shell=False, close_fds=True,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    creationflags=CREATE_SUSPENDED | CREATE_NO_WINDOW)
            try:
                _ok(_k32.AssignProcessToJobObject(job, int(proc._handle)), 'AssignProcessToJobObject')
                _resume_threads(proc.pid)
            except BaseException:
                proc.kill()
                raise
        except BaseException:
            _k32.CloseHandle(job)
            raise
        return JobHandle(job, proc)
