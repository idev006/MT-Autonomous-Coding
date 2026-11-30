# P01 offline feasibility lab
Synthetic/disposable probes only. From repository root: `python -m unittest discover -s lab/p01 -v`. Standard library only. Latest Linux R4 reproduction: 35 passes; Windows skips Linux-specific tests, which are not passes. `poc.py`: framing, journal, replay and buffer. `engine_spike.py`: mock provider, lifecycle and POSIX cancellation. `ipc_spike.py`: Linux same-UID Unix socket, snapshot/push and restricted subscription. See EVIDENCE.md, ENGINE_SPIKE_EVIDENCE.md and IPC_SPIKE_EVIDENCE.md. No full MT-CP envelope, authenticated distinct roles, Windows ACL, ACK replay, actual Codex, Qt, OS sandbox, resource benchmark or production acceptance. G01 remains blocked. See root PROJECT_HANDOVER.md for next steps.

Iteration 4 adds abrupt process exit before/after commit and stale writer checks; see CRASH_SPIKE_EVIDENCE.md. Not power-loss or external-effect recovery certification.

Iteration 5 (Windows, 2026-11-30): `win_job_spike.py` with `win_tree_fixture.py` probes T07 Job Object process-tree cancellation; `test_win_job_spike.py` is skipped on non-Windows hosts. On Windows the suite runs 40 tests: 28 pass, 12 skip, 0 fail. See WIN_JOB_SPIKE_EVIDENCE.md, WIN_TEST_OUTPUT.txt and P01_WINDOWS_REPORT.md. `specs/v060/validate.py` needs the undeclared `jsonschema`.

Iteration 6 (Windows, Python 3.13.5, 2026-11-30). Install the lab dependencies into the venv with `.venv\Scripts\python.exe -m pip install --require-hashes --no-deps --only-binary=:all: -r lab/p01/requirements-lab.txt`.
- New probes: `test_codex_sandbox_job.py` (local `codex sandbox`, no quota) and `qt_spike.py` / `test_qt_spike.py`.
- `codex_live_probe.py` drives live `codex exec` runs and uses quota. It is never run by discovery and only runs when invoked explicitly.
- Suite results: 44 run, 32 pass, 12 skip, 0 fail.
- See LIVE_CODEX_EVIDENCE.md, T01_RUNTIME_OUTPUT.txt and live/*.json.

Iteration 7 (2026-11-30) added two groups of probes:
- **T08 IPC:** `win_pipe_spike.py` with `test_win_pipe_spike.py` and `test_codex_sandbox_pipe.py`.
- **T06/T09 isolation canaries:** `sandbox_canary_probe.py` with `test_codex_sandbox_canary.py`. The probe root must be outside TEMP; it defaults to `F:\mtac-p01-probe` and can be changed with `MTAC_PROBE_ROOT`.

`codex_live_probe.py escape` is the patch-path test and uses quota. FULL tier: `.venv\Scripts\python.exe lab/p01/tools/run_suite.py` (writes T01_RUNTIME_OUTPUT.txt). Suite results (G01 candidate): 102 run, 89 pass, 13 skip, 0 fail with `MTAC_CODEX_HOME` set to the logged-in MTAC home; without it, the 5 `MitigatedCodexHomeTests` are skipped. These tests create and then delete a synthetic Credential Manager entry `mtac-p01-synthetic-canary` as the CredRead control. The 13th skip is the opt-in known-gap test for the default `~/.codex` (`MTAC_RUN_KNOWN_GAPS=1`), which still **fails**. See ISOLATION_IPC_EVIDENCE.md and T09_CODEX_HOME_EVIDENCE.md. Live runs with the MTAC home need `CODEX_HOME` and `MTAC_CODEX_AUTH_STORE=keyring`.

**Claude Code automated tests** (`.claude/settings.json` + `.claude/hooks/lab_tests.py`):
- **After an edit.** When Claude Code edits a `.py` file under `lab/p01`, `specs/v060` or `.claude/hooks`, a PostToolUse hook runs the offline lab suite and the 4 spec suites (about 10 s). A failure is returned to Claude (exit 2) so it is fixed straight away.
- **Before finishing.** When such files differ from HEAD, a Stop hook runs the same suites and blocks finishing if they fail. It blocks only once per stop, so it cannot loop.
- **"Offline" means Codex is hidden.** 27 Codex/sandbox tests are skipped (as of iteration 10), and they are reported as skips, not passes. Nothing uses quota or changes sandbox ACLs.
- **Hook output is not evidence.** Hook runs are a feedback loop: they write no evidence files and are not G01 evidence. The full suite and the T01 output are still produced by a deliberate run.
- **Checked with a negative control:** a temporary failing test produced exit 2 on edit and blocked the Stop.
