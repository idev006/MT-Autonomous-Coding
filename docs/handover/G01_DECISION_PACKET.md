# G01 decision packet — P01 Provider/security feasibility (Windows target host)

**Prepared:** 2026-11-30 by Claude Code (AI self-review, not independent human review).
**Decision owner:** the Product Owner. G01 is a gate in which **every mandatory check must pass independently; there is no averaging**. This packet recommends; it does not decide.

## Candidate and environment
- **Branch:** `lab/blueprint-v060-review`. The commit that adds this packet is the candidate; its SHA is recorded in the commit and in PROJECT_HANDOVER.md, and is read back from the remote after push.
- **Target host** (ADR-026 / MAC-APP-005): Windows 11 Home Single Language x64 build 26300, Ryzen 5 3500U, 18 GB RAM.
- **Runtime:** CPython 3.13.5 (ADR-024), NuGet package with SHA-512 verified.
- **Dependencies:** hash-pinned (`lab/p01/requirements-lab.txt`, `requirements-packaging.txt`).
- **Provider:** codex-cli 0.147.0 with ChatGPT login, under the MTAC CODEX_HOME with keyring storage.
- **FULL suite** (`lab/p01/T01_RUNTIME_OUTPUT.txt`, source SHA-256 list inside):
  - lab **102 run / 89 pass / 13 skip / 0 fail**. The skips are 12 Linux-only plus 1 opt-in known gap.
  - spec suites 24/24.
  - the default `~/.codex` known-gap check FAILs as recorded; MTAC never uses that home.
- **Live `codex exec` invocations:** 35 owner-approved, plus 2 unauthenticated probes that could not use quota.
- **Rules applied throughout:** no paid fallback, no force push, nothing merged or deployed.

## Row-by-row (status words per EVIDENCE_PROTOCOL; the proposed status is the AI's assessment)
| Row | Runbook requirement (abridged) | Evidence | Proposed | Open limitations |
|---|---|---|---|---|
| T01 runtime | 3.13.5 x64, deps, venv, suite, skips distinguished | NuGet SHA-512; venv; FULL suite; owner bundle run on the target (TARGET_W1) | **PASS** | clean machine moved to G12 (MAC-APP-006) |
| T02 provider auth | official login/status, no token disclosure, real response; **subscription terms verified** (blueprint §4.4) | ChatGPT login via `codex login`; status; token never read; keyring store; live responses; unauthenticated path: `Not logged in`, exec **401**, `turn.failed`, exit 1 in 71 s (t02_noauth_live) | **PASS (conditional)** | terms accepted **with conditions** (MAC-APP-007): personal, supervised, synthetic or personal projects; Data Controls off and re-review before real code; re-review if distributed or if the terms change |
| T03 noninteractive | synthetic task, predetermined change, hidden test, restricted tools, timeout | 3 tasks × 3 trials: hidden oracle **9/9**; read-only 0 changes 3/3; 20 s timeout stop, 0 survivors (LIVE_L1) | **PASS** | small sample; AI-written tests accepted for P01 only (review D) |
| T04 structured events | real stream; parsing; error/terminal events; truncation; unknown fields/version; cancel/session capability | 23 real streams: 0 invalid, 0 unknown; completed/failed/truncated verdicts; version pin; rejected patch derived from stderr; resume capability documented, not used (ADR-003) | **PASS** | resume not live-verified (excluded by ADR-003); App Server deferred |
| T05 quota/errors | usage VERIFIED/ESTIMATED/UNKNOWN/EXHAUSTED and safe stop; no fake live exhaustion | per-turn usage VERIFIED; remaining quota **UNKNOWN, accepted** (ADR-003); network loss live: typed, exit 1 at 123 s; auth failure live: 401, exit 1 at 71 s; exhaustion simulated offline (no fallback) | **PASS** | Codex retries even on 401; MTAC should stop on the first 401 (P03 input) |
| T06 isolation | OS-enforced controls; ACL and egress negative tests | OS write confinement; MTAC DACL makes oracle/secrets unreadable; egress denied; hostile prompt contained; launch policy fail-closed (STEP2, L2, ISOLATION_IPC) | **PASS within ADR-007 scope** (supervised synthetic only) | reads and host toolchains reachable without MTAC DACLs; edits and parser run as the operator, so option B or E2 before unattended runs |
| T07 cancellation | parent/child; Job Object; descendants inspected; deadline | fixture 5/5 + 3 extended; live exec with a running sandboxed command killed, 0 survivors 3/3; deadline 5 s (ADR-027); target p95 ≤ 12 ms | **PASS** | brokered processes: none seen, not proven absent |
| T08 IPC | named pipe DACL; local-only; peer identity; distinct identities; expired/forged sessions; cross-project deny; push/reconnect | DACL, anti-squat and remote-reject; real cross-identity; HMAC session bound to OS PID/SID; replay/expiry/forged server; **cross-project deny**; **push + reconnect replay + epoch resync**; rate limit and control lane (11 + 7 tests) | **PASS** | full MT-CP conformance is G03/G06 |
| T09 credentials | synthetic canary; credential store, env, logs, trusted IPC unreadable; publisher/verifier separate from developer | MTAC home keyring + `secrets\` deny; sandbox CredRead of Codex and **6 git/gh publisher entries → 1168**; env 2 layers verified live; secret scan 0 hits; verifier oracle unreadable by the sandbox | **PASS** | default `~/.codex` readable (never used, policy-enforced); `.sandbox-secrets` and %TEMP% ACEs accepted for supervised use (review C); ACE durability across refresh and upgrade untested |
| T10 Qt/packaging | PySide6; queued bridge; close/reconnect; theme/digits; standalone build; clean profile | bridge on GUI thread; digits; Thai font; DPI; live theme switch; PyInstaller build runs without Python | **PASS** (clean profile moved to G12) | clean-profile run at G12 |
| T11 resources | idle/active RSS/CPU, reserve, startup, dispatch/cancel latency, against targets | target-host proxies: core RSS 20 MB; UI 56–58 MB; idle CPU 0.02%; dispatch p95 ≤ 25 ms; Codex tree max 313 MB; reserve 2.6–3.1 GB free; UI time-to-window with pinned font 29/30 under 3 s (TARGET_W1, STARTUP) | **PASS** (raw measurements vs targets; proxies) | real core and UI do not exist yet (final at P10/P11); about 1 GB reserve headroom; 1 of 30 slow starts |

## Recommendation (updated after MAC-APP-007)
- **All 11 rows are now proposed PASS.** T02 is conditional on MAC-APP-007, T06 holds within the ADR-007 scope, and T10/T11 have the documented limitations above.
- **The AI recommends that the owner decide G01 = PASS**, with every condition and residual risk in this packet carried forward as explicit constraints on P02+.
- **The decision is the owner's.** This packet does not pass the gate.

**Carried-forward constraints:**
- supervised synthetic work only (ADR-007);
- no unattended or night-shift run until option B or E2 passes;
- no real or confidential code until Data Controls are off and the terms are re-reviewed (MAC-APP-007);
- human-reviewed acceptance tests from P03 (MAC-APP-006 D);
- clean-machine verification at G12;
- UI font pinned and time-to-window measured at P10;
- MTAC stops on the first provider 401.

## If G01 passes: what P02 may and may not do
- **May:** start the P02 discovery skeleton (PathManager, ConfigManager, DI, domain, brief to approved requirements) with synthetic data under these ADRs.
- **May not:** unattended runs, real project data, or production use of Codex automation until terms are confirmed.
