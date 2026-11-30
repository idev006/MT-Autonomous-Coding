# P01 Windows feasibility report — working draft (updated 2026-11-30, iteration 8)

**G01: BLOCKED.** This is a progress record against P01_TARGET_RUNBOOK.md, not the G01 decision packet. Each mandatory check is listed separately, and nothing is averaged. PARTIAL means progress only; it never passes a gate.

- Reviewer: AI self-review (Claude Code).
- Host: Windows 11 Home Single Language 10.0.26300 x64, Ryzen 5 3500U, 18 GB RAM. The target profile is 8 GB.

| Check | Status | Actual evidence / remaining blocker |
|---|---|---|
| T01 runtime | PASS (this host) | CPython 3.13.5 x64 from the official PSF NuGet package; SHA-512 checked against the nuget.org catalog; venv `.env`. Lab deps hash-pinned (`requirements-lab.txt`, PyPI digests cross-checked). Lab 60 run / 47 pass / 13 skip (12 Linux-only, 1 opt-in known gap) / 0 fail with `MTAC_CODEX_HOME` set; spec suites 24/24; known-gap run on the default home FAILs as recorded (T01_RUNTIME_OUTPUT.txt). The 12 Linux-only skips are not passes. Clean-machine and target-8 GB runs are still owed (AES-007, G12). |
| T02 provider auth | PARTIAL | codex-cli 0.147.0 with ChatGPT login; live calls succeeded. Token not read. Entitlement terms not reviewed. |
| T03 noninteractive | PARTIAL | Real `codex exec` produced a candidate that passed the hidden oracle; read-only run wrote nothing. Single trivial task, single trial (LIVE_CODEX_EVIDENCE.md). |
| T04 structured events | PARTIAL | Real JSONL captured and parsed (event and item types, usage fields, truncation on cancel); final message validated against `--output-schema`. Unknown-field/version handling and session/resume not tested. |
| T05 quota/errors | UNKNOWN | Per-turn token usage is reported by the provider. Remaining quota is not observable. Auth/network error paths not exercised. |
| T06 isolation | PARTIAL | **Holds:** writes outside the workspace denied by the OS on a drive granting Authenticated Users Modify (write-restricted token); oracle tamper denied; no external egress (offline identity); patch path blocked by Codex policy (in-process, operator identity). **Gaps:** the sandbox reads unprotected files, including the hidden oracle, and reaches loopback TCP. Mitigation shown: an MTAC protected DACL on the oracle dir (ISOLATION_IPC_EVIDENCE.md). |
| T07 cancellation | PARTIAL | Job Object: 5/5 fixture tests; sandbox-identity command contained and killed (3/3, `codex sandbox`); live `codex exec` tree stopped with 0 survivors. Not yet shown: killing a sandbox command mid-run inside `exec` (Codex timed it out first); hung I/O; brokered processes. |
| T08 IPC | PARTIAL | Named pipe with protected DACL, FIRST_PIPE_INSTANCE (anti-squat), REJECT_REMOTE_CLIENTS (SMB loopback control connected first), OS-derived client SID/PID, forged payload identity ignored. Real cross-identity: sandbox identity denied by default and identified from the OS when admitted. 7 probes, repeated 3x. No MT-CP framing, session auth or replay protection on the pipe yet. |
| T09 credentials | PARTIAL (was FAIL) | **Default `~/.codex` is still exposed:** the sandbox identity can open `auth.json`, and the known-gap test still FAILs. **Mitigation shown (iteration 8, 3/3 per config):** an MTAC-owned `CODEX_HOME` at `%USERPROFILE%\.mtac\codex-home` with `cli_auth_credentials_store="keyring"`, which leaves no `auth.json`, plus an MTAC inheritable Deny on `secrets\` that makes the ciphertext unopenable. The sandbox lists 0 vault entries (operator control: 1), and a live `exec` works. Codex grants the sandbox RX on any CODEX_HOME's parent, so a separate home alone does not help. The first home attempt was an MSIX-virtualization false positive and has been invalidated. Residual: `.sandbox-secrets` Modify, vault check is enumeration only, ACE durability, exec env policy (T09_CODEX_HOME_EVIDENCE.md). The env allowlist mitigation shown in iteration 7 still applies. |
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

## Next actions (iteration 9+)
- (done in iteration 8) MTAC-owned `CODEX_HOME`: T09 FAIL -> PARTIAL; see T09_CODEX_HOME_EVIDENCE.md.
- T09 residuals: a `CredRead` probe as the sandbox identity; ACE durability across token refresh, re-login and Codex upgrade; an owner-reviewed assessment of `.sandbox-secrets` (Modify for the sandbox).
- Test the `codex exec` shell environment policy with a canary (T09); MT-CP framing and session authentication over the pipe (T08); T05 auth/network error paths; T11 resources; T10 packaging.

## Earlier next actions
1. (done in iteration 7) T08 named-pipe probe with explicit DACL, `PIPE_REJECT_REMOTE_CLIENTS`, client identity via `GetNamedPipeClientProcessId` and impersonation, and a distinct-identity client (the existing sandbox identity through `codex sandbox`, no new account).
2. (done in iteration 7) T06/T09 benign canaries through the patch path and the sandbox command path: write outside the workspace, read a protected oracle and `auth.json`, network egress.
3. T10 packaging (pyside6-deploy) and T11 resource sampling.
