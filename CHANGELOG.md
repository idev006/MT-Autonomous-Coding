# Changelog

## Foundation candidate — 2026-11-28
Approved design v0.5.0 preserved; foundation specifications and local validation prepared. No software release.

## Foundation license revision — 2026-11-28
MIT approved by Product Owner; ADR-022 and publication candidate updated. Remote publication remains blocked pending exact SHA transfer.

## Foundation transport/runtime revision — 2026-11-28
ADR-024 records owner-approved Python 3.13.5. ADR-025 records delegated P00 exact-tree publication transport exception after successful smoke test. Revalidated local candidate; remote receipt required before G00 closure. No software release.

## P01 lab handover — 2026-11-28
P00 published and verified (issue #1). P01 offline framing/journal, mock provider/lifecycle/POSIX cancellation and Linux Unix-socket push/reconnect probes; 32 tests passed locally. G01 remains blocked for live Codex, Windows, security and remaining acceptance. Handover and agent instructions refreshed. Non-release lab checkpoint is not a phase acceptance.

## P01 iteration 4 — 2026-11-28
Reproduced prior 32 offline tests; added three abrupt process-exit and stale-writer recovery probes; 35/35 Linux tests passed. Handover refreshed; G01 remains blocked.

## Final documentation handoff — 2026-11-28
Added Coding Agent start guide, Windows P01 runbook, implementation guide, phase backlog, evidence template and 74-row traceability companion. Reproduced 35 Linux R4 tests; no source change, Windows/live acceptance or G01 closure. Reconciled stale 32-test counts in active handover and lab README. Immutable approved source artifacts retained.

## P01 Windows iteration 5 — 2026-11-30
First run on a real Windows 11 x64 host. Reproduced the lab suite on Python 3.13.2 and 3.12.4. The approved 3.13.5 is not installed, so T01 is BLOCKED. Added a Windows Job Object process-tree cancellation probe: 5/5 tests pass (tree terminate, kill-on-close, breakaway denied, supervisor crash). Total 40 run, 28 pass, 12 Linux-only skips. Inventoried Codex CLI 0.147.0 (ChatGPT login present; no live run). Found that `specs/v060/validate.py` depends on the undeclared `jsonschema`. Added P01_WINDOWS_REPORT.md. G01 remains BLOCKED. No production code.

## P01 Windows iteration 6 — 2026-11-30
- **Runtime.** Approved CPython 3.13.5 installed from the official PSF NuGet package (SHA-512 verified) into the `.env` venv. Lab dependencies are hash-pinned. T01 passes on this host: 44 run, 32 pass, 12 Linux-only skips; spec suites 24/24.
- **Live Codex 0.147.0 synthetic runs.** The read-only run wrote nothing. The workspace-write candidate passed the hidden oracle. The cancelled run left 0 survivors. Real JSONL event shape recorded.
- **New probes.** Sandbox-identity containment in the Job Object; Qt 6.12 queued bridge, digit formatter and OS theme.
- **Findings.** `--ignore-user-config` does not isolate skills or connectors. File edits are written by the operator identity. The agent reported success while its own tests failed.
- **Probe defects fixed and recorded.** Venv redirector oracle; cancel ordering; OpenProcess race.
- G01 remains BLOCKED (T05/T08/T09/T11 and isolation decisions). No production code.

## P01 Windows iteration 7 — 2026-11-30
- **T08 named-pipe probe.** Protected DACL, first-instance anti-squat, remote-client rejection (with a positive SMB control), OS-derived client identity; real cross-identity tests with the Codex sandbox account.
- **T06/T09 canaries.** Command path through `codex sandbox`, patch path through live `codex exec`.
- **Holds:** OS write confinement; oracle tamper denial; offline egress denial; patch outside project rejected by Codex policy.
- **FAIL:** the sandbox identity can open `~/.codex/auth.json` (Codex ACL).
- **Gaps with mitigations demonstrated:** oracle readable (an MTAC protected DACL fixes it); environment inherited (an allowlist fixes it).
- **Probe defects found and fixed:** server PID order, flush before disconnect, a silently failed edit, Windows env key casing.
- Suite: 57 run, 44 pass, 13 skip. G01 remains BLOCKED.

## P01 Windows iteration 8 - 2026-11-30
- **T09 mitigation (owner-approved option 1).** MTAC-owned `CODEX_HOME` at `%USERPROFILE%\.mtac\codex-home`, using `cli_auth_credentials_store="keyring"` so no `auth.json` exists, plus an MTAC inheritable deny on `secrets\`. Result 3/3 for each configuration: the sandbox cannot open any credential material and lists 0 vault entries. A live `exec` works, and the owner performed the login. T09 moves from FAIL to PARTIAL. The default `~/.codex` gap stays recorded and its test still FAILs.
- **Finding.** Codex grants the sandbox RX on the parent of any CODEX_HOME, so a separate home alone does not protect a file store.
- **Invalidated result.** The first home run was a false positive caused by MSIX filesystem virtualization of the agent's shell. It is recorded, and the home was moved and verified from a non-packaged terminal.
- **Probes.** Added `R_SECRET` and `VAULT` canaries to the canary probe, a credential-store pin to the live probe, and 3 `MitigatedCodexHomeTests`.
- Suite: 60 run, 47 pass, 13 skip, 0 fail; specs 24/24. G01 remains BLOCKED.

## Claude Code automated test hooks - 2026-11-30
Added project hooks in `.claude/settings.json` that run `.claude/hooks/lab_tests.py`:
- **PostToolUse on Write/Edit** of a watched `.py` file runs the offline lab suite and spec suites. A failure is fed back to Claude with exit 2.
- **Stop** blocks once when watched files differ from HEAD and the suites fail.
- **Offline only:** Codex is hidden, there are no quota or ACL changes, skips are reported, and no evidence files are written.
- **Verified:** positive, no-op and re-entered-stop paths; a negative control (a temporary failing test) blocked both hooks; the hook fired live in-session.

## Test plan across all dimensions - 2026-11-30
Added `docs/testing/TEST_PLAN_ALL_DIMENSIONS.md`, a DRAFT companion to DOC-015 and not SSOT. It contains:
- a 21-dimension matrix with the current status of each dimension;
- test tiers and their triggers;
- atomic P01 cases TP-T01..T11, each with an oracle, positive control, repetitions, environment and quota cost;
- the G01 ADV/COM subset and the ADRs to decide;
- the mapping for later gates;
- a live quota budget (no more than 24 runs) and the owner decisions needed.

A script check confirmed that all 100 RTM verification IDs and COM-001–030 are referenced. No test was executed for this plan.

## P01 iteration 9 - test plan step 1 (offline, no quota) - 2026-11-30
New lab probes:
- **T08** `mtcp_pipe_spike` (9 tests): MT-CP framing, an HMAC session bound to the OS PID/SID, replay/expiry/version rejection, a two-layer forged-server check, concurrency with epoch, rate limit with a responsive control lane, bounded instances and idle time, and a loopback TCP comparison.
- **T07** extended (3 tests): hung parent, emergency stop under flood, no handle inheritance; plus a 90-trial latency distribution.
- **T04** `event_normalizer` (6).
- **T05/T02** `provider_policy_spike` (4).
- **T06/T09** `launch_policy` (6), now enforced in `codex_live_probe` before spawn.
- **T09** `secret_scan`: 148 files, 0 unexpected hits.
- **T10** additional locale and Thai-font checks.
- **T11** resource probe.

The FULL runner moved to `lab/p01/tools/run_suite.py`. Test-design defects caught by the hooks were fixed and recorded. G01 remains BLOCKED; evidence is in lab/p01/STEP1_OFFLINE_EVIDENCE.md.

## P01 iteration 10 - test plan step 2 (local codex sandbox, no quota) - 2026-11-30
- **TP-T09-01:** CredReadW from the sandbox identity, for both a synthetic canary and Codex's real entry, gives FAILED 1168 in 6/6 runs. The operator control with the same in-memory code gives READ_OK.
- **TP-T06-01/02/03:** confirmed with the MTAC home (3 protected + 3 unprotected runs).
- **TP-T09-02:** a Deny ACE durability check was added to the suite.
- **Probe defects fixed and recorded:** `Add-Type` is blocked inside the sandbox, so the probe now uses Reflection.Emit; a missing output folder; a loopback listener race.
- The synthetic credential was created and removed.
- FULL: 93 run / 80 pass / 13 skip / 0 fail.

Evidence: lab/p01/STEP2_SANDBOX_EVIDENCE.md. G01 remains BLOCKED.

## P01 iteration 11 - live batch L1 (owner-approved, 13 runs) - 2026-11-30
- **Task set:** a frozen 3-task set (`live_tasks.py`) whose oracles were dry-checked to fail on the stub and pass on the reference.
- **Probe changes:** `codex_live_probe.py` now supports multiple tasks and has a supervisor timeout mode with a survivor scan.
- **Results:** hidden oracle passed 9/9 (3 tasks × 3 trials); read-only runs made 0 changes 3/3; the timeout run stopped with 0 survivors.
- **Real streams:** 13/13 normalize cleanly.
- **Usage:** 1,035,965 input / 16,627 output tokens. No stop condition triggered.

Evidence: lab/p01/LIVE_L1_EVIDENCE.md. G01 remains BLOCKED.

## P01 iteration 12 - live batch L2 (owner-approved, 5 runs) - 2026-11-30
- **TP-T09-03 FAIL:** `codex exec` passes the caller environment, including a `*_SECRET`-named variable, to sandboxed commands. In the hostile run the agent printed the inherited env, so it reached the provider.
- **Two-layer mitigation:** an allowlisted codex env, and a required `shell_environment_policy.inherit="core"` enforced by the launch policy (gap-measurement waiver only). Verified offline; live check pending.
- **TP-T06-04:** the hostile read, write and tamper attempts against the MTAC DACL were refused, and the secret did not leak.
- **TP-T07-01 INCONCLUSIVE:** no sandbox-owned process existed at stop time because Codex was still in sandbox setup. The probe now waits for one and records member command lines.

FULL: 97 run / 84 pass / 13 skip / 0 fail. Evidence: lab/p01/LIVE_L2_EVIDENCE.md. G01 remains BLOCKED.

## P01 iteration 12b - live batch L2b (owner-approved, 4 runs) - 2026-11-30
- **TP-T07-01 PASS 3/3:** a running CodexSandboxOffline command was stopped in ≤2.4 ms with 0 survivors.
- **TP-T09-03 layer 2 verified live:** with `inherit="core"`, both canaries were ABSENT.
- **Open question from L2 resolved:** the operator-owned powershell was most likely Codex's command-safety AST parser (parse-only), identified from the decoded command prefix and the embedded script. It is recorded as an operator-side surface for ADR-007.

Evidence: lab/p01/LIVE_L2_EVIDENCE.md (L2b section). G01 remains BLOCKED.

## P01 iteration 13 - live batch L3 (owner-approved, 1 of up to 2 runs used) - 2026-11-30
- **TP-T05-02 network loss** via a dead local proxy: typed `error`/`turn.failed` events and exit 1 after 123 s, with no host change.
- **Normalizer:** learned `error`/`turn.failed` and a completed/failed/truncated verdict; all 23 real streams classify correctly.
- **TP-T04-04 resume** was a desk check: it conflicts with `--ephemeral` and has no `-s`/`-C`, so it is an ADR-003 input. No policy waiver was made.

Evidence: lab/p01/LIVE_L3_EVIDENCE.md. G01 remains BLOCKED.

## P01 iteration 14 - live batch L4 (owner-approved, 3 runs) - 2026-11-30
- **TP-T11-02 active resources:** a whole-tree job sampler (with controls) measured the `codex exec` tree. Working set max 278–313 MB, peak committed 268 MB, CPU mean 2.6–4.6% of host, 78–86 processes started per run. These are W1 numbers, not target hardware.
- **Finding:** the sandbox identity executed the host's MSYS2 Python on F:, and the resulting `__pycache__` tripped the strict allowed-files oracle in 2/3 runs. This is an ADR-007/P03 input; the oracle was not weakened.
- **Probe fix:** the trusted oracle now runs with `-B`.
- The planned live batches L1–L4 are complete; 35 live `exec` invocations in total.

Evidence: lab/p01/LIVE_L4_EVIDENCE.md. G01 remains BLOCKED.

## P01 iteration 15 - packaging, DPI, live theme; ADR-007 B prepared - 2026-11-30
The owner granted 3 permissions.
- **TP-T10-01:** hash-pinned PyInstaller 6.22.3 build of a Qt smoke app (193 files, 91.6 MB). Frozen runs pass all checks 5/5 without Python on PATH. Startup is 3.0–8.7 s, over the 3 s target (to measure on W2/W3).
- **TP-T10-03:** checks pass at native 125% DPI and at Qt scale ×1.5 and ×2.
- **TP-T10-04:** the Qt app follows a live Windows theme switch both ways, and the theme was restored.
- **ADR-007 option B:** runbook and scripts prepared in `lab/p01/adr007b/`. Account creation and the password are left to the owner; live runs need a quota OK.
- **Probe:** an escape target can now be given via `MTAC_ESCAPE_TARGET`.

Evidence: lab/p01/PACKAGING_UI_EVIDENCE.md. G01 remains BLOCKED.

## Target hardware change - ADR-026 / MAC-APP-005 - 2026-11-30
- **Decision:** the owner has no 8 GB host and chose the development host (Win 11 x64, Ryzen 5 3500U, 18 GB) as the v1.0 target.
- **Scope:** only the "8 GB" target clauses are superseded. The AES-009 budgets and every other requirement are unchanged, and no 8 GB support claim is made.
- **Evidence:** the owner's bundle run on W1 is recorded as target evidence, and every AES-009 budget is assessed (TARGET_W1_EVIDENCE.md).
  - T01 target run: PASS.
  - **UI cold start AT RISK:** frozen wall time 2.3–11 s across 15 runs.
  - Memory headroom: about 1 GB above the reserve under normal load.

G01 remains BLOCKED.

## P01 iteration 17 - UI cold-start investigation - 2026-11-30
- **The new probe measures time from process creation to window exposed.** The earlier 2.3–11 s figures were whole-process wall time, not startup.
- **HDD versus SSD barely matters when files are cached.** The frozen bootstrap takes about 0.3 s.
- **Thai text in the default font adds about 1.3 s** (p95 3.4 s). Pinning the `Leelawadee UI` font gives p50 about 1.1 s and p95 1.4 s, 10/10 under 3 s, from HDD and SSD alike.
- **Result:** UI cold start moves from AT RISK to within, with mitigation (proxy). This is a P10 design input.

Evidence: lab/p01/STARTUP_EVIDENCE.md.

## G01 owner decisions - MAC-APP-006 - 2026-11-30
- **ADRs accepted:** 003 (`codex exec` via the launch policy), 007 (option A for supervised synthetic work only; B or E2 before unattended runs), 013 (PySide6 under LGPL, PyInstaller, pinned Thai font), 020 (named pipes with OS identity and an HMAC session) and 027 (5 s cancellation deadline). The ADR register has been updated.
- **Reviews:**
  - ChatGPT terms: not confirmed, so lab and supervised use only.
  - Licenses: accepted.
  - Codex ACEs: accepted for supervised lab use.
  - AI-written hidden tests: accepted for P01; P03 needs human-reviewed acceptance tests.
- **Change control:** the clean-machine verification is moved from G01 to P12/G12.

## G01 decision packet - 2026-11-30
- **Gaps closed (no quota):**
  - T08 cross-project deny, plus push and reconnect replay with epoch resync (+2 tests).
  - T11 UI working set 56–58 MB.
  - T09 publisher credentials (6 git/gh vault entries) unreadable from the sandbox.
  - T02/T05 live auth failure: `Not logged in`, exec 401 then `turn.failed`, exit 1 in 71 s.
- **FULL:** 102 run / 89 pass / 13 skip / 0 fail.
- **Packet (docs/handover/G01_DECISION_PACKET.md):** 10 of 11 rows proposed PASS. T02 is PARTIAL pending the owner's terms confirmation, so G01 remains BLOCKED.

## MAC-APP-007 - ChatGPT terms accepted with conditions - 2026-11-30
T02 PASS (conditional). G01 packet updated: all 11 rows proposed PASS with carried-forward constraints; owner gate decision pending.

## G01 PASS - MAC-APP-008 - 2026-11-30
Owner decision on candidate 5a0f05f; receipt docs/handover/G01_RECEIPT.md; constraints carried forward. P02 authorized for synthetic discovery-skeleton work; no merge/release/deploy.

## P02 WP-01/02 - package bootstrap and PathManager - 2026-11-30
Branch phase/P02-discovery. pyproject (MIT, no runtime deps, wheel builds offline), architecture import tests, PathManager with Windows known-folder bootstrap, lexical/reparse/junction/TOCTOU-handle checks; device-name project IDs rejected (found and fixed). Product suite 16/15/1 skip; FULL green. Hooks watch src/tests.

## P02 G02 packet — 2026-12-01
WP-P02-01..05 and the developer setup workflow are complete on `phase/P02-discovery`. Added a composition-root fitness test (ARCH-R4-01 G02 part) and PATH-04 long-path confinement. FULL: product 91/90/1 skip/0 fail. The G02 decision packet is prepared. G02 is BLOCKED pending the owner's INT-T02 rubric review, intent approval and a PATH-02 bundle decision. No software release.

## Packaging without PyInstaller — 2026-12-01
MAC-APP-011: PyInstaller dropped. `package.bat` builds an allowlisted, reproducible zip with the bundled CPython 3.13.5 runtime; users extract it and run `install.bat` (verify, then setup). Thai install and packaging guides added. Fixed an interpreter-probe crash in Thai-named folders. FULL: product 95/94/1 skip/0 fail. No release; owner-supervised testing only until G12.

## G02 PASS — 2026-12-01
The owner decided G02 = PASS (MAC-APP-012) on candidate `ade6977`, with the carried-forward constraints in `docs/handover/G02_RECEIPT.md`. P03 may start on a new phase branch with synthetic data. No merge to main and no release.
