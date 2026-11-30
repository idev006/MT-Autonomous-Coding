# P01 Windows spike 5 — T07 process-tree cancellation (Job Object)

Status of T07: **PARTIAL** (progress metadata, not a gate pass). Scope: lifecycle control only. A Job Object is not a sandbox and proves nothing for T06 isolation, T09 credentials or egress.

## Environment (actual)
Windows 11 Home Single Language 10.0.26300 x64, AMD Ryzen 5 3500U, 18 GB RAM (the documented target is 8 GB; resource figures from this host do not stand in for the target). Python **3.13.2** x64, the closest interpreter installed. ADR-024 approves **3.13.5**, which is not installed here, so this run does not satisfy T01. A cross-check with Python 3.12.4 gave the same result (40 run, 0 failures, 12 skipped). SQLite 3.45.3. Standard library only (`ctypes` → kernel32).

Base commit `9587e0c692134f99574a5b6c2f8a9ee9079487cc` plus the three new files; source SHA-256 values are in WIN_TEST_OUTPUT.txt. Started 2026-11-30T01:13Z. Reviewer: AI self-review (Claude Code), not independent human review.

## Mechanism
The root is created `CREATE_SUSPENDED`, assigned with `AssignProcessToJobObject`, and then its threads are resumed through documented Toolhelp32 `OpenThread`/`ResumeThread`, so no descendant can start outside the job. The job sets `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` and does not grant `BREAKAWAY_OK`. Stopping uses `TerminateJobObject` and then polls `JobObjectBasicAccountingInformation.ActiveProcesses` until it reaches 0. As an independent observer, the test opens its own `SYNCHRONIZE` process handles while every PID is alive, so a reused PID cannot fake a result, and requires every handle to be signalled.

## Results — `python -m unittest discover -s lab/p01 -v`, exit 0
40 run: 28 passed, 0 failed, 12 skipped. The 12 skips are the existing POSIX/Linux probes (process group ×3, Unix-socket IPC ×9). **Skips are not passes.** Windows equivalents for T08 IPC do not exist yet.

| Probe | Expected oracle | Observed |
|---|---|---|
| descendants in job, alive before stop | 4 fixture PIDs ⊆ job PID list; all 4 alive | ok |
| TerminateJobObject depth 3 | 6 processes alive → 0 active, all handles signalled, root exit code 1 | ok |
| supervisor drops job handle | kill-on-close ends all 4 | ok |
| child asks for CREATE_BREAKAWAY_FROM_JOB | denied, winerror 5 | ok (`DENIED 5`) |
| supervisor hard exit (`os._exit(9)`) | kernel closes the last job handle → tree ends | ok, supervisor exit 9, all 4 ended |

Latency (`python lab/p01/win_job_spike.py 30`, 30 trials, 4-process tree): from TerminateJobObject to zero active processes, min 0.127 ms, p50 0.162 ms, p95 0.242 ms, max 0.260 ms. In every trial all processes ended. These are raw numbers from one host, not a target claim and not the ADR cancellation deadline.

Survivor check after the runs: CIM query for `python.exe` processes whose command line contains `tree_fixture` → 0.

## Limitations / still open for T07 and SEC-02
- Same OS user throughout. A restricted or distinct identity (T06) has not been combined with the job.
- Fixtures are cooperative Python sleepers. Not tested: hung or unkillable I/O, processes started through a broker outside the job (COM/WMI/services, scheduled tasks), or a Codex CLI tree (node → shell → tool).
- Nested-job behaviour under the host terminal's own job was observed but not characterised.
- Not covered: Linux POSIX parity, the ADV-20/21/30 formal cases, or the emergency-stop UI path.

## Iteration 6 addendum (Python 3.13.5 venv)
The first run under the `.env` venv **failed 2 of 5** job tests. That failure is kept on record here.
- **Breakaway "ESCAPED".** The venv `python.exe` is a redirector. It runs the base interpreter inside its own nested job, and that job allows breakaway. A traced diagnostic showed the breakaway child leaves only that inner job. It stays a member of the supervisor's job and dies on our TerminateJobObject (active 2 → 0; observer confirmed).
- **Root PID.** `proc.pid` is the redirector, not the fixture root.

The oracle was corrected to the actual security property: no descendant leaves the *supervisor's* job. The test is now `test_breakaway_cannot_leave_supervisor_job`. Under the base interpreter it still expects winerror 5; under the redirector the child must be a job member and must die on terminate. The root check became a membership check. This tests the property that matters at the right level and does not weaken it. Rerun results: 3/3 on the venv and 1/1 on the base interpreter. Latency under the venv (30 trials): p50 0.33 ms, p95 0.35 ms.

A second finding: the job's `ActiveProcesses` can reach 0 slightly before process handles are signalled. Tests therefore always confirm exit through the Watch handles, not through accounting alone.
