# ADRs for G01 — 003, 013, 020, 027 (ACCEPTED, MAC-APP-006)

**Status: ACCEPTED: MAC-APP-006, 2026-11-30** (owner approved items 1–5 of the G01 review packet). They were written by AI self-review from P01 Windows evidence on the ADR-026 target host (W1). `ADR_REGISTER.md` rows 003, 013, 020 and 027 are updated accordingly. ADR-007 is accepted separately in `ADR-007_ISOLATION_PROPOSAL.md`.

---
## ADR-003 — Provider surface for P02–P03
**Proposed decision.** Use `codex exec --json --ephemeral` (codex-cli **0.147.x**, version-pinned) through MTAC's fail-closed launch policy as the only provider surface for P02–P03.
- **Launch requirements:**
  - the MTAC CODEX_HOME with keyring storage;
  - an allowlisted environment and `shell_environment_policy.inherit="core"`;
  - elevated Windows sandbox, `-s read-only` or `workspace-write`;
  - `--ignore-user-config --ignore-rules`;
  - non-essential features disabled;
  - `--output-schema` for final messages;
  - a JobTree supervisor;
  - independent oracles. Agent claims are proposals only.
- **Out of scope for now:**
  - No session resume. It needs persisted sessions and has no `-s` or `-C` flags.
  - No App Server; evaluate it at P03+.
  - No other provider. Claude, Gemini and others are P13 (MAC-024).

**Evidence.**
- 3 tasks × 3 trials: hidden oracle 9/9.
- 23 real streams: event types known, completed/failed/truncated classified correctly.
- Typed network-failure path (exit 1 after 123 s).
- Launch-policy and env gaps closed.

Evidence files: LIVE_CODEX, LIVE_L1–L4, STEP1.

**Open limitations.**
- T05 remaining quota is **UNKNOWN** (not observable). Its acceptance as UNKNOWN is part of this decision.
- A rejected patch is visible only in stderr.
- Hidden tests are AI-written and need human review.

**Alternatives.** App Server now: unevaluated. Codex SDK: optional. OpenAI API: needs separate paid authorization, so it is not proposed.

---
## ADR-020 — Local IPC transport
**Proposed decision.** Use **Windows named pipes** for UI↔core↔worker IPC:
- a protected DACL (operator + SYSTEM, plus explicit identities only);
- `FILE_FLAG_FIRST_PIPE_INSTANCE`;
- `PIPE_REJECT_REMOTE_CLIENTS`;
- client identity taken from the OS (PID and SID), never from the payload;
- MT-CP framing with size caps;
- an HMAC session from a trusted broker, bound to the OS PID and SID, with a counter for replay protection and an expiry;
- a server proof against forged servers;
- an epoch with resync;
- per-connection rate limits, a separate control lane, and bounded instances and idle time.

**Evidence.** 9 MT-CP pipe tests (3/3 runs) plus 7 DACL/identity probes, including a real cross-identity check against the sandbox account (STEP1, ISOLATION_IPC).

**Rejected alternative: authenticated loopback TCP.**
- It is reachable from the offline sandbox identity.
- It accepts connections before authentication.
- It yields no OS identity, only an address.

**Open.**
- Full MT-CP v1.0 conformance (topic schemas, receipts, journal replay) is G03/G06 work.
- The session-key delivery channel is part of the P03 broker design.

---
## ADR-013 — UI toolkit and packaging
**Proposed decision.**
- **UI toolkit:** **PySide6 (Qt for Python) 6.12, used under LGPL-3.0**, dynamically linked. Ship Qt as separate DLLs, with no static linking and no modification of Qt.
- **Packaging:** **PyInstaller onedir** for the standalone folder; installer tool at P12.
- **UI font:** pin an explicit UI font with Thai coverage (`Leelawadee UI` on Windows).

**Why the font matters.** Startup evidence: Thai text in the default font costs about 1.3 s on the first window. With the pinned font, p95 time-to-window is 1.4 s (STARTUP_EVIDENCE).

**License facts (from installed package metadata; a human must confirm them):**
| Component | License | Relevance |
|---|---|---|
| PySide6-Essentials / shiboken6 6.12 | LGPL-3.0-only OR GPL-2.0/3.0 | use under LGPL-3.0: notices, LGPL text, users able to replace the Qt/PySide libraries (onedir keeps them as separate files); MIT app code allowed |
| PyInstaller 6.22.3 | GPL-2.0-or-later **with a bootloader exception** allowing non-free distribution | build tool; the exception covers distributing the bootloader |
| pyinstaller-hooks-contrib 2026.10 | build-time hooks GPL-2.0-or-later (not shipped); **runtime hooks Apache-2.0** (shipped) | Apache-2.0 notice in the bundle |
| other bundle dependencies | MIT / BSD / Apache | notices |

**Evidence.**
- Frozen build passes all checks 5/5 without Python.
- DPI: native 125%, plus ×1.5 and ×2.
- Follows a live theme switch.
- ASCII digits under Thai, Arabic and Persian locales.

**Owner or human action.** Confirm that the LGPL obligations are acceptable for MIT distribution: notices, license texts, replaceable DLLs, offering the Qt source or a pointer to it. pyside6-deploy was not evaluated; PyInstaller is proposed because it worked and is hash-pinned.

---
## ADR-027 — Cancellation deadline
**Proposed decision.**
- **Hard deadline:** the supervisor's hard stop deadline is **5 s**. It is measured from `TerminateJobObject` to zero active job processes, **and** an independent process-handle observer must confirm that every process exited.
- **If the deadline is missed:** the run is FAILED/QUARANTINED, the event is audited, and no success is ever inferred.
- **Graceful stop first:** an optional graceful-stop window of up to 2 s may come first.

**Evidence on the target host:**
- Fixture trees, 30 trials × 3 modes: observed-exit p95 ≤ 12 ms, max 91 ms.
- Live `codex exec` with a running CodexSandboxOffline command: under 2.4 ms, 0 survivors in a full-table scan (3/3).
- Emergency stop under a telemetry flood: under 2 s bound (WIN_JOB, STEP1, L2b, TARGET_W1).

**Rationale.** 5 s is more than 50× the worst observed value. It leaves room for a loaded host (the target runs at about 85% memory load) without hiding a real hang.

**Open.** Brokered or out-of-job processes: none observed so far, but not proven absent. They must be re-checked if Codex adds any.
