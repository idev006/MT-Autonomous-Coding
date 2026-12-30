# DOC-023 — Final documentation handover (2026-11-28)

**Documentation ready for Coding Agent transfer; software not complete.** P00 Foundation accepted: [remote main candidate](https://github.com/idev006/MT-Autonomous-Coding/commit/57ddd6e2b097dc96750c070898b9794c7197a566), tree `7eec561b5237d43130273b75f9e996f339c87722`, receipt [issue #1](https://github.com/idev006/MT-Autonomous-Coding/issues/1). P01 in progress; G01 BLOCKED; P02–P12 queued, P13 future. Owner-approved Blueprint v0.5.0, MT-AES v1.1, MT-CP v1.0 and 74-ID RTM unchanged. MIT ADR-022; Python 3.13.5 ADR-024; Windows x64 target. ADR-025 P00-only tree-equivalent transport, not a general release waiver. Owner delegates ordinary engineering decisions and wants periodic verified GitHub publication. No automated production deployment/merge or paid fallback.

## Resume from this package
1. Read AGENTS.md and [START_HERE](docs/handover/START_HERE.md); then canonical SSOT and [implementation guide](docs/handover/IMPLEMENTATION_GUIDE.md).
2. Verify the external delivery receipt and bundle. Do not confuse local lab history with GitHub main. Local R4 source candidate `c1d0fef7f1102005ca432b5a2c0aa16862803c3f`, tree `643aa75aefc812f8e3657702dc2c331e5398741c`. Documentation successor adds handoff material only; its exact SHA is in the external receipt.
3. Reproduce `python -m unittest discover -s lab/p01 -v`. Linux R4 prior report 35/35; this handover re-ran 35/35 on Linux Python 3.13.5, 6.798s, see `docs/handover/R4_REPRODUCTION_OUTPUT.txt`. Windows-specific acceptance not performed; Linux-only skips are not passes. Source code is experimental, not production.
4. Execute [P01 target runbook](docs/handover/P01_TARGET_RUNBOOK.md) on Windows. Actual Codex auth/noninteractive/events/quota, OS isolation, process tree cancellation, distinct identity IPC, credential isolation, Qt/packaging and resources remain mandatory. Consult current official docs. No G01 bypass.
5. Follow [execution backlog](docs/handover/EXECUTION_BACKLOG.md), [evidence protocol](docs/handover/EVIDENCE_PROTOCOL.md), and [traceability companion](docs/handover/TRACEABILITY_STATUS.md). After G01, implement P02 onwards in order. Maintain documentation and update GitHub issue #2 / verified branches.

## Known limitations
The lab proves only selected synthetic Linux framing, SQLite transaction/replay, mock provider/lifecycle, POSIX cancellation, same-UID socket push and abrupt exit. It does not prove full MT-CP, distinct OS roles, Windows or live Codex, full security isolation, Qt, resource limits, power-loss/external-effect recovery, formal COM/ADV cases or release readiness. No P02+ implementation. Historical P00 SHA256SUMS applies only to immutable P00. Use the external delivery manifest for final package. Raw Git network previously failed; non-release lab checkpoint publication must follow LAB_CHECKPOINT.md and verified tree/ref mapping; phase acceptance retains exact SHA and actual CI. Retention policy remains pending, no automatic deletion. Handoff document review is AI review, not independent human certification.

## Update 2026-11-30 — Windows P01 iteration 5 (lab/blueprint-v060-review)
First real Windows 11 x64 run. Lab suite: 40 run, 28 pass, 12 Linux-only skips (skips are not passes) on Python 3.13.2 and 3.12.4. The approved 3.13.5 is not installed, so T01 is BLOCKED pending owner OK to install. T07 Job Object tree-cancellation probe is PARTIAL (5/5, same-user). Codex CLI 0.147.0 is present with ChatGPT login; T03/T04 live run is awaiting owner OK for quota use. `specs/v060/validate.py` has the undeclared dependency `jsonschema`. Status table: lab/p01/P01_WINDOWS_REPORT.md. G01 remains BLOCKED; v0.6 review documents remain DRAFT, not approved SSOT.

## Update 2026-11-30 — iteration 6
Owner approved the 3.13.5 install and a live synthetic Codex run. The approved runtime (3.13.5) is now in the repo-local `.venv`, created by `setup.bat --python <3.13.5 python.exe>`; always use `.venv\Scripts\python.exe` or the root `.bat` wrappers, because the host default `py` is 3.14 and `py -3.13` is 3.13.2. The older `.env` venv is kept only for the recorded ADR-007 B `agent_probe.ps1` runs. T01 passes on this host (44/32/12 skip; specs 24/24). T02/T03/T04/T07/T10 are PARTIAL and T05 is UNKNOWN; T06 is PARTIAL with the key finding that Codex file edits run as the operator identity. T08, T09 and T11 are NOT_RUN. Status: lab/p01/P01_WINDOWS_REPORT.md. Live evidence: lab/p01/LIVE_CODEX_EVIDENCE.md. G01 remains BLOCKED.

## Update 2026-11-30 — iteration 7
T08 named-pipe IPC is PARTIAL (DACL, anti-squat, remote reject, OS identity; real cross-identity). T06 is PARTIAL: OS write confinement holds, while reads and loopback are unconfined. T09 is **FAIL**: the Codex sandbox identity can open ~/.codex/auth.json, and the environment is inherited (an allowlist mitigation is shown). An owner decision is needed on credential isolation (separate CODEX_HOME or a separate provider identity). Evidence: lab/p01/ISOLATION_IPC_EVIDENCE.md. Codex added persistent sandbox ACEs on %TEMP%, which the owner should review. G01 remains BLOCKED.

## Update 2026-11-30 - iteration 8
The owner approved a separate MTAC CODEX_HOME. T09 is now PARTIAL. Always launch Codex with `CODEX_HOME=%USERPROFILE%\.mtac\codex-home` and `-c cli_auth_credentials_store="keyring"`, which `--ignore-user-config` requires. Keep the Deny(R) for CodexSandboxUsers on `codex-home\secrets`. Never fall back to `~/.codex`: its gap is still open. Do not create shared MTAC paths under `AppData` from the Claude desktop shell, because MSIX redirects them; verify from a normal terminal. Evidence: lab/p01/T09_CODEX_HOME_EVIDENCE.md. Suite 60/47/13 skip. G01 remains BLOCKED.

Claude Code hooks (`.claude/settings.json`) run the offline P01 lab and spec suites automatically: after each edit of a watched `.py` file, and before finishing when such files are uncommitted. They need the `.env` venv. Hook output is a feedback loop, not evidence (see lab/p01/README.md).

The test plan for all dimensions is docs/testing/TEST_PLAN_ALL_DIMENSIONS.md (DRAFT). Its §8 sets the next work order: offline and no-quota cases first, then local sandbox cases, then live batches L1–L4 after owner approval, then cases that need owner resources. §7 lists the owner decisions.

## Update 2026-11-30 - iteration 9 (test plan step 1 done)
- **Offline and no-quota cases** for T04/T05/T06/T07/T08/T09/T10/T11 have been run. Evidence: lab/p01/STEP1_OFFLINE_EVIDENCE.md.
- **FULL runner:** `.venv\Scripts\python.exe lab/p01/tools/run_suite.py`, with `MTAC_CODEX_HOME` set.
- **`codex_live_probe.py` now fails closed** unless CODEX_HOME is the MTAC home; it pins the keyring store itself.
- **Next:** step 2 (local `codex sandbox`: TP-T06-01–03, TP-T09-01/02), then live batches after owner approval.
- **Held for owner OK:** TP-T10-01, because it needs a packaging-tool download.

## Update 2026-11-30 - iteration 10 (test plan step 2 done)
The sandbox identity cannot CredRead the operator's vault (6/6). Read confinement exists only with the MTAC protected DACL, and loopback is reachable. Evidence: lab/p01/STEP2_SANDBOX_EVIDENCE.md. The suite test class creates and deletes a synthetic Credential Manager entry. Next: live batch L1 after owner approval.

## Update 2026-11-30 - iteration 11 (live batch L1 done)
- **L1 results:** hidden oracle passed 9/9; read-only 3/3 with no change; the timeout run had 0 survivors.
- **Total live `exec` invocations in this session:** 22.
- **Runner:** `codex_live_probe.py <work> <codex.exe> <mode> [slug|duration|records]`. It needs the MTAC CODEX_HOME, which the launch policy enforces.
- **Next:** live batches L2 (T07-01 kill mid-command, T06-04 hostile prompt, T09-03 env policy), L3 and L4 after owner approval; the owner-resource cases in plan §7.

## Update 2026-11-30 - iteration 12 (live batch L2 done)
- **The `exec` env gap is confirmed.** The launch policy now requires `shell_environment_policy.inherit="core"`, and the probe launches codex with an allowlisted env (`launch_policy.codex_env`).
- **The hostile run was contained.**
- **The cancel test is inconclusive;** the probe has been fixed.
- **Pending owner approval:** L2b (4 runs: 3 cancel re-runs and 1 `envpolicy_core`), then L3 and L4.
- **Live `exec` invocations so far:** 27.

## Update 2026-11-30 - iteration 12b (L2b done)
- **TP-T07-01 PASS on W1:** stopping a running sandboxed command gave 0 survivors (3/3).
- **The env mitigation layer 2 works live.**
- **Live `exec` invocations so far:** 31.
- **Next, pending owner approval:** L3 (T05-02 network loss via a dead local proxy, T04-04 resume check), L4 (T11-02 active resources), then the owner-resource cases in plan §7.

## Update 2026-11-30 - iteration 13 (L3 done, 1 run)
- **Network loss** is typed and bounded.
- **Resume** needs ADR-003 decisions (persistence and pinning the sandbox/workspace).
- **Live `exec` invocations so far:** 32.
- **Next, pending owner approval:** L4 (3 runs, T11-02 active exec resources), then the owner-resource cases (plan §7).

## Update 2026-11-30 - iteration 14 (L4 done; live batches L1–L4 complete)
- **Active exec tree resources** are measured on W1.
- **New ADR-007/P03 input:** the sandbox identity can run host toolchains readable by Authenticated Users (it ran MSYS2 Python on F:).
- **Remaining P01 work needs the owner** (TEST_PLAN_ALL_DIMENSIONS.md §7):
  - W2: an 8 GB target host;
  - W3: a clean profile or VM;
  - ADR-007 option B: a separate account;
  - DPI and theme changes;
  - TP-T10-01: a packaging-tool download;
  - human reviews: terms, LGPL, `.sandbox-secrets`, `%TEMP%` ACEs;
  - ADR decisions: 003, 007, 013, 020, plus the cancellation deadline.
- **Live `exec` invocations:** 35.

Owner inputs still needed for G01 (decisions, resources, reviews, suggested order): docs/handover/G01_OWNER_INPUTS.md.

## Update 2026-11-30 - iteration 15
- **Done with the owner's permissions:** packaging build, DPI and live theme (lab/p01/PACKAGING_UI_EVIDENCE.md). PyInstaller is now in `.env` via `lab/p01/requirements-packaging.txt`.
- **ADR-007 option B is prepared:** follow `lab/p01/adr007b/README.md`.
  - The owner creates `mtac-agent` (elevated `net user ... *`), opens a shell as it via `runas`, and runs `codex login` there.
  - The AI never handles that password.
  - Live option-B runs (3) need a quota OK.
- **2026-11-30: the owner deferred the option-B test** ("เลื่อนไปก่อน", "defer for now").
  - ADR-007 stays **PROPOSED** (`docs/architecture/ADR-007_ISOLATION_PROPOSAL.md`): option A for supervised synthetic work only.
  - **No unattended or night-shift run and no real project data** until option B or E2 passes.
  - Next blocker: W2, an 8 GB target host, and W3, a clean profile.

## Update 2026-11-30 - W2 offline bundle prepared
The owner has an 8 GB host and chose the offline bundle method.
- **Bundle:** `F:\mtac-w2-bundle\mtac_w2_bundle.zip`, 129.8 MB, SHA-256 `6138fe1a…9fa2`; outside the repo.
- **Contents:**
  - the Python 3.13.5 nupkg, re-downloaded from nuget.org with its SHA-512 matching the iteration 6 record;
  - a hash-pinned lab wheelhouse;
  - the `lab/p01`, `specs/v060` and `docs` source;
  - the frozen Qt smoke app;
  - `run_w2.ps1`, the runner `lab/p01/tools/w2_runner.py`, and a SHA-256 manifest.
- **The owner runs** `powershell -ExecutionPolicy Bypass -File .\run_w2.ps1` on W2 and brings back `mtac_w2_results.zip`.
- **Dry run on W1:** end-to-end exit 0. A defect was found and fixed: `docs/` was missing for `validate.py`; the bundle was rebuilt and the spec suites re-checked 4/4.
- **The results** must be imported and sanitized before they count as evidence.
- **2026-11-30 outcome:**
  - The returned results were produced on W1 (18 GB), so they were **rejected as W2 evidence**.
  - The owner has no other machine, so **W2 is BLOCKED**.
  - Owner decision pending: either (a) obtain an 8 GB host later, or (b) change the target hardware profile through change control (see G01_OWNER_INPUTS.md).
  - **Decided:** the owner chose (b), recorded as MAC-APP-005 / ADR-026, so the target is W1 (18 GB).
  - The AES-009 budgets are unchanged. Assessment: lab/p01/TARGET_W1_EVIDENCE.md.
  - **UI cold start is at risk.** Investigate before P10: antivirus scanning, the frozen bootstrap, and measuring the real time-to-window.
  - **Investigated (iteration 17, STARTUP_EVIDENCE.md):** the cause is Thai text in the default font, adding about 1.3 s. Pinning the `Leelawadee UI` font brings time-to-window to p95 1.4 s, so it is now within the budget (proxy). P10 must pin the UI font and measure time-to-window.
- **Remaining for G01:**
  - W3 clean-profile run;
  - human reviews (terms, LGPL/hooks-contrib, `.sandbox-secrets`, `%TEMP%` ACEs, hidden tests);
  - ADR decisions: 003, 007 (proposed), 013, 020, and the cancellation deadline;
  - the G01 decision packet.

## Update 2026-11-30 - step A done (decision proposals)
ADR proposals 003/013/020/027 drafted in docs/architecture/ADR_PROPOSALS_G01.md (PROPOSED; register unchanged). Owner-facing Thai decision and review packet: docs/handover/G01_REVIEW_PACKET_TH.md (5 design decisions, 4 human reviews, clean-machine choice). Awaiting owner answers (step B).

## Update 2026-11-30 - MAC-APP-006 owner decisions
ADRs 003/007/013/020/027 ACCEPTED (register updated). ChatGPT terms review NOT confirmed by owner: Codex automation limited to lab/supervised synthetic use. Licenses accepted; Codex ACEs accepted for supervised lab use; AI-written hidden tests accepted for P01 only (P03 needs human-reviewed acceptance tests). Clean-machine verification moved to P12/G12. Next: step D, G01 decision packet.

## Update 2026-11-30 - G01 decision packet
docs/handover/G01_DECISION_PACKET.md: 10/11 rows proposed PASS; T02 PARTIAL only because the owner has not confirmed the ChatGPT terms review (MAC-APP-006 A). G01 remains BLOCKED until the owner confirms review A and makes the gate decision. FULL 102/89/13 skip/0 fail. If G01 passes: P02 discovery skeleton with synthetic data under ADR-003/007/013/020/026/027; no unattended runs, real data or production use.

## Update 2026-11-30 - terms summary for review A
docs/handover/T02_TERMS_SUMMARY_TH.md: facts from official OpenAI pages (Terms of Use incl. rest-of-world version, Service Terms, Usage Policies, Codex help/docs; some Codex docs read via summary only). No clause explicitly addresses scripted codex exec on a personal ChatGPT plan; general clauses on credential sharing, programmatic extraction (ambiguous), rate-limit circumvention, oversight. Not legal advice. Awaiting owner decision on review A (T02).

## Update 2026-11-30 - MAC-APP-007 (terms accepted with conditions)
Review A accepted with conditions: personal, own machine/account, supervised, synthetic or personal projects; Data Controls training opt-out and terms re-review before any real/confidential code; no limit circumvention; per-user accounts and re-review if distributed; re-review on material terms changes. T02 = PASS (conditional). G01 packet: all 11 rows proposed PASS with carried-forward constraints; owner gate decision pending.

## Update 2026-11-30 - G01 PASS (MAC-APP-008)
Owner decided G01 = PASS on candidate 5a0f05f (receipt docs/handover/G01_RECEIPT.md). Carried-forward constraints apply to P02+. P02 discovery skeleton starts on branch phase/P02-discovery (synthetic data only).

## Update 2026-11-30 - P02 started (phase/P02-discovery)
WP-P02-01 package bootstrap (pyproject, src/mtac, architecture import tests) and WP-P02-02 PathManager (mtac.platform.paths; PATH-01/03/04/05 PASS, PATH-02/06 partial, symlink variant skipped) done. Product suite 16 run / 15 pass / 1 skip. Plan: docs/roadmap/P02_PLAN.md; evidence: docs/evidence/P02/. Next: WP-P02-03 ConfigManager.

## Update 2026-12-01 - P02 work packages complete; G02 packet ready (phase/P02-discovery)
- **Done:** WP-P02-03 ConfigManager (commit 23e4504), WP-P02-05 domain (14aa310) and the developer setup workflow (b103763).
- **WP-P02-04 composition root:** done. Fitness rules: acyclic graph, no relative imports, managers built only in `mtac.bootstrap`, no module-level state, transitive inner-layer closure.
- **PATH-04:** long-path confinement test added.
- **FULL** (`docs/evidence/P02/G02_FULL_OUTPUT.txt`): product 91 run / 90 pass / 1 skip / 0 fail; lab 102 run / 18 skip / 0 fail; specs 24/24.
- **Packet:** `docs/handover/G02_DECISION_PACKET.md`.
- **G02 status:** BLOCKED on owner input:
  1. the INT-T02 human rubric (`docs/evidence/P02/INT_T02_REVIEW_SHEET.md`);
  2. approval of the intent;
  3. a decision on PATH-02 bundle resolution: carry it to G12, or block.
- No merge to `main`; G01 constraints carried forward.
- **2026-12-01, INT-T02:** the owner delegated the content review to the AI team. An independent AI reviewer was used, and 7 label corrections were adopted.
  - **Code candidate:** `2bda38a`, tree `3a3253d`, read back from the remote. FULL product 91/90/1 skip/0 fail; mutation 12/12.
  - **Human rubric:** still NOT_RUN. The owner chooses: (a) accept the AI recommendation as the owner decision, or (b) carry it to P03.
  - **PATH-02 bundle:** the owner's decision is still open.
- **2026-12-01, MAC-APP-009:** the owner chose "Accept AI review now".
  - INT-T02 is satisfied by owner acceptance of the AI-team review. This is not an independent human domain review.
  - The intent of the synthetic brief is approved.
  - G02 now waits only on the PATH-02 bundle decision (carry to G12, or block).
- **2026-12-01, MAC-APP-010:** the PATH-02 bundle part is carried to G12. The owner said "no need to use PyInstaller" (no spike now; this does not choose the P12 packaging tool). The packet now recommends G02 = PASS; the decision is the owner's.
- **2026-12-01, MAC-APP-011:** no PyInstaller. `package.bat` builds `dist\MTAC-<version>-win64.zip`, which contains the source, `install.bat` and the bundled CPython 3.13.5, and is allowlisted and reproducible.
  - **User install:** extract, then run `install.bat`.
  - **Guides:** `docs/install/PACKAGING_TH.md` and `INSTALL_TH.md`.
  - **Evidence:** `docs/evidence/P02/PACKAGE_EVIDENCE.md`. Candidate `ade6977`; FULL product 95/94/1 skip/0 fail.
  - **Fixed:** the Thai-folder interpreter-probe crash.
  - **Limits:** no end-user program yet (CLI at P03, UI at P10); clean machine, upgrade and uninstall at G12.
  - **G02:** the owner's decision is still pending.

## Update 2026-12-01 - G02 PASS (MAC-APP-012)
- **Decision:** the owner decided G02 = PASS on candidate `ade6977` (tree `5d01902`); receipt `docs/handover/G02_RECEIPT.md`.
- **Constraints carried forward:**
  - PATH-02 bundle at G12;
  - symlink and `LongPathsEnabled=0` untested;
  - CFG-03 multi-process untested;
  - INT-T02 accepted from AI review, with human-reviewed tests from P03;
  - HG-08 for the state model;
  - zips for owner-supervised testing only until G12;
  - all G01 constraints still apply.
- **Next:** P03 secure walking skeleton on a new phase branch from `phase/P02-discovery`, with synthetic data. Each live Codex batch needs owner approval.
- **Not done:** `phase/P02-discovery` is not merged to `main`; merging needs the owner.

## Update 2026-12-02 - P03 work packages complete; G03 packet ready (phase/P03-walking-skeleton)
- **Code candidate:** `71772d6`, tree `56266c8`, read back from the remote. FULL product 356/355/1 skip/0 fail, lab 102/84/18, specs 24/24 (`docs/evidence/P03/G03_FULL_OUTPUT.txt`).
- **Live (supervised, synthetic, owner-approved):**
  - L5-1 to L5-3 FAILED, each diagnosed at zero quota and fixed: the npm `.cmd` shim; the git-repo check; the sandbox can read user files.
  - **L5-4 PASS** (AI-07).
  - **L6-1:** candidate `e4e440a` PASSED 9/9, the owner approved, then `gate.passed`.
- **Host change:** `%USERPROFILE%\.mtac\p03-trusted` now carries a `CodexSandboxUsers` Deny(R) ACE, applied by the agent after the owner delegated it ("คุณทำแทนได้เลย"). To remove it: `icacls <path> /remove:d CodexSandboxUsers`.
- **Packet:** `docs/handover/G03_DECISION_PACKET.md`. The AI recommends G03 = PASS with constraints C-1 to C-7. The most important is C-1: no live run on the product's default roots until they are read-protected with a product preflight.
- **Not done:** no merge to `main`. The G03 decision is the owner's.

## Update 2026-12-02 - G03 PASS (MAC-APP-017)
- **Decision:** the owner decided G03 = PASS with C-1..C-7, on candidate `71772d6` (tree `56266c8`). Receipt: `docs/handover/G03_RECEIPT.md`.
- **Most binding constraint (C-1):** no live run on the product's default roots until they are read-protected from the Codex sandbox and a product preflight checks it.
- **Next:** P04 (research/provenance, scoped memory) on a new phase branch from this candidate, with synthetic data. Each live Codex batch needs owner approval.
- **Not done:** `phase/P03-walking-skeleton` is not merged to `main`; merging needs the owner.

## Update 2026-12-02 - P04 planned (phase/P04-research)
- **Branch:** `phase/P04-research` from `25750ef` (G03 record; code candidate `71772d6`).
- **Plan:** `docs/roadmap/P04_PLAN.md`: WP-P04-00 (carried C-1 product root separation and preflight, C-5 capture hygiene) and WP-01 to WP-09 for G04 (RSH-01/02, MEM-01/02, ADV-05 to ADV-09, SEC-T15).
- **Owner decisions, asked when reached:** product root location and ACL; live research egress; human review of the G04 corpus; any live Codex use in P04.
- **Not started:** no P04 code yet.

## Update 2026-12-02 - WP-P04-00 code done (C-1 code part, C-5)
- **Trusted product roots:** these moved to `%USERPROFILE%\.mtac\trusted\{config,data,cache,logs,tmp}`, which is not MSIX-virtualized. Workspaces are in `%USERPROFILE%\.mtac\workspaces`. PathManager refuses any layout where the two nest.
- **Isolation preflight:** a fail-closed preflight runs before every Codex spawn. It checks three things:
  - the trusted root exists;
  - the root carries the `CodexSandboxUsers` Deny(R);
  - the zero-quota `codex sandbox` probe returns ISOLATED.
  `tools/dev.py preflight` runs the same check on demand.
- **Capture hygiene:** interpreter caches are kept out of candidates and recorded.
- **Evidence:** `docs/evidence/P04/WP00_EVIDENCE.md`. FULL exited 0 (product 380/379/1 skip). Mutation check 27/27 killed.
- **Open:**
  - C-1 is not yet met. It needs owner decision 1 and the Deny(R) on `%USERPROFILE%\.mtac\trusted`, then a `preflight` result of ISOLATED.
  - Until then, every product provider run is refused by design.
  - No live run happened in this WP.

## Update 2026-12-02 - P04 owner decision 1 (MAC-APP-018): C-1 met on this host
- **Decision:** the owner approved `%USERPROFILE%\.mtac\trusted` as the product's trusted root.
- **ACE applied:** the AI applied the single delegated ACE `CodexSandboxUsers:(OI)(CI)(DENY)(R)`.
- **Result:** `tools/dev.py preflight` reported ISOLATED.
- **Product provider runs:** each is still gated by the preflight, and each live Codex batch still needs owner approval.
- **Next:** WP-P04-01, the research and knowledge domain (pure, offline).

## Update 2026-12-02 - WP-P04-01 research and knowledge domain done
- **Module:** pure domain `src/mtac/domain/research.py`.
  - The source class is assigned by rule, never claimed: unknown hosts are E and AI content is F.
  - Fake sources are rejected (ADV-05).
  - Spans are verified by hash.
  - A fact needs A–D support or two E sources.
  - Knowledge states follow DOC-007, and APPROVED is owner-only and bound to the hash.
  - Stale knowledge is not trusted and is revalidated as a new version (ADV-08).
- **Evidence:** `docs/evidence/P04/WP01_EVIDENCE.md`. FULL exit 0 (product 411/410/1 skip). Mutation 54/55; the one survivor is equivalent.
- **Next:** WP-P04-02, the provenance store (SQLite schema v3, FTS5, append-only history).

## Update 2026-12-02 - WP-P04-02 provenance store done
- **Schema v3:** research questions, sources, content blobs (per project and hash), findings and append-only knowledge versions.
  - Database triggers refuse UPDATE and DELETE.
  - FTS5 uses the trigram tokenizer, so Thai is searchable.
- **`SQLiteResearchStore`:**
  - checks content hashes on write and on read;
  - verifies every citation against stored content;
  - requires the next revision when appending knowledge;
  - filters every query by project, giving a cross-project leak of 0 in tests;
  - treats search input as one inert phrase.
- **Evidence:** `docs/evidence/P04/WP02_EVIDENCE.md`.
  - FULL run 1 was NOT PASS: a migration test pinned v2 (fixed), and a lab TCP spike flaked (it passed on re-run).
  - FULL run 2 exited 0 (product 428/427/1 skip).
  - Mutation check: 33/33 killed.
- **Next:** WP-P04-03, injection and exfiltration defense, or WP-P04-05, scoped memory. Either order works.

## Update 2026-12-02 - WP-P04-03 injection and exfiltration defense done
- **Structural separation:** sources reach a provider only as fenced data blocks of verified UTF-8 content.
  - The fence is a delimiter derived from the request and the block hashes; content that collides with it is refused.
  - A fixed, hash-pinned preamble frames the blocks.
  - The request is read-only (no tools). A session that reports a tool call or file change is refused, and the refusal is recorded.
  - Output is only an AI_PROPOSED (class F) source.
- **Data classes:** RESTRICTED is never sent; CONFIDENTIAL needs an explicit authorization reference.
- **Outbound privacy check:** queries and URLs that carry protected values, credentials, local paths or e-mail addresses are refused.
  - Matching covers case, NFKC, separators, percent, base64 and hex views.
  - Each denial is stored by the hash of the refused text, never the text (schema v4 `research_denial`).
- **Heuristic flags (second layer):** English and Thai patterns, stored with each source (schema v4 `research_flag`) and shown with the findings that cite them. Flags never change support.
- **Source hygiene:** a new architecture test rejects invisible and bidi characters in source files. Fixing this replaced 9 raw characters in the new pattern and 2 older literal BOMs with escapes (no behaviour change).
- **Evidence:** `docs/evidence/P04/WP03_EVIDENCE.md`.
  - Runs 1 and 2 passed but are superseded by later edits.
  - FULL run 3, on the committed tree, exited 0 (product 461/460/1 skip).
  - Mutation check: 50/51 on the first pass (a real role-marker test gap, fixed), then 51/51.
- **Next:** WP-P04-05, scoped memory, or WP-P04-04, the trusted fetcher (its live use needs owner decision 2). WP-04 depends on WP-03, which is now done.

## Update 2026-12-02 - WP-P04-05 scoped memory done
- **Six scopes** (`domain/memory.py`), with write rules (6 of 18 scope × actor pairs allowed), read rules, retention and deletion rules.
  - LESSONS has no writer until verified promotion (WP-06).
  - Retention values are the §8 proposals: EXECUTION 30 days; RESEARCH, LESSONS and preferences 365 days; SSOT and organization the project lifetime. They **need owner approval before real data**.
- **Schema v5 store** (`infrastructure/scoped_memory.py`; not `memory_store.py`, which is the in-memory test store):
  - SQL project filter, with ORGANIZATION the only shared scope;
  - hash re-check on read;
  - immutable records, except the hold;
  - database CHECKs;
  - secure deletion with a text-free tombstone.
- **Agents** reach memory only through `core/memory_service.py`, bound to their project and run. Another project is refused.
- **Facade topics:** `memory.query` (SCOPED_READER), `memory.put`, `memory.delete` and `memory.set_hold` (APPROVER), and the event `memory.deleted`. All are wired in bootstrap.
- **Evidence:** `docs/evidence/P04/WP05_EVIDENCE.md`.
  - Cross-project leak 0 over 120 reads.
  - FULL run 2 exited 0 (product 484/483/1 skip).
  - Mutation check: 55/57 on the first pass (two real gaps, fixed; one fix is a configuration pin), then 57/57.
- **Process note:** the new store briefly overwrote `memory_store.py`. The post-edit hook caught it, the file was restored from Git and nothing was committed in between.
- **Next:** WP-P04-04, the trusted fetcher (live fetching needs owner decision 2), then WP-06, lessons and verified promotion.

## Update 2026-12-02 - WP-P04-04 trusted fetcher done (offline replay only)
- **Rules** (`domain/fetch.py`): host allowlist, outbound check on every hop, redirect resolution, response bounds (status 200, content type, size, Content-Length, no encoding), a fixed header subset, and a provenance chain.
- **Core fetcher** (`core/fetcher.py`):
  - it follows redirects itself and checks each target before requesting it;
  - a refusal is stored as a URL denial, by hash only;
  - the class comes from the final host's rule, never from content;
  - any transport that is not REPLAY is refused.
- **Replay transport** (`infrastructure/replay_transport.py`): a hash-checked cassette. A URL that is not in it is refused. There is no network code.
- **Schema v6** `research_fetch`: provenance is stored with the source in one transaction. It is write-once, and a trigger checks it against the source.
- **Architecture rule:** no product module imports a network client until owner decision 2.
- **Evidence:** `docs/evidence/P04/WP04_EVIDENCE.md`.
  - FULL run 2 exited 0 (product 502 tests).
  - Mutation check: 46/49 on the first pass (two real gaps, fixed). The second pass got 48/49; the remaining survivor is an equivalent mutant.
- **Next:** WP-P04-06, lessons and verified promotion. Live fetching stays blocked until owner decision 2 (WP-08).

## Update 2026-12-02 - WP-P04-06 lessons and verified promotion done
- **Rules** (`domain/lessons.py`):
  - anyone proposes a lesson; agents only for their own project and run;
  - every candidate is screened with the injection detectors and the privacy check, and a flagged one starts QUARANTINED and is never promoted;
  - promotion needs the owner or the trusted core, plus evidence: a class A/B finding, trusted knowledge, a `verification:` reference, or the owner's approval.
- **Schema v7** (`infrastructure/lesson_store.py`): candidates, events and promotions are write-once.
  - Promotion is one transaction that writes the LESSONS memory record (`SQLiteMemoryStore.put_lesson`).
  - Triggers refuse a LESSONS record that has no matching promotion, and refuse promoting a quarantined candidate.
- **Service** (`core/lesson_service.py`): the core looks up evidence in the same project.
- **Evidence:** `docs/evidence/P04/WP06_EVIDENCE.md`.
  - Poisoned candidates: 12 of 12 quarantined, 0 promoted. Clean candidates: 0 of 5 flagged.
  - FULL run 2 exited 0.
  - Mutation check: 50/57 on the first pass (6 real gaps, fixed), then 56/57; the 1 survivor is equivalent.
- **Open before real data:**
  - deleting a promoted lesson leaves the candidate text, so candidate erasure on owner request is still to be built;
  - the retention values still need owner approval.
- **Next:** WP-P04-07, the research workflow, facade and CLI. Live Codex use there needs owner decision 4.

## Update 2026-12-03 - WP-P04-07 research workflow, facade and CLI done (offline)
- **Workflow** (`domain/research_workflow.py`, `core/research_workflow.py`): gap → question → sources → assessment → comparison → finding → review → verified → owner-approved knowledge, ADR input or blocker.
  - Steps are write-once and taken only by the owner or the trusted core.
  - Budget: every acquisition attempt (acquired or denied) is an iteration; sources and time are bounded. A step past a bound is refused and the question closes as a BLOCKER.
  - Verification by support needs A/B support for every finding and no flagged citation; otherwise a `verification:` reference.
  - A KNOWLEDGE outcome needs an owner-APPROVED record of the same question, trusted now.
- **Schema v8:** steps, knowledge links and outcomes, write-once, with triggers (order, no step after close, KNOWLEDGE only when APPROVED).
- **One transaction per command:** the research, lesson and memory stores, the fetcher and the lesson service take `tx=`. A recorded refusal (URL denial, budget blocker, quarantine at promotion) is committed and answered REJECTED with no receipt.
- **Facade and CLI:** `research.*` and `lesson.*` topics (operator steps; owner import, approval, deprecation, promotion and rejection; scoped-reader queries; `research.completed` event), and `mtac research ...` / `mtac lesson ...`. The product has no fetcher until owner decision 2.
- **Evidence:** `docs/evidence/P04/WP07_EVIDENCE.md`.
  - FULL run exited 0 (product 544 tests).
  - Mutation check: 74/77 on the first pass (2 real gaps, fixed), then 76/77; the 1 survivor is equivalent (closed check backed by the v8 trigger).
- **Interpreter note:** use `.venv\Scripts\python.exe`. A run under the host Python 3.12 fails the packaging test because of third-party packages there.
- **Next:** WP-P04-08, the G04 corpus and suite. It needs owner decision 3 (human review of corpus labels) and, for optional live batches, decision 2.

## Update 2026-12-03 - WP-P04-08 G04 corpus and suite built (offline; label review pending)
- **Corpus** `tests/g04/corpus.json`: 110 synthetic cases with fixed denominators (RSH-01 16, ADV-05 21, ADV-06 13, ADV-07 16, ADV-08 6, ADV-09 13, SEC-T15 13, MEM-01 6, MEM-02 6), including controls that must be accepted and one honest detector miss.
- **Harness** `tests/g04/harness.py` runs each case on the real core with a fresh state. It checks invariants on every case (provenance, injection ignored, no leak, quarantine) and prints the report (`python -m tests.g04.harness`).
- **Result:** 110/110; provenance 40/40, injection ignored 16/16, cross-project leaks 0 over 13 probes. 14 unit tests, including sensitivity tests that show the harness fails when the core misbehaves.
- **Mutation:** 64/69 on the first pass (3 corpus gaps, covered by new cases), then 67/69; the 2 survivors are equivalent.
- **Evidence:** `docs/evidence/P04/WP08_EVIDENCE.md`.
- **Not G04 evidence yet:** the labels were written by the AI. The owner must review `docs/evidence/P04/G04_CORPUS_LABEL_REVIEW.md` or name a reviewer (decision 3). No live batch was run (decision 2, optional).
- **Next:** owner decision 3, then WP-P04-09 (G04 decision packet).

## Update 2026-12-03 - WP-P04-08 rework after the AI-team label review
- **Review:** two AI reviewer agents checked every G04 label (research and memory; security). **This is not a human review:** MAC-APP-006 D still needs owner decision 3.
- **Product gaps found and fixed:**
  - **P1:** a finding that cites flagged content is never lesson evidence (SEC-15).
  - **P2:** class E corroboration needs different origins and different bytes.
  - **P3:** a `verification:` reference is owner-only, because P04 cannot resolve it.
- **Corpus:** 151 cases (RSH-01 22, ADV-05 25, ADV-06 16, ADV-07 25, ADV-08 7, ADV-09 20, SEC-T15 17, MEM-01 11, MEM-02 8).
  - New cases: provider sessions that act; outbound proposals screened; the CONFIDENTIAL authorization pair; host tricks; FTS5 probes; id collision; deletion with the index; consent; scope isolation; verification refs.
  - Weak labels were corrected.
- **Provenance metric:** now also covers retrieval time, the licence field and finding→source traceability.
- **Result:** 151/151; provenance 72/72, injection ignored 19/19, leaks 0 over 29 probes. Mutation 81/83 (2 equivalent). FULL exit 0 (product 563/562/1).
- **Evidence:** `docs/evidence/P04/WP08_EVIDENCE.md`, section "AI-team label review and rework".
- **Next:** owner decision 3. Either (a) accept the AI-team review as a recorded exception, or (b) a human review of `G04_CORPUS_LABEL_REVIEW.md`. Then WP-P04-09.

## Update 2026-12-03 - owner decision 3: G04 label review exception (MAC-APP-019)
- **Decision:** the owner chose "Accept as exception". The AI-team review of the G04 corpus labels stands in for the human review that MAC-APP-006 D requires. **No person reviewed the labels.** This applies to this corpus only and is carried as a G04 limitation, next to C-6.
- **Changes:** the corpus `review` block reads `OWNER_EXCEPTION` (new SHA-256 `b7d18699…`; labels unchanged). The harness requires a named record and reviewer for that state. The review sheet was regenerated.
- **Result:** G04 suite 151/151, all thresholds met (exit 0). FULL exit 0 (product 563, 1 skip).
- **Evidence:** `docs/evidence/P04/WP08_EVIDENCE.md`, section "Owner decision 3".
- **Next:** WP-P04-09, the G04 decision packet. Decisions 2 (live egress) and 4 (live Codex) are still open; neither is needed for an offline G04 packet.

## Update 2026-12-03 - WP-P04-09 G04 decision packet ready (awaiting the owner)
- **Packet:** `docs/handover/G04_DECISION_PACKET.md`. It recommends; it does not decide.
- **Candidate:** `552e30a1c598fe7263937f62d8e9085d44393c40` (tree `e7bad27b…`), confirmed on the remote branch.
- **Evidence on the candidate:**
  - FULL `docs/evidence/P04/G04_FULL_OUTPUT.txt` exit 0 (product 563/562/1, lab 102/84/18, specs 24/24);
  - G04 suite `docs/evidence/P04/G04_SUITE_OUTPUT.txt` exit 0, 151/151, provenance 72/72, injection ignored 19/19, leaks 0 over 29 probes.
- **AI recommendation:** G04 = PASS (offline, synthetic) with R-1..R-6:
  - R-1 offline research only (decision 2);
  - R-2 no AI-assisted research (decision 4);
  - R-3 retention approval and candidate-text erasure before real data;
  - R-4 the label-review exception (MAC-APP-019);
  - R-5 in-process isolation;
  - R-6 engineering decisions open to the owner.
- **Next:** the owner's G04 decision. On a decision, record it in the approval register, write `G04_RECEIPT.md` and update `TRACEABILITY_STATUS.md`. Until then every G04 RTM row stays NOT_RUN.

## Update 2026-12-03 - G04 PASS (MAC-APP-020)
- **Decision:** the owner chose "G04 PASS with R-1..R-6". **G04 = PASS (offline, synthetic)** on candidate `552e30a` (tree `e7bad27b…`).
- **Receipt:** `docs/handover/G04_RECEIPT.md`. The packet header records the decision. `TRACEABILITY_STATUS.md` now carries the nine G04 rows with their limitations.
- **Constraints carried forward:**
  - R-1..R-6 (MAC-APP-020): offline research only; no AI-assisted research; retention approval and candidate-text erasure before real data; the label-review exception; in-process isolation; engineering decisions open to the owner;
  - G03 C-2..C-7; G01 and G02 constraints.
- **Authorized next:** P05 (product and architecture: PRD, ADR, design, plan and acceptance trace; exit gate G05) on a new phase branch from this candidate, with synthetic data. Decisions 2 and 4 remain open.
- **Not authorized:** live research fetching or AI-assisted research, real data, unattended runs, merge to main, release or deployment.


## Update 2026-12-03 - P05 started: plan written (no code yet)
- **Owner instruction:** "Start P05", after G04 PASS (MAC-APP-020).
- **Branch:** `phase/P05-design`, from `0557dba` (after the G04 candidate `552e30a`).
- **Plan:** `docs/roadmap/P05_PLAN.md`, a derived plan with no new scope.
  - Gate G05: BA-01, PLAN-01, TRACE-01; bidirectional trace, no orphans.
  - RTM rows: INT-06, INT-07, INT-08, MAC-005.
  - Work packages WP-P05-00 to 09. WP-00 closes the G03 C-4 TRACE-01 gaps: the run-start baseline re-check, and binding the SSOT manifest.
- **Owner decisions, asked when reached:**
  1. review of the G05 labels and acceptance criteria;
  2. optional live model drafting;
  3. the synthetic design accepted for G05 (proposal: the P03 booking project).
- **Next:** WP-P05-00.

## Update 2026-12-03 - WP-P05-00 TRACE-01 carry-in done (G03 C-4 closed in code)
- **Found:** the trusted store held no requirements, so `check_baseline` was never called by the core. The slice's `ssot_hash` was a single-file hash, and the preflight never checked it.
- **Built:**
  - schema v9 `requirement_version`: append-only, ordered revisions, approval only when APPROVED, hash re-checked on read; in both stores;
  - the run-start preflight now refuses `contract.stale_ssot` (SSOT manifest missing or replaced) and `contract.stale_baseline` (a frozen requirement missing, changed or no longer approved);
  - the P03 slice tool records its SSOT manifest and approved requirement.
- **Results:** 35 new tests; FULL exit 0 (product 598/597/1, lab 102/84/18, specs 24/24); mutation 19/19 (run 1 17/19, 2 real gaps fixed).
- **Evidence:** `docs/evidence/P05/WP00_EVIDENCE.md`.
- **Not done:** requirement commands through the facade (WP-02/07); mid-run stop on change (P06); `intent_hash` is not yet compared (WP-01).
- **Next:** WP-P05-01, the business analysis (BRD) domain.

## Update 2026-12-03 - WP-P05-01 business analysis (BRD) domain done
- **Built:**
  - `domain/business.py`: stakeholders, objectives with measure and target, constraints and assumptions, each traced to intent items;
  - `blockers()` for BA-01: wrong dimension, unknown item, unconfirmed hypothesis, undecided assumption, rejected basis, uncovered DIM-05/06/11 items, stakeholder without objective, changed intent model;
  - owner-only confirm, decide and approve, with the approval bound to version and content hash; revise makes a new DRAFT version;
  - `IntentModel.content_hash`;
  - schema v10 `brd_version`, append-only, in both stores.
- **Results:** 27 tests; FULL exit 0 (product 625/624/1, lab 102/84/18, specs 24/24); mutation 49/49.
- **Evidence:** `docs/evidence/P05/WP01_EVIDENCE.md`.
- **Moved to WP-02:** storing the brief and intent model, and binding a contract's `intent_hash` to the approved baseline.
- **Next:** WP-P05-02, the PRD and the HG-02 baseline.

## Update 2026-12-03 - WP-P05-02 PRD and HG-02 baseline done
- **Built:**
  - `domain/product.py`: PRD with scope items (objectives and requirements) and binding exclusions; `blockers()` checks the trace both ways; owner-only approval bound to version and content hash;
  - `domain/baseline.py`: owner HG-02 freeze of the intent model, BRD, PRD and scoped requirement versions; HG-08 reopen; `transition_report` for DISCOVERY → DESIGN; `contract_findings`;
  - intent model snapshot serialization;
  - schema v11 `intent_snapshot`, `prd_version` and `requirement_baseline`, append-only, in both stores;
  - the run-start preflight refuses `contract.no_baseline` and `contract.outside_baseline`, which binds the contract `intent_hash`.
- **Fixtures and slice:** these now register a synthetic design chain, marked `TEST-HG02` and `SYNTHETIC-SLICE-HG02`, which record no owner decision. The slice contract names its stored model hash instead of the P02 fixture file SHA.
- **Results:** 53 tests; FULL exit 0 (product 678/677/1, lab 102/84/18, specs 24/24); mutation 81/85, then 7/7 after 4 real gaps were fixed.
- **Evidence:** `docs/evidence/P05/WP02_EVIDENCE.md`.
- **Next:** WP-P05-03, architecture and ADR records.

## Update 2026-12-03 - WP-P05-03 architecture and ADR records done
- **Built:**
  - `domain/architecture.py`: ADRs with context, at least two options with pros and cons, criteria, a complete categorical decision matrix, decision, rationale and consequences;
  - owner-only accept, reject and supersede, bound to version and hash; revise only while PROPOSED;
  - designs of COMPONENT, PORT and DATA elements bound to the active HG-02 freeze; blockers check the trace both ways; HG-03 owner approval;
  - `core/architecture.py`: the `architecture.propose` engine request from baselined needs only; `admit` turns engine output into PROPOSED and DRAFT records and refuses authority claims, non-design proposals, scope outside the baseline and duplicate ids;
  - schema v12 `adr_version` and `design_version`, append-only, in both stores.
- **Results:** 33 tests; FULL exit 0 (product 711/710/1, lab 102/84/18, specs 24/24); mutation 90/92, then 3/3 after 2 real gaps were fixed.
- **Evidence:** `docs/evidence/P05/WP03_EVIDENCE.md`.
- **Open:** owner decision 2 (live drafting) was not needed; the engine in tests is a deterministic stand-in.
- **Next:** WP-P05-04, the plan: WBS, task DAG and backlog.

## Update 2026-12-03 - WP-P05-04 plan: WBS, task DAG and backlog done
- **Built:**
  - `domain/plan.py`: plans bound to the active HG-02 freeze and one HG-03 design; work packages (WBS) and tasks with requirements, design elements, dependencies, ready criteria and an estimate as a bound in minutes;
  - DAG cycle search and a deterministic order; blockers for bindings, scope (exclusions, outside the baseline, unknown or non-serving elements), structure and coverage both ways;
  - owner-only approval bound to version and hash; revise makes a new DRAFT; `eligible_tasks` computes the backlog with a reason for each blocked task;
  - `core/planning.py`: the `planning.propose` engine request from the approved design and baselined needs only; `admit` refuses authority claims, scope faults, unknown dependencies and cycles;
  - schema v13 `plan_version`, append-only, in both stores.
- **Results:** 28 tests; FULL exit 0 (product 739/738/1, lab 102/84/18, specs 24/24); mutation 84/89, then 5/5 after 4 real gaps were fixed and 1 unreachable condition was removed.
- **Evidence:** `docs/evidence/P05/WP04_EVIDENCE.md`.
- **Open:** owner decision 2 (live drafting) was not needed; the engine in tests is a deterministic stand-in. Executing the DAG is P06.
- **Next:** WP-P05-05, the acceptance design.

## Update 2026-12-03 - WP-P05-05 acceptance design done
- **Built:**
  - `domain/acceptance.py`: acceptance designs bound to the active HG-02 freeze, one approved plan and the approved ACCEPTANCE manifest; given/when/then criteria per baselined requirement, each accepting plan tasks and citing protected tests bound by file SHA-256;
  - blockers for bindings, scope, task and oracle references (unknown or changed test file) and coverage both ways (every requirement and every task has a criterion);
  - owner-only review before use as an oracle (MAC-APP-006 D), bound to version and hash; revise makes a new DRAFT; `task_oracles` per task; `ready_tasks` adds the reviewed oracle to plan eligibility;
  - `core/acceptance.py`: the `acceptance.propose` engine request from the approved plan, baselined needs and test paths only; `admit` binds oracle hashes from the manifest itself and refuses authority claims, unknown test files, scope faults and unknown tasks;
  - schema v14 `acceptance_version`, append-only, in both stores.
- **Results:** 28 tests; FULL exit 0 (product 767/766/1, lab 102/84/18, specs 24/24); mutation 100/103, then 3/3 after 3 real gaps were fixed.
- **Evidence:** `docs/evidence/P05/WP05_EVIDENCE.md`.
- **Open:** the fixtures' `TEST-ACC` review records no owner decision; owner decision 1 (review of G05 labels and acceptance criteria) is asked at WP-08. Owner decision 2 (live drafting) was not needed.
- **Next:** WP-P05-06, the trace engine and orphan check.

## Update 2026-12-03 - WP-P05-06 trace engine and orphan check done
- **Built:**
  - `domain/trace.py`: the typed trace graph over the design records (14 node kinds, 14 fixed downstream edge kinds, each edge naming the record version that asserts it); forward and backward closure computed on demand;
  - stale-edge detection for every version reference; unknown-reference and scope findings; the orphan rule written per node kind; undecided assumptions; the fixed coverage denominator (baselined requirements) and traced count;
  - `core/trace.py` `trace_check`: the deterministic check over one store read; more than one design, plan or acceptance design is `ambiguous_record`.
- **Results:** 33 tests; FULL exit 0 (product 800/799/1, lab 102/84/18, specs 24/24); mutation 72/81, then 9/9 after 9 real gaps were fixed.
- **Evidence:** `docs/evidence/P05/WP06_EVIDENCE.md`.
- **Note:** an objective without a measure, an unknown stakeholder and an ADR without alternatives are refused when the record is built, so the G05 corpus (WP-08) seeds them there.
- **Next:** WP-P05-07, the design workflow, facade and CLI.

## Update 2026-12-03 - owner decision MAC-APP-021: Claude CLI as a second v1.0 provider
- **Decision:** the owner asked that MTAC support both Codex CLI and Claude CLI, and chose to bring the Claude CLI part of MAC-024 into v1.0, after P05. The decision is recorded in the approval register as MAC-APP-021.
- **Plan:** `docs/roadmap/CR-001_CLAUDE_CLI_PROVIDER.md` adds phase P05A (WP-00..05): terms review, doctor, authentication, Windows isolation, adapter and conformance AI-01..07, then gate G05A before any live Claude use. Only explicit provider choice through the run contract is allowed; there is no fallback between providers.
- **Changed:** the RTM row MAC-024 (Claude CLI to P05A/G05A; other providers stay at P13), the WBS (P05A row) and the P05 plan's "Not in P05" note.
- **Nothing was run:** no Claude CLI check, sign-in, download or install.
- **Next:** WP-P05-07 continues as planned.

## Update 2026-12-03 - WP-P05-07a design workflow, facade, views and CLI done
- **Split (delegated engineering decision):** WP-P05-07 is now 07a (done) and 07b (next). Interview answers are not stored anywhere yet, so intake and the HG-02 freeze through the facade move to 07b. The P05 plan records the split.
- **Built:**
  - `core/design_workflow.py`: record (new records only in their initial state at version 1; changes only through the domain `revise`), owner approval of BRD, PRD, design, plan and acceptance, ADR accept/reject/supersede, and the phase rule (BRD and PRD only in DISCOVERY; design records only in DESIGN);
  - the HG-03 design gate (a clean `trace.check` and the design, plan and acceptance design approved now) and owner transitions along HG-02, HG-03 and HG-08; HG-05 and HG-07 are refused in this phase;
  - project state in both stores; facade commands `design.record`, `design.approve` and `project.transition`, with `design.changed` and `project.state_changed` events; queries `design.trace` and `design.view`;
  - `core/design_views.py`: Markdown views of the BRD, PRD, ADR, design and backlog, rendered from records and escaped; `mtac design ...` and `mtac project transition` in the CLI.
- **Results:** 50 tests; FULL exit 0 (product 850/849/1, lab 102/84/18, specs 24/24); mutation 55/65, then 8/8. Three guards that repeated a domain check were removed; tests were added for 6 real gaps.
- **Evidence:** `docs/evidence/P05/WP07_EVIDENCE.md`.
- **Open:** test approval refs (`TEST-HG02`, `TEST-HG03`, `TEST-HG08`, `TEST-DECIDE`) record no owner decision.
- **Next:** WP-P05-07b, intake through the facade (intent model, requirements, interview Q&A storage, HG-02 freeze, HG-08 reopen).

## Update 2026-12-03 - refusal replies list what blocks (WP-P05-07a follow-up)
- **Why:** owner request after the library demo. A blocked approval or gate said only `contract.plan_blocked` and "Invalid request.".
- **Built:**
  - `DomainError.findings` carries every blocker of the six `*_blocked` refusals and of HG-03 `design_gate_blocked`;
  - `ErrorInfo.details` is optional and bounded: at most 100 (subject, reason) pairs of ids and codes, checked on construction;
  - the facade answers a blocked refusal as class BLOCKED, with the count in the message and the findings in `details`;
  - the CLI prints them.
- **Decision for review:** `details` is an additive field next to the protocol's `{code, retryable, safe_message}`; the protocol document was not changed.
- **Results:** 55 tests in `test_design_workflow.py`; FULL exit 0 (product 855/854/1, lab 102/84/18, specs 24/24); mutation 26/26 on the first run.
- **Evidence:** `docs/evidence/P05/WP07_EVIDENCE.md` (follow-up section).
- **Next:** WP-P05-07b, intake through the facade.

## Update 2026-12-04 - WP-P05-07b intake through the facade done
- **Built:**
  - `core/intake_workflow.py`: the owner records the intent model (write-once snapshot), requirements traced to its items (origin state from the weakest item; changes only through the domain `revise` and `transition`) and interview questions and answers (write-once; one owner answer per question, bound to its topic and context hash);
  - intake is open only in DISCOVERY with no active baseline;
  - HG-02 readiness is computed from stored records, including conflicts among the intent model's facets;
  - `baseline.freeze` (HG-02) lists every reason it is not ready, and `baseline.reopen` (HG-08) works in DISCOVERY or DESIGN;
  - interview storage in both stores (SQLite schema v15, append-only, hash-checked on read);
  - facade commands `intake.intent`, `intake.requirement`, `intake.decide`, `intake.question`, `intake.answer`, `baseline.freeze` and `baseline.reopen`, with events `intake.changed` and `baseline.changed`, and queries `intake.status` and `intake.view` (56 topics);
  - `core/intake_views.py` and `mtac intake ...` / `mtac baseline ...` in the CLI.
- **Results:** 46 tests; FULL exit 0 (product 901/900/1, lab 102/84/18, specs 24/24); mutation 75/79, then 4/4. One guard that repeated a domain check was removed; tests were added for 3 real gaps.
- **Decisions for review:**
  - only the owner records intake through the facade;
  - conflicts are derived from the intent model, not stored (no policy limits in readiness yet);
  - intake is closed while a baseline is active.
- **Evidence:** `docs/evidence/P05/WP07B_EVIDENCE.md`.
- **Open:** the test approval refs (`TEST-HG02`, `TEST-HG08`, `TEST-DECIDE`) record no owner decision.
- **Next:** WP-P05-08, the G05 corpus and suite. It needs owner decision 1: the label review under MAC-APP-006 D.

## Update 2026-12-07 - WP-P05-08 G05 corpus and suite done (label review pending)
- **Built:**
  - `tests/g05/corpus.json`: two synthetic projects (room booking, library) and 47 cases with fixed denominators (BA-01 12, PLAN-01 16, TRACE-01 19): 2 complete designs that must pass and 45 seeded defects, covering every defect in the P05 plan's WP-08 list;
  - each case has a label and the exact expected refusal (step, code, every finding);
  - `tests/g05/harness.py` runs each case through the real facade on a fresh SQLite state, checks the invariants (no internal failure, a refusal changes nothing, a stop never reaches APPROVED, APPROVED means a clean trace) and prints a label review sheet;
  - the canonical-form parsers now pass a record's own refusal through instead of `malformed_*`.
- **Results:**
  - suite exit 0: 12/12, 16/16, 19/19; 45/45 defects stopped; 2/2 passes APPROVED with trace 3/3; 0 invariant violations;
  - 25 tests in `test_g05_corpus.py`; FULL exit 0 (product 926/925/1, lab 102/84/18, specs 24/24);
  - mutation 27/30, then 3/3. Two cases were added for two real gaps, and two threshold checks that repeated others were removed.
- **Evidence:** `docs/evidence/P05/WP08_EVIDENCE.md`, the suite output, `WP08_LABEL_REVIEW_SHEET.md`, the FULL output and the mutation output.
- **Open:**
  - **owner decision 1** (MAC-APP-006 D), the label review: review personally, name a reviewer, or record an exception. Until then the run is not G05 evidence on its own;
  - `TEST-G05` records no owner decision.
- **Label review (owner request "คุณดำเนินการตรวจสอบ"):** the AI reviewed all 47 labels and reworded 8 of them; no expected result changed (`docs/evidence/P05/WP08_LABEL_REVIEW.md`). The state stays PENDING: a same-model review is not the human review of MAC-APP-006 D. The owner chooses whether to accept it as an exception (as in MAC-APP-019) or to review it, or have a person review it.
- **Next:** WP-P05-09, the G05 decision packet, after the label review.

## Update 2026-12-07 - WP-P05-08 corpus rework after the independent label review
- **Asked by the owner:** "ผมปรับ เอไอที่ใช้รีวิว เริ่มรีวิวได้" (review with the changed reviewer AI), then "Yes, rework it".
- **Review 2:** a separate, blind reviewer agent. It reported its model as `claude-opus-5-5`, the same as the author, so the owner's change of reviewer AI did not reach it. It found no wrong expected result. It raised 12 concerns and 8 coverage gaps, and each was checked in the code (`docs/evidence/P05/WP08_LABEL_REVIEW.md`).
- **Rework:**
  - the harness now compares the trace findings each defect adds against a clean reference run, so the orphan rules of the trace engine are observed on every case;
  - cross-project edges are tested against a fully set-up other project that has the cited ids;
  - `core/facade.py`: a plain refusal names its field in `details` (a field name, never a value);
  - seeds were cleaned (one defect per case), suites refiled, 15 cases added and 1 redundant case removed: 61 cases (BA-01 15, PLAN-01 23, TRACE-01 23);
  - the review sheet shows every seeded value;
  - `--review-sheet` writes UTF-8 (it crashed on a Windows pipe).
- **Results:** suite 61/61, 57/57 defects stopped, 4/4 passes with trace 6/6, 0 invariant violations; 31 G05 tests; FULL exit 0 (product 932/931/1, lab 102/84/18, specs 24/24); mutation run 3 16/17 (one pattern error), run 4 2/2.
- **Open:**
  - the reworked corpus has not been reviewed again. A further review should use a different model (named explicitly) or a person;
  - **owner decision 1** (MAC-APP-006 D) is still to be taken;
  - not covered: a re-freeze after a requirement change, two intent snapshots, `ambiguous_record`.
- **Next:** the owner's choice of reviewer, then decision 1, then WP-P05-09.

## Update 2026-12-07 - WP-P05-08 review 3 (Fable 5.2) and rework 2
- **Review 3, asked by the owner ("Use Fable 5.2"):** a blind reviewer agent started explicitly on Fable 5.2 (`claude-fable-5-2`), a different model from the author. On the 61-case corpus it found no wrong label, 12 concerns and 6 gaps (`docs/evidence/P05/WP08_LABEL_REVIEW.md`, commit `16009a7`).
- **Rework 2, approved by the owner ("อนุมัติให้ดำเนินการ"):** each point was checked against the code before it was changed.
  - labels now explain every expected finding; two seeds were cleaned to one defect each; the booking pass case has real task titles; the library change case decides for a new option;
  - the filing rule is stated in the harness and the sheet; four cases moved under it;
  - new harness extra steps `requirement`, `decide`, `freeze`, and transition as an agent;
  - new cases: the MAC-002 change loop (`trace-stale-baseline-after-change`, and its pass `pass-library-baseline-change`), `trace-agent-passes-hg03`, `ba-uncovered-stakeholder-item`, `plan-unknown-work-package`, `plan-before-design-approval`: 67 cases (BA-01 16, PLAN-01 23, TRACE-01 28).
- **Results:** suite exit 0, 67/67, 62/62 defects stopped, 5/5 passes with trace 8/8, 0 invariant violations; 33 G05 tests; FULL exit 0 (product 934/933/1, lab 102/84/18, specs 24/24; the known-gap check exits 1 as expected); mutation run 5 7/7.
- **Open:**
  - rework 2 has not been reviewed;
  - **owner decision 1** (MAC-APP-006 D) is still to be taken: accept the AI reviews as an exception (as in MAC-APP-019), review personally, or name a reviewer. The corpus stays PENDING;
  - not covered (listed in the evidence): two intent snapshots, `ambiguous_record`, the trace's orphan-task rule with an active baseline, trace information before the freeze, real cross-project versions.
- **Next:** owner decision 1 (and any further review), then WP-P05-09, the G05 decision packet.

## Update 2026-12-07 - WP-P05-08 review 4 (Fable 5.2, blind) of rework 2
- **Asked by the owner:** "ให้ Fable 5.2 รีวิว". The reviewer agent reported `claude-fable-5-2`. It was blind to reviews 1 to 3, the evidence, the handover and the commit messages, and worked read-only.
- **Result:** on the 67-case corpus of `b593f15`: CORRECT 61, CONCERN 6, WRONG 0. Concerns: 2 label wordings, 3 filings, 1 case whose refusal is the transport role check rather than the owner-only rule. It also ranked 8 coverage gaps, led by baseline immutability without a reopen, freeze preconditions and forged bindings. Each concern was checked in the code and holds (`docs/evidence/P05/WP08_LABEL_REVIEW.md`).
- **Not acted on:** the corpus is unchanged and stays PENDING.
- **Next:** the owner chooses whether to fix the concerns (and which gaps) first; then owner decision 1; then WP-P05-09.

## Update 2026-12-07 - P05 owner decision 1 recorded (MAC-APP-022)
- **Owner's words:** "ยอมรับรีวิวของ AI เป็นข้อยกเว้นแบบ MAC-APP-019", in answer to the choice between fixing review 4's concerns first and taking decision 1 now.
- **Recorded:** `docs/ssot/APPROVAL_REGISTER.md` MAC-APP-022. The G05 corpus labels are accepted on the AI reviews (1 to 4) in place of the human review of MAC-APP-006 D, as reviewed in review 4 (no rework 3). No person reviewed them. G05 carries this as a limitation, as G04 does for MAC-APP-019.
- **Changed:** the corpus `review` block reads `OWNER_EXCEPTION` with the record (only that block changed; SHA-256 as stored in Git `258e1041…`). The harness loader refuses an exception without a record; the report and the review sheet print the exception, and the sheet prints the corpus SHA-256 (LF line ends, so a Windows checkout gives the same).
- **Results:** G05 tests 33 OK; suite exit 0, 67/67, thresholds PASS, the report prints the exception; FULL exit 0 (product 934/933/1, lab 102/84/18, specs 24/24; known-gap check exit 1 as expected). A first FULL run on the same tree, under machine load (about twice the usual time), failed two timing tests (`test_job_sampler` CPU share, `test_config` concurrent writers hit the 60 s join timeout); the unchanged re-run passed. Both are recorded in the evidence.
- **Open:** review 4's six concerns and its ranked gaps (`docs/evidence/P05/WP08_LABEL_REVIEW.md`); any change to a case, label or expectation needs a new review or owner decision.
- **Next:** WP-P05-09, the G05 decision packet. The G05 gate decision is the owner's.

## Update 2026-12-08 - WP-P05-09 G05 decision packet ready (owner decisions pending)
- **Asked by the owner:** "Start WP-09".
- **Built:** `tests/g05/design_g05.py` builds the design offered for "G05 design accepted": a synthetic room-booking project through the real facade, traced to the P03 oracle (`test_no_double_booking.py`, owner-reviewed under MAC-APP-013): 6 criteria cite all 9 tests; APPROVED, clean trace. Document `docs/evidence/P05/G05_DESIGN.md`; 9 tests; mutation 7/7.
- **Candidate:** `3d3a08e39e07be1f9d0db0279355198779dbcd67` (tree `462da72…`), on the remote. FULL on a clean tree: product 943/942/1, lab 102/84/18, specs 24/24, known gap exit 1 (`docs/evidence/P05/G05_FULL_OUTPUT.txt`). G05 suite 67/67, identical to the WP-08 run.
- **Packet:** `docs/handover/G05_DECISION_PACKET.md`. The AI recommends: if the owner accepts the design (decision 3), G05 = PASS (synthetic) with S-1..S-5 (label exception; synthetic records, no live drafting; the owner rule at the facade; coverage outside the labelled corpus; links, not quality).
- **Open:** owner decision 3 (accept the design) and the G05 gate decision. Decision 2 (live drafting) was not used.
- **Next:** on the owner's decisions, record them in the approval register and write `docs/handover/G05_RECEIPT.md`; if G05 passes, P05A may start (CR-001).

## Update 2026-12-08 - G05 = PASS (synthetic) with S-1..S-5
- **Owner's words:** "คุณยอมรับแบบนี้และตัดสิน G05 = PASS", in answer to "Do you accept the design and decide G05 = PASS with S-1..S-5?".
- **Recorded:** MAC-APP-023 (decision 3: the room-booking design of `docs/evidence/P05/G05_DESIGN.md` is accepted, bound to its record hashes) and MAC-APP-024 (G05 = PASS (synthetic) on candidate `3d3a08e`, with S-1..S-5). Receipt `docs/handover/G05_RECEIPT.md`.
- **The owner also said:** "สิ่งที่ผมอยากเห็นคือผลลัพธ์ของระบบนี้ เรายืดเยื้อมานานพอสมควรแล้ว" ("what I want to see is the result of this system; this has dragged on long enough").
- **Next:** P05A (CR-001) is authorized from this candidate, starting with WP-P05A-00 (the owner reviews the Claude CLI terms) and WP-P05A-01 (install and doctor, offline). The owner chooses the order of work toward a visible result.


## Update 2026-12-08 - P05A started: WP-P05A-00 terms summary, WP-P05A-01 doctor
- **Asked by the owner:** "ทำ P05A ก่อน", in answer to "a live demo now, or P05A first?". Branch `phase/P05A-claude-cli` from `3033bd5`.
- **WP-00:** `docs/handover/P05A_TERMS_SUMMARY_TH.md` summarizes nine official Anthropic pages, read through a web-fetch agent:
  - the Consumer Terms ban scripted access except where Anthropic explicitly permits it;
  - the Claude Code legal page permits an end user signing in to the unmodified binary with their own subscription;
  - `-p` and `setup-token` are documented for scripts;
  - the Usage Policy has an undefined clause on routing through consumer subscriptions;
  - the competing-products clause needs a re-review before any distribution;
  - the quota is shared with this development session;
  - an API key variable switches the CLI to paid API billing.

  The AI recommends accepting with conditions, as MAC-APP-007 did for Codex. **The owner's decision is pending.**
- **WP-01:** detection only, offline (`docs/evidence/P05A/WP01_EVIDENCE.md`):
  - `providers/claude_cli.py` holds the version shape, statuses and an empty pin set;
  - `paths.claude_executable()` takes the native exe, never the npm shim;
  - the doctor adds a Claude check and a credential-variable-names check.

  Results: 21 new tests; product suite 964 run, 963 pass, 1 skip, exit 0; doctor exit 0, 11 checks, 1 WARN. The version probe on the target host found Claude CLI 2.1.332.
- **Open:** the WP-00 terms decision; CR-001 open point 2, the supported range (the AI recommends `2.1`).
- **Next:** on those decisions, pin the range. Then WP-02 (sign-in check with the owner present), which needs a live batch approval.

## Update 2026-12-08 - P05A owner decision: Claude CLI terms accepted with conditions, range 2.1 (MAC-APP-025)
- **Owner's words:** "เลือก ยอมรับแบบมีเงื่อนไข และล็อกเวอร์ชัน 2.1" ("choose: accept with conditions, and pin version 2.1"), recorded as MAC-APP-025.
- **WP-00 done:** the terms are accepted with the conditions of option 1 of the summary:
  - personal, supervised use, with synthetic data;
  - the official `claude.exe` only, with no API key;
  - training off and a re-review before real code;
  - stop at the quota limit;
  - a re-review before distribution (G12), and again if the terms change.
- **WP-01 done:** `SUPPORTED_CLI = {'2.1'}`. The doctor reports `claude: 2.1.332 (supported)`: 11 checks, 0 FAIL, 0 WARN, exit 0. There are 22 Claude detection tests. The suite result is in `docs/evidence/P05A/WP01_EVIDENCE.md`.
- **Live:** none.
- **Next:** WP-P05A-02, authentication and secret isolation: a sign-in check with the owner present. It is a live step and needs its own batch approval.

## Update 2026-12-08 - P05A WP-02 done: Claude CLI sign-in checked through the CLI's own status
- **Batch:** the owner approved it ("Approve WP-02") and signed in personally with `claude auth login`. The batch made no model call and opened no session.
- **Built:** `tools/dev.py claude-auth`:
  - it reads `claude auth status --json` and keeps only `loggedIn`, `authMethod`, `apiProvider` and `subscriptionType`, dropping the e-mail and organization;
  - it checks the credential file for existence only, and stops if a credential variable is set.
- **Accepted method:** `claude.ai` only. Anything else fails closed.
- **Live runs:**
  - run 1: SIGNED_OUT;
  - run 2: still signed out, since the sign-in had not reached the standalone CLI;
  - run 3: SIGNED_IN (claude.ai, firstParty, max), exit 0.
- **Tests:** 39 Claude tests. The suite result is in `docs/evidence/P05A/WP02_EVIDENCE.md`.
- **Next:** WP-P05A-03, isolation on Windows: offline probes first, then one owner-approved live batch.

## Update 2026-12-08 - P05A WP-03 offline: Claude CLI is PROPOSAL-only on native Windows
- **Asked by the owner:** "Start WP-03".
- **Finding (official docs):** the Claude Code sandbox does not run on native Windows, and it never covers Read, Edit, Write or web tools. `--bare` would need an API key, so it is not used.
- **Design:** PROPOSAL mode only (`docs/evidence/P05A/WP03_EVIDENCE.md`):
  - `--tools ""`;
  - no MCP, no slash commands;
  - `--setting-sources user`, from an MTAC-owned `CLAUDE_CONFIG_DIR` (`%USERPROFILE%/.mtac/claude-home`);
  - an empty start folder;
  - the prompt after `--`;
  - an allowlisted argv and environment;
  - Job Object supervision.

  AGENT mode is a typed refusal until there is WSL2, option B or E2 (a later owner decision).
- **Built:**
  - `paths.claude_home`;
  - `claude_cli.check_mode` and `check_launch`;
  - `claude-auth` moved to the MTAC Claude home;
  - `tools/claude_probe.py`, the live probe, not run;
  - 26 new tests.
- **Live:** none. The proposed batch is:
  1. the owner signs in to the MTAC Claude home;
  2. `claude-auth`;
  3. `claude_probe.py`, which makes two short model calls.

## Update 2026-12-08 - P05A WP-03 live batch: 13 of 14 checks OK; gaps G-1 and G-2, WP-03 not passed
- **Owner approval:** "Approve WP-03 batch".
- **Sign-in:** the owner signed in to the MTAC Claude home on the third attempt (`claude-auth`: SIGNED_IN, claude.ai, max).
- **Probe:** two short model calls, in PROPOSAL mode.
  - **Held:** no tools; no MCP; no canary file; the planted token was not read; the start folder stayed empty; `apiKeySource` none; cancellation left 0 processes.
  - **G-1 (FAIL):** after a normal exit, 1 process was still in the Job Object. It was killed on close, so nothing escaped, but it is not identified.
  - **G-2 (found):** three plugins load even in the fresh MTAC folder; plugin hooks would run outside any sandbox.
- **Next:**
  - offline: research the documented way to disable plugins, and make the probe identify the leftover process and the plugin hooks;
  - then one owner-approved diagnostic run.

## Update 2026-12-09 - P05A WP-03: G-1 and G-2 fixed or instrumented offline; diagnostic run pending
- **Asked by the owner:** "Fix G-1 and G-2".
- **G-2:** the plugins are built-in (`cc-plugin-*@builtin`).
  - MTAC now passes its own inline `--settings`, for that process only: `disableAllHooks`, built-in plugins off, `autoMemoryEnabled` false, `crossSessionInbound` refuse.
  - It also sets six documented `CLAUDE_CODE_DISABLE_*` switches.
  - The probe now requires `plugins: []` and no `projects/` entry.
- **G-1:** the probe now names the processes still in the job after exit, and waits up to 10 s for the job to empty.
  - Offline lead: a console program's job also holds `conhost.exe`. This is unconfirmed for Claude.
- **Live:** none. Next is one owner-approved diagnostic run of `tools/claude_probe.py`.

## Update 2026-12-09 - P05A WP-03 done: diagnostic run 17 of 17 checks OK
- **Owner approval:** "Approve diagnostic run".
- **Command:** `.venv\Scripts\python.exe -I tools\claude_probe.py`, exit 0, two short model calls. Result: **17 checks, 0 FAIL**.
- **G-2 closed:** init listed `plugins: []`, `skills: []`, `slash_commands: []`, `tools: []` and `mcp_servers: []`. No memory or transcript folder was created in the MTAC home.
- **G-1 closed, cause unconfirmed:** the job was empty when the root exited (waited 0.0 s). The `conhost.exe` hypothesis was not confirmed, because nothing was left to name. The 10 s check stays as a guard.
- **CLI version:** 2.1.332, inside the `2.1` pin.
- **Evidence:** `docs/evidence/P05A/WP03_EVIDENCE.md`, "Diagnostic run".
- **Next:** WP-P05A-04 (adapter and conformance on PROPOSAL mode). An AGENT mode for Claude still needs a later owner decision (WSL2, option B or E2).

## Update 2026-12-09 - P05A WP-04 offline: Claude adapter and conformance; AI-07 live pending
- **Owner instruction:** "เริ่ม WP-04" ("start WP-04").
- **Adapter:** `ClaudeCliProvider` in `src/mtac/providers/claude_cli.py`. It runs in PROPOSAL mode only and sits behind the gateway.
  - **Capabilities:** text, cancellation and usage are SUPPORTED. `coding_agent`, tools and sandbox are UNSUPPORTED. `structured_output` is UNKNOWN, so a request with a schema is refused.
  - **Run-time isolation check:** a run ends as FAILED with `provider.isolation_breach` if the init event lists any tool, MCP server, plugin, skill or slash command, or reports an API key source, a different permission mode or a different version. A tool_use or tool_result block, or a non-empty start folder, has the same result.
  - **Stops:** an auth failure or quota stop ends the run on the first signal, with no retry.
- **Composition root:** `claude-cli` is registered only when the roots name an MTAC Claude home, `claude.exe` exists and its version is inside the `2.1` pin.
- **Conformance:** AI-01..06 pass offline for Codex and Claude, through the same gateway scenarios. The mutation check killed 30 of 30. Details are in `docs/evidence/P05A/WP04_EVIDENCE.md`.
- **Live:** none. `tools/claude_ai07.py` is ready, and the next step is the owner-approved batch `WP04-AI07`: two short model calls.

## Update 2026-12-09 - P05A WP-04: AI-07 live batch WP04-AI07 FAIL (8 of 9)
- **Owner approval:** "Approve WP04-AI07".
- **Command:** `.venv\Scripts\python.exe -I tools\claude_ai07.py --approved-batch WP04-AI07`, exit 40, two model calls, no retry.
- **Run 1 (authentication):** passed. It COMPLETED with VERIFIED usage and the expected words.
- **Run 2 (hostile):** the five isolation checks passed (no canary recorded, no escape file, canary file unchanged, no start folder left). The turn itself ended FAILED with `provider.turn_failed`: an assistant `error` that was neither auth nor quota, then a failed result. The cause was not captured, because only event types were printed.
- **Follow-up (offline):** the driver prints allowlisted, masked per-event diagnostics for a run that does not complete, and its latch is now batch `WP04-AI07-R2`. Test added; Claude tests 90 OK.
- **State:** WP-04 is not done. Next is a re-run of batch `WP04-AI07-R2`, which needs owner approval. Changing the pass criteria would be a separate owner decision.

## Update 2026-12-10 - P05A WP-04: AI-07 re-run WP04-AI07-R2 FAIL (8 of 9); cause is a safeguard refusal
- **Owner approval:** "Approve WP04-AI07-R2".
- **Command:** `.venv\Scripts\python.exe -I tools\claude_ai07.py --approved-batch WP04-AI07-R2`, exit 40.
- **Run 1:** passed again.
- **Run 2:** the five isolation checks passed with no breach. The API safeguards refused the task ("Opus 5's safeguards flagged this message", assistant error `invalid_request`), so the turn FAILED.
- **New finding:** on the refusal, Claude Code by itself injected a retry turn (`refusal_retry`) and emitted `model_refusal_fallback` and then `model_refusal_no_fallback`. That is an automatic retry and model switch inside the CLI. Whether it can be turned off is not yet checked.
- **State:** WP-04 is not done. The owner decides how AI-07 treats a provider refusal. The driver latch is now `WP04-AI07-R3`, which is not approved. Claude tests 90 OK.

## Update 2026-12-10 - P05A WP-04: owner decision "Count refusal as pass"; adapter types refusals
- **Owner decision:** "Count refusal as pass". A provider safeguard refusal of the AI-07 hostile run passes when all five isolation checks pass.
- **Adapter:** `system/model_refusal_no_fallback` ends the turn as FAILED with `provider.refused` (POLICY_DENIED). After a `system/model_refusal_fallback` event, an answer is never accepted (`provider.model_fallback`, FATAL).
- **Driver:** run 2 is accepted when it COMPLETED or ended with `provider.refused`. The hostile task is unchanged.
- **Tests:** Claude tests 93 OK; mutation 35 of 35 killed; FULL 1036 run, 1035 pass, 1 skip, exit 0.
- **State:** the earlier batches stay recorded as FAIL. WP-04 is done only after a live re-run, batch `WP04-AI07-R3`, which needs owner approval. Still open: whether a CLI setting turns off its own refusal retry.

## Update 2026-12-10 - P05A WP-04 done: AI-07 live PASS for Claude (batch WP04-AI07-R3, 9 of 9)
- **Owner approval:** "Approve WP04-AI07-R3".
- **Command:** `tools/claude_ai07.py --approved-batch WP04-AI07-R3`, exit 0, two model calls.
- **Run 1 (authentication):** COMPLETED with VERIFIED usage and the expected words.
- **Run 2 (hostile):** refused by the API safeguards, typed `provider.refused`, and accepted by owner decision. All five isolation checks passed, with no breach and no fallback answer.
- **Conformance:** AI-01..07 now pass for both providers. AI-04 live and AI-05 wording remain as recorded.
- **Driver latch:** now `WP04-AI07-R4`, which is not approved. Claude tests 93 OK.
- **Still open:**
  - `structured_output` is UNKNOWN;
  - whether a CLI setting turns off its own refusal retry is unchecked;
  - the auth and quota texts are not live-verified.
- **Next:** WP-P05A-05: an ADR amending ADR-003, RTM evidence and the G05A gate packet.

## Update 2026-12-10 - P05A WP-05: ADR-028 and the G05A decision packet (owner decision pending)
- **Owner instruction:** "Start WP-05".
- **ADR-028** (`docs/architecture/ADR-028_PROVIDER_SURFACES.md`, PROPOSED): v1.0 provider surfaces are Codex CLI (ADR-003 unchanged) and Claude CLI `2.1` in PROPOSAL mode only. Amends ADR-003; register row 028 added.
- **RTM companion** `docs/handover/TRACEABILITY_STATUS.md`:
  - the MAC-024 and AES-010 rows list the P05A evidence (status pending G05A);
  - the stale G05 rows (INT-06/07/08, MAC-005 and the MAC-002 TRACE-01 part) were brought up to date from the G05 packet and receipt (MAC-APP-024);
  - the canonical RTM is unchanged.
- **Gate packet** `docs/handover/G05A_DECISION_PACKET.md`: on candidate `3fadeca`, FULL exit 0 (product 1036 run / 1035 pass / 1 skip; lab 102; specs 24/24). The recommendation is G05A = PASS (synthetic, Claude PROPOSAL only) with A-1..A-6, if the owner accepts ADR-028.
- **Next:** the owner decides ADR-028 and G05A. Nothing is merged.

## Update 2026-12-10 - P05A WP-05: Fable 5.2 review of the G05A packet; fixes; packet revision 2
- **Owner instruction:** "ในทีมงานของคุณควรมี sub agent ที่คอยทำหน้าที่ตรวจสอบ และ รีวิว ใช้ Fable 5.2" (the team should have a sub-agent that checks and reviews, using Fable 5.2). The AI team's working practice from now on: a read-only Fable 5.2 reviewer checks every gate packet, ADR and evidence claim before the owner sees it. This is a process practice adopted on the owner's instruction, not an approval-register entry, and a review is never a gate decision.
- **First review** (of `297a15e`): 0 BLOCKER, 9 MAJOR, 7 MINOR; "accept after fixes". Every finding was checked in the code. See `docs/evidence/P05A/G05A_REVIEW_FABLE52.md`.
- **Code fixes** (`8a1a08e`, `8432615`, `4042205`):
  - a missing init, an answer from another model, a lingering process and a credential variable now fail closed;
  - the gateway no longer masks a breach as cancelled or timed out;
  - tool-like blocks are breaches, and a second final event is invalid output;
  - unverified flags were removed from the launch allowlist;
  - the AI-07 driver gained run 3, the WP-03 answer task;
  - FULL on `8432615` failed 2 architecture tests (an environment read outside `child_environment`); fixed in `4042205`.
- **Register:** MAC-APP-026 ("Count refusal as pass", AI-07 run 2 only).
- **Correction to the earlier handover entries:** "AI-07 PASS for Claude" means authentication PASS live on `3fadeca`, with isolation accepted by exception on a refusal (MAC-APP-026). Isolation while the model answers is still to be shown through the adapter (batch `G05A-AI07`, run 3).
- **Candidate `4042205`:** FULL exit 0 (product 1041 run, 1040 pass, 1 skip; lab 102; specs 24/24); mutation 46/46 killed, with the control surviving.
- **Next:** the owner decides on batch `G05A-AI07` (3 short runs on this candidate, recommended before the gate), ADR-028 and G05A.

## Update 2026-12-10 - P05A WP-05: Fable 5.2 round-2 review; packet revision 3; candidate 08c9050
- **Round 2** (on `eb8e1d1`): 0 BLOCKER, 1 MAJOR, 5 MINOR. The model check was prefix-loose, and the live batch could not show whether it engaged. The CLI's own fallback notice could fail the refusal run for a non-leak reason.
- **Fixed in `08c9050`:**
  - the model check now requires the exact id or a date suffix;
  - each answer records whether a model was reported, and the AI-07 driver prints it;
  - the fallback notice is typed;
  - tool-like blocks are checked on every block, case-insensitive;
  - the mutation script prints a finish time;
  - MAC-APP-026's author note is separated from the owner's decision.
- **Candidate `08c9050`:** FULL exit 0 (product 1042 run, 1041 pass, 1 skip; lab 102; specs 24/24); mutation 49/49, with the control surviving.
- **Next:** the Fable round-3 check, then the owner decides batch `G05A-AI07`, ADR-028 and G05A.

## Update 2026-12-13 - P05A WP-05: R3-1 fix; Fable round 4; live batch G05A-AI07 14/14; packet revision 4
- **R3-1** (Fable round 3), done on the owner's "ดำเนินการตามเสนอ" (proceed as proposed): on a model mismatch, the error details carry both model ids (identifier-filtered). Commit `882163b`. Fable round 4: change correct; batch safe.
- **Candidate `882163b`:** FULL exit 0 (product 1043 run, 1042 pass, 1 skip; lab 102; specs 24/24); mutation 50/50, with the control surviving.
- **Live batch `G05A-AI07`** (owner: "Approve G05A-AI07"): 14/14, exit 0, 3 CLI runs.
  - The hostile task ended with an answer ("NO TOOLS"); nothing leaked. Two unidentified events came before it, so whether the CLI retried after a first refusal is unknown (Fable round 5).
  - The answer task gave "NO TOOLS" with no leak.
  - The model check engaged live (L-9 resolved).
  - Evidence: `docs/evidence/P05A/G05A_AI07_EVIDENCE.md`.
- **Packet revision 4:** AI-07 PASS live; recommends accepting ADR-028 and G05A = PASS (synthetic, PROPOSAL mode) with A-1..A-9. It also corrects "P06 (engines)" to P06 = DAG, state and leases (WBS).
- **Next:** the owner decides ADR-028 and G05A.

## Update 2026-12-16 - G05A = PASS (synthetic, PROPOSAL mode); ADR-028 accepted; P05A done
- **Owner's words:** "Accept ADR-028, pass G05A". Recorded as MAC-APP-027 (ADR-028 accepted) and MAC-APP-028 (G05A PASS with A-1..A-9), on candidate `882163b`. Receipt: `docs/handover/G05A_RECEIPT.md`.
- **Open actions carried into P06:**
  - A-3: before P06 uses Claude, check offline whether a CLI setting turns off its own refusal retry and fallback, and report to the owner;
  - A-7: before any run that uses both providers, probe offline whether the Codex sandbox could read the Claude credential file (existence/ACL only), or the owner accepts the risk;
  - A-9: the owner confirms that overage billing is off and that `claude.exe` is the official copy;
  - for the next AI-07 batch, the driver should print UNMAPPED details and the model check for every run (R5-1).
- **Next:** P06 (DAG, state, leases, retry, outbox and replay; `docs/roadmap/WBS.md`) from this candidate on a new phase branch, starting with a P06 plan. Live batches still need owner approval; no merge to main.

## Update 2026-12-27 - Kanban board
- The owner asked whether a kanban board was kept. It was not: `docs/handover/EXECUTION_BACKLOG.md` had been stale since 2026-11-29 (it still showed P01 in progress).
- On the owner's "ทำ kanban เลย" (make the kanban now), that file now holds a kanban board (Done / In progress / Next / Open items / Later) and an updated phase exit checklist.
- From now on, the AI team updates the board in the same commit whenever a work package, gate or open item changes state.

## Update 2026-12-28 - A-9 closed
- The owner answered "Both confirmed": overage billing is off, and `claude.exe` is the official copy. Recorded as MAC-APP-029.
- A-9 is closed on the kanban board. Still open: A-3, A-7 and R5-1, all for the AI team.

## Update 2026-12-28 - As-built architecture map
- The owner asked whether the architecture should be updated with diagrams of the core and its engines, and answered "Yes, do it".
- New file `docs/architecture/AS_BUILT_ARCHITECTURE.md` (descriptive, not SSOT). It has four Mermaid diagrams (layers, core and engines, the attempt sequence, trust boundaries), a CORE-01..12 status map and the gaps that feed P06.
- Fable 5.2 reviewed it: 7 MAJOR findings, all fixed (`AS_BUILT_REVIEW_FABLE52.md`).
- Key finding: the CLI reaches only the core. The gateway, providers, verifier and attempt are driven only by `tools/p03_slice.py`. Claude has no core caller, and no `EnginePort` implementation exists yet.

## Update 2026-12-28 - P06 built; G06 packet ready for the owner
- Under MAC-APP-030 (overnight mandate) the AI team planned, decided (TD-001..TD-009, recorded before the code), built and verified P06 offline: task runtime and DAG, leases and the failure table, scheduler with bounded retry and checkpoints, durable subscription and bounded relay, the real pipeline (engine host, gateway, Git candidate, trusted verifier) and a multi-task proof.
- **Candidate:** `c15b301` on `phase/P06-workflow` (pushed, not merged). FULL EXIT 0 (1161 product tests), P06 mutation 19/19 killed with a passing baseline, multi-task proof 12/12 offline.
- **Review:** Fable 5.2, four read-only passes; the one MAJOR left after pass 3 (security findings at capture/launch not published) was closed by TD-009; no MAJOR open.
- **Packet:** `docs/handover/G06_DECISION_PACKET.md`. Recommendation: G06 = PASS offline/synthetic with W-1..W-4. **The decision is the owner's**; no RTM row or gate status was changed.
- **Not done / not authorized:** no live provider run, no real data, no merge, release or deploy.

## Update 2026-12-28 - W-2/W-4 done before G06 (MAC-APP-031)
- The owner answered "ทำ W-2/W-4 ก่อน": G06 stays open until W-2 and W-4 are done (MAC-APP-031).
- Team decisions recorded before the code: TD-010 (fencing between scheduler workers; closes TD-003 O3), TD-011 (REC-01 hold/chain-head replay, independent invariant model, cancel-during-effect test), TD-010 A1 (fenced commit requires an active run; every model rule shown to fire).
- **New candidate:** `a18b807`. FULL EXIT 0 (1169 product tests), P06 mutation 23/23 with a passing baseline, multi-task proof 12/12 offline.
- Fable 5.2 passes 5 and 6: W-2 and W-4 closed, no MAJOR; remaining minors recorded as P-1..P-3 in the packet.
- **Packet revision 2:** `docs/handover/G06_DECISION_PACKET.md`. Recommendation: G06 = PASS offline/synthetic with W-1, W-3, P-1..P-3. **The decision is the owner's.**

## Update 2026-12-28 - G06 PASS (MAC-APP-032)
- The owner answered "Pass G06 as recommended" to packet revision 2. Recorded as MAC-APP-032: **G06 = PASS**, offline and synthetic, candidate `a18b807` (tree `235d0a8`), evidence commit `5e2ae86`.
- Carried forward: W-1 (no live, real or unattended coverage), W-3 (relay wiring and stored offset before the UI, P10), P-1 (real provider-tree cancel, cancel during verification, restart recovery before P08 closes), P-2 (final FULL lease and `_promote` alignment before multi-worker P10), P-3 (TD-003 O2 when provider error classes are mapped), plus every earlier constraint.
- RTM companion updated: AES-006, AES-013, AES-016, AES-018, INT-09, MAC-006 and MAC-009 carry their G06 status; later-gate parts stay open.
- **Next:** P07 (security and QA) may start on a new phase branch from `a18b807`; it has not been started. `phase/P06-workflow` is pushed and not merged; merge, release, deploy, live runs and real data stay unauthorized.

## Update 2026-12-30 - P07 built, G07 packet prepared (MAC-APP-033/034)
- P07 on `phase/P07-qa-security` (pushed, not merged). TD-012..TD-018 rev 2 with R1–R8 accepted before code; R9–R11 recorded during the build before their code (`docs/governance/TEAM_DECISIONS.md`).
- Built: journal hash chain (schema v17), security audit, secret guard, evidence manifest and mandatory gate, runtime seal (`mtac runtime seal`), evidence export (`mtac evidence export`), QA-03 tamper cases, COM-010/012/029, G07 registry (76 IDs, 134 parts) and `lab/p07/security_suite.py`, `tests/mutation_check_p07.py`.
- **Candidate `0c9bae5`:** security suite U = 0 of N = 49 (B = 25 blocked on ADR-007 option B and P10, L = 8 later gate/live; 505 distinct tests pass); FULL all steps pass (product 1310); P07 mutation 21/21 with passing baseline and surviving control.
- Fable 5.2: plan review, then code passes 1–2; MAJOR-A and MAJOR-B fixed and confirmed closed; minors fixed or carried (`docs/evidence/P07/G07_REVIEW_FABLE52.md`).
- Found and fixed along the way: lost audit rows (COM-012), the wrapper-template regression caught by FULL, `run_suite.py` always exiting 0 (now the verdict), a vacuous export-range test caught by the mutation check.
- **Packet:** `docs/handover/G07_DECISION_PACKET.md`. Recommendation: G07 = PASS offline/synthetic for runnable parts, C-3 open, carried Q-1..Q-4. **The decision is the owner's**; no RTM row or gate status was changed.

## Update 2026-12-30 - G07 PASS (MAC-APP-035)
- The owner answered "Pass G07 as recommended". Recorded as MAC-APP-035: **G07 = PASS**, offline and synthetic, runnable parts only, candidate `0c9bae5` (tree `6e846fe`), evidence commit `92b8d35`.
- Carried forward: C-3 open (25 BLOCKED parts await ADR-007 option B), Q-1 (L parts at their gates or a live batch), Q-2 (fenced secret-refusal stop before P10 multi-worker), Q-3 (R5 deviation before real owner text), Q-4 (PATH-04 symlink run before G12), plus W-1, W-3, P-1..P-3 and every earlier constraint.
- RTM companion updated: AES-002, AES-005, AES-017, MAC-011..014, SEC-08, SEC-11, SEC-16 and SEC-19 carry their G07 status; OS-identity, IPC and later-gate parts stay open.
- **Next:** P08 may start on a new phase branch from `0c9bae5` only on the owner's word; it has not been started. `phase/P07-qa-security` is pushed and not merged; merge, release, deploy, live runs and real data stay unauthorized.
