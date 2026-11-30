# P01 Windows feasibility report — working draft (2026-11-30)

**G01: BLOCKED.** This is a progress record against P01_TARGET_RUNBOOK.md, not a G01 decision packet. Every mandatory check is listed on its own; nothing is averaged. Reviewer: AI self-review (Claude Code). Host: Windows 11 Home Single Language 10.0.26300 x64, Ryzen 5 3500U, 18 GB RAM (the target profile is 8 GB).

| Check | Status | Actual evidence / blocker |
|---|---|---|
| T01 runtime | BLOCKED | Installed: 3.14 (py default), 3.13.2, 3.12.4. Approved 3.13.5 **not installed**. Installing it needs owner OK (download + install). No venv yet. Lab suite on 3.13.2 and 3.12.4: 40 run, 28 pass, 12 skip, exit 0. |
| T02 provider auth | PARTIAL | `codex-cli 0.147.0` (npm global, node v24.15.0). `codex login status` → "Logged in using ChatGPT". No token read. Entitlement and quota not observed. |
| T03 noninteractive | NOT_RUN | `codex exec` exists with `--json`, `--output-schema`, `-s read-only/workspace-write`, `--ephemeral`, `--ignore-user-config`, `-C`, `--skip-git-repo-check` (taken from `--help` only). A live synthetic run uses the owner's ChatGPT quota and is awaiting owner OK. |
| T04 structured events | NOT_RUN | `--json` (JSONL) is advertised; no real stream captured yet. |
| T05 quota/errors | UNKNOWN | No documented usage signal observed yet. |
| T06 isolation | NOT_RUN | No restricted identity/ACL/egress test yet. The Codex sandbox claim is the provider's own and unverified; an independent observer is required. |
| T07 cancellation | PARTIAL | Job Object probe: 5/5 Windows tests pass; breakaway denied; supervisor crash kills tree; p95 0.24 ms from terminate to zero active processes (30 trials). See WIN_JOB_SPIKE_EVIDENCE.md. Same-user, cooperative fixtures only. |
| T08 IPC | NOT_RUN | Existing IPC probes are Linux-only (9 skipped). Named-pipe DACL/identity probe not written yet. |
| T09 credentials | NOT_RUN | — |
| T10 Qt/packaging | NOT_RUN | PySide6 not installed; needs a pinned download (owner OK). |
| T11 resources | NOT_RUN | — |

## Defects and conflicts found
1. **Undeclared dependency.** `specs/v060/validate.py` imports `jsonschema`, which no file declares or pins. On this host it fails with `ModuleNotFoundError` (exit 1). REVIEW_R2's "9 tests, exit 0" therefore relied on an unrecorded environment. Fix: pin it in a lab requirements file with a hash, or vendor a stdlib check. The other three spec suites pass on Windows 3.13.2: persistence 6/6, studio policy 5/5, engine boundaries 4/4.
2. **Runtime mismatch.** ADR-024 requires 3.13.5, but the host default `py` is 3.14. Without an explicit interpreter path, tooling would silently use 3.14.
3. **Host profile.** The host has 18 GB, not the documented 8 GB target. T11 numbers from this host must be labelled as such or taken under a constrained profile.

## Next actions (in order)
1. With owner OK: install CPython 3.13.5 x64 from python.org, create `.venv`, then rerun T01. Install pinned `jsonschema` and PySide6 into the venv only.
2. With owner OK: run the T03/T04 live Codex synthetic task. Disposable repo, `-s read-only` first then `workspace-write`, `--ephemeral --ignore-user-config --json`, timeout, hidden oracle, redacted JSONL.
3. Without download: T08 named-pipe probe with explicit DACL and client identity check (`GetNamedPipeClientProcessId`, impersonation), plus remote-client rejection (`PIPE_REJECT_REMOTE_CLIENTS`).
4. T06/T09 need a second local low-privilege account, or a sandbox token (AppContainer / restricted token). Creating an account is owner-gated.
