# P01 Windows feasibility report — working draft (updated 2026-11-30, iteration 6)

**G01: BLOCKED.** This is a progress record against P01_TARGET_RUNBOOK.md, not the G01 decision packet. Each mandatory check is listed separately, and nothing is averaged. PARTIAL means progress only; it never passes a gate.

- Reviewer: AI self-review (Claude Code).
- Host: Windows 11 Home Single Language 10.0.26300 x64, Ryzen 5 3500U, 18 GB RAM. The target profile is 8 GB.

| Check | Status | Actual evidence / remaining blocker |
|---|---|---|
| T01 runtime | PASS (this host) | CPython 3.13.5 x64 from the official PSF NuGet package; SHA-512 checked against the nuget.org catalog; venv `.env`. Lab deps hash-pinned (`requirements-lab.txt`, PyPI digests cross-checked). Lab 44 run / 32 pass / 12 skip / 0 fail; spec suites 24/24 (T01_RUNTIME_OUTPUT.txt). The 12 Linux-only skips are not passes. Clean-machine and target-8 GB runs are still owed (AES-007, G12). |
| T02 provider auth | PARTIAL | codex-cli 0.147.0 with ChatGPT login; live calls succeeded. Token not read. Entitlement terms not reviewed. |
| T03 noninteractive | PARTIAL | Real `codex exec` produced a candidate that passed the hidden oracle; read-only run wrote nothing. Single trivial task, single trial (LIVE_CODEX_EVIDENCE.md). |
| T04 structured events | PARTIAL | Real JSONL captured and parsed (event and item types, usage fields, truncation on cancel); final message validated against `--output-schema`. Unknown-field/version handling and session/resume not tested. |
| T05 quota/errors | UNKNOWN | Per-turn token usage is reported by the provider. Remaining quota is not observable. Auth/network error paths not exercised. |
| T06 isolation | PARTIAL | Codex elevated sandbox runs commands as `CodexSandboxOffline` (OS-observed; python and git denied). **File edits are written by the operator identity**, so the edit boundary is in-process, not OS-enforced. `--ignore-user-config` still loads skills and account connectors. Not yet tested: writes outside the workspace through the patch path, reads of protected files, egress. |
| T07 cancellation | PARTIAL | Job Object: 5/5 fixture tests; sandbox-identity command contained and killed (3/3, `codex sandbox`); live `codex exec` tree stopped with 0 survivors. Not yet shown: killing a sandbox command mid-run inside `exec` (Codex timed it out first); hung I/O; brokered processes. |
| T08 IPC | NOT_RUN | Named-pipe DACL/identity probe not written. Linux probes skipped on Windows. |
| T09 credentials | NOT_RUN | Sandbox access to `~/.codex/auth.json` and the credential store not tested. |
| T10 Qt/packaging | PARTIAL | PySide6-Essentials 6.12.0 / Qt 6.12.0, native `windows` platform: queued bridge of 5000 events, in order, GUI thread only; ASCII-digit formatter under th_TH and ar_EG; `colorScheme` matches the registry (Light). Packaging (pyside6-deploy/PyInstaller), clean profile, DPI and live theme switching NOT_RUN. LGPL review (ADR-013) pending. |
| T11 resources | NOT_RUN | — |

## Defects and conflicts
1. **Fixed: the jsonschema dependency was undeclared.** `specs/v060/validate.py` needs `jsonschema`; it is now pinned in `requirements-lab.txt` and the suite passes 9/9.
2. **Recorded: default interpreter mismatch.** The `py` default is 3.14 while ADR-024 requires 3.13.5. Always use `.env\Scripts\python.exe`.
3. **Fixed: wrong test oracle under the venv redirector.** See the WIN_JOB_SPIKE_EVIDENCE.md addendum.
4. **Fixed: cancel probe ordering bug** (an invalid "escape" result). See LIVE_CODEX_EVIDENCE.md.
5. **Host profile.** The host has 18 GB, not the 8 GB target.

## Decisions needed before G01 (ADR inputs)
- **ADR-007 isolation.** Can Codex's elevated sandbox serve as the E1 control? Edits are written by the operator identity. The alternative is running Codex itself under a separate MTAC-managed low-privilege account; creating that account needs owner OK.
- **ADR-003 provider.** The `exec` JSONL is usable; App Server is still unevaluated. The harness flags must be pinned per run.

## Next actions
1. T08: named-pipe probe with explicit DACL, `PIPE_REJECT_REMOTE_CLIENTS`, client identity via `GetNamedPipeClientProcessId` and impersonation, and a distinct-identity client (the existing sandbox identity through `codex sandbox`, no new account).
2. T06/T09: benign canaries through the patch path and the sandbox command path: write outside the workspace, read a protected oracle and `auth.json`, network egress.
3. T10 packaging (pyside6-deploy) and T11 resource sampling.
