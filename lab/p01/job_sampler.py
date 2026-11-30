"""P01 TP-T11-02: whole-tree resource sampling for a JobTree (operator side, 1 s interval).

CPU comes from the job's own accounting (TotalUserTime + TotalKernelTime), which includes every
process that ever ran in the job — also sandbox-identity and already-exited ones. Memory is the
sum of current members' working sets (per-process query; members that cannot be opened are
counted, not guessed) plus the job's PeakJobMemoryUsed (committed memory) from the kernel.
Disposable feasibility code.
"""
import ctypes
import ctypes.wintypes as w
import os
import threading
import time

from win_job_spike import (JOBOBJECT_BASIC_ACCOUNTING_INFORMATION, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
                           JobObjectBasicAccountingInformation, JobObjectExtendedLimitInformation, k32)

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class PMC(ctypes.Structure):
    _fields_ = [('cb', w.DWORD), ('PageFaultCount', w.DWORD), ('PeakWorkingSetSize', ctypes.c_size_t),
                ('WorkingSetSize', ctypes.c_size_t), ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPagedPoolUsage', ctypes.c_size_t), ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                ('QuotaNonPagedPoolUsage', ctypes.c_size_t), ('PagefileUsage', ctypes.c_size_t),
                ('PeakPagefileUsage', ctypes.c_size_t), ('PrivateUsage', ctypes.c_size_t)]


_psapi = ctypes.WinDLL('psapi', use_last_error=True)
_psapi.GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(PMC), w.DWORD]
_psapi.GetProcessMemoryInfo.restype = w.BOOL


def job_cpu_seconds(job):
    info = JOBOBJECT_BASIC_ACCOUNTING_INFORMATION()
    k32.QueryInformationJobObject(job.handle, JobObjectBasicAccountingInformation, ctypes.byref(info),
                                  ctypes.sizeof(info), None)
    return (info.TotalUserTime + info.TotalKernelTime) / 1e7, info.TotalProcesses


def job_peak_memory(job):
    info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    k32.QueryInformationJobObject(job.handle, JobObjectExtendedLimitInformation, ctypes.byref(info),
                                  ctypes.sizeof(info), None)
    return info.PeakJobMemoryUsed


def members_working_set(pids):
    total, unreadable = 0, 0
    for pid in pids:
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            unreadable += 1
            continue
        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        if _psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
            total += pmc.WorkingSetSize
        else:
            unreadable += 1
        k32.CloseHandle(h)
    return total, unreadable


class JobSampler:
    def __init__(self, job, interval=1.0):
        self.job, self.interval = job, interval
        self.samples, self._stop = [], threading.Event()
        self._t = threading.Thread(target=self._loop, daemon=True)

    def start(self):
        self._cpu0, _ = job_cpu_seconds(self.job)
        self._t0 = time.perf_counter()
        self._t.start()
        return self

    def _loop(self):
        ncpu = os.cpu_count()
        prev_cpu, prev_t = self._cpu0, self._t0
        while not self._stop.wait(self.interval):
            try:
                pids = self.job.pids()
                ws, unreadable = members_working_set(pids)
                cpu, total_procs = job_cpu_seconds(self.job)
            except OSError:
                break
            now = time.perf_counter()
            self.samples.append({'t_s': round(now - self._t0, 3), 'members': len(pids), 'unreadable': unreadable,
                                 'working_set_mb': ws / 2**20,
                                 'cpu_pct_of_host': 100.0 * (cpu - prev_cpu) / ((now - prev_t) * ncpu),
                                 'total_processes_ever': total_procs})
            prev_cpu, prev_t = cpu, now

    def stop(self):
        self._stop.set()
        self._t.join(5)
        cpu, total = job_cpu_seconds(self.job)
        return self.summary(cpu - self._cpu0, total)

    def summary(self, cpu_total_s, total_procs):
        def st(key):
            xs = sorted(s[key] for s in self.samples)
            if not xs:
                return None
            return {'n': len(xs), 'p50': xs[len(xs) // 2], 'p95': xs[max(0, int(round(.95 * len(xs))) - 1)],
                    'max': xs[-1], 'mean': sum(xs) / len(xs)}
        return {'interval_s': self.interval, 'samples': len(self.samples),
                'working_set_mb': st('working_set_mb'), 'cpu_pct_of_host': st('cpu_pct_of_host'),
                'members': st('members'), 'unreadable_member_samples': sum(s['unreadable'] > 0 for s in self.samples),
                'job_cpu_seconds_total': round(cpu_total_s, 3), 'job_processes_ever': total_procs,
                'job_peak_committed_mb': job_peak_memory(self.job) / 2**20, 'logical_cpus': os.cpu_count()}
