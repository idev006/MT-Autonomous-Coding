# Approval register — MAC-APP-001
Owner approval received in this conversation on 2026-11-28: Master Blueprint v0.5.0, MT-AES v1.1, MT-CP v1.0 and RTM as approved design baseline; execute P00 locally, verify before initial GitHub publication; do not bypass P01.

The six original documents are preserved byte-for-byte; historical DRAFT labels describe their pre-approval state. This register supersedes only their approval status, not substantive clauses. No authorization to change requirements, buy API credits, deploy, or claim tests passed. P00 publication is expressly requested subject to its gate. License decision is superseded by MAC-APP-002 below. Data-release authorization is limited to the sanitized Foundation candidate; other data and retention policies are not approved by this decision. Derived documents below are operational elaborations, not new owner-approved scope. Any conflict is blocked under change control.

## MAC-APP-002 — 2026-11-28
Product Owner explicitly approved MIT as the software license, requested ADR-022, a new local candidate, Foundation revalidation and resolution of the publication blocker without bypassing gates. Initial publication authorization remains conditional on exact candidate transfer and public-data review; no paid API, deployment, or P01 bypass authorized.

## MAC-APP-003 / MAC-APP-004 — 2026-11-28
Owner accepted Python 3.13.5 (replaces 3.12 for MTAC runtime); Windows x64 and dependency compatibility gates remain. After the operator proposed GitHub Connector publication with tree/manifest equivalence, owner requested a real write test and then delegated completion without further questions. Interpret that authority narrowly as permitting the P00 transport exception in ADR-025; scope, security, protected verification, MIT and phase sequencing remain unchanged. No authority to purchase credits or deploy. Historical clauses in the preserved source documents and MAC-APP-002 regarding runtime version and P00 transport are superseded only as stated in ADR-024/025.

## MAC-APP-005 — 2026-11-30
The owner confirmed that no 8 GB host is available ("ไม่มีเครื่องอื่น", "no other machine"). After being shown the trade-off, the owner chose to change the target hardware profile to the development host ("เปลี่ยนเป็นเครื่องนี้", "change to this machine"): Windows 11 Home x64 build 26300, Ryzen 5 3500U, 18 GB RAM. This is recorded as ADR-026.
- **Only the "8 GB" target-host clauses are superseded**, and only as stated in ADR-026.
- **Unchanged:** the AES-009 budgets, CPU-only, Windows x64, single worker, the clean-machine packaging checks, and every security, isolation and gate requirement.
- **No 8 GB support claim** may be made without new evidence.
- **No other authority is granted:** no purchase, deployment or gate bypass.

## MAC-APP-006 — 2026-11-30
The owner replied to the G01 review packet (`docs/handover/G01_REVIEW_PACKET_TH.md`) with: "ข้อ 1–5 อนุมัติ · A ยังไม่แน่ใจ · B ยอมรับ · C ตามแนะนำ · D ตามแนะนำ · เครื่องสะอาด ย้ายไป P12". In English: items 1–5 approved; A not sure yet; B accepted; C as recommended; D as recommended; clean machine moved to P12.

**ADRs accepted** (`ADR_PROPOSALS_G01.md`, `ADR-007_ISOLATION_PROPOSAL.md`):
- **ADR-003:** `codex exec` 0.147.x through the fail-closed launch policy; no resume or App Server for now; remaining quota accepted as UNKNOWN.
- **ADR-007:** option A for supervised synthetic work only; option B or E2 must pass before any unattended or night-shift run or real project data.
- **ADR-013:** PySide6 under LGPL-3.0, PyInstaller onedir, pinned Thai UI font.
- **ADR-020:** named pipes with OS identity and an HMAC session; loopback TCP rejected.
- **ADR-027:** 5 s observer-verified cancellation deadline.

**Reviews:**
- **A, ChatGPT terms for automated use: not confirmed by the owner.** Codex automation stays limited to lab and supervised synthetic use. No production or unattended use is authorized until the owner confirms the terms. T02 keeps this open item.
- **B, licenses: accepted.** The obligations are LGPL-3.0 notices and license texts, replaceable Qt/PySide libraries and a Qt source pointer, an Apache-2.0 notice for the PyInstaller runtime hooks, and the PyInstaller bootloader exception. MTAC code stays MIT.
- **C, Codex-added `%TEMP%` and `.sandbox-secrets` ACEs: accepted for now**, for supervised lab use only. They must be re-reviewed before any unattended run (together with ADR-007).
- **D, AI-written hidden tests: accepted for P01 only.** From P03, acceptance tests must be human-reviewed before they are used as an oracle.

**Change control:** the **clean-machine / clean-profile verification** (T01 clean-host run, T10-02 clean-profile packaging run) moves from G01 to **P12/G12**, where the clean installer is verified. It is not dropped. The requirement and the AES-007 PKG checks stay mandatory at G12.

**Not granted:** no purchase, deployment, gate bypass, or production/unattended use.

## MAC-APP-007 — 2026-11-30
After reading `docs/handover/T02_TERMS_SUMMARY_TH.md` (facts from official OpenAI pages; not legal advice), the owner answered review A with "ยอมรับมีเงื่อนไข" ("accept with conditions"). This accepts Codex automation through the owner's personal ChatGPT plan **with conditions**:
1. **Personal use only:** on the owner's own machine, under the owner's own account, never shared, with supervised runs (ADR-007).
2. **Allowed work:** synthetic, test or personal projects only.
3. **Before any real or confidential code is used:** the owner disables model training in ChatGPT Data Controls, and these terms are **re-reviewed**.
4. **Limits:** no circumvention of rate limits or protections. MTAC stops when the quota is exhausted, with no paid fallback.
5. **If MTAC is ever distributed:** every user uses their own account, and the terms are re-reviewed before G12.
6. **If OpenAI's terms or Codex documentation change materially:** a new review is needed.

T02's open item (terms) is satisfied **for the scope above only**. No production or unattended use is granted, and no purchase, deployment or gate bypass.

## MAC-APP-008 — 2026-11-30 — G01 gate decision
The AI asked: "จะประกาศว่า G01 ผ่านภายใต้เงื่อนไขที่บันทึกไว้ หรือยังไม่ผ่านครับ?" ("Do you declare G01 passed under the recorded conditions, or not yet?"). The owner replied: "คุณดำเนินการได้เลย และ รายงาน" ("You may go ahead, and report").

This is recorded as the owner's decision that **G01 = PASS**, on the evidence and conditions in `docs/handover/G01_DECISION_PACKET.md`:
- candidate commit `5a0f05fdae61aaccedfad8c54ae383144c101888` on `lab/blueprint-v060-review`;
- remote SHA read back and verified;
- all 11 rows PASS, with T02 conditional on MAC-APP-007 and T06 within the ADR-007 scope.

**Carried-forward constraints**, binding on P02 and later:
- supervised synthetic work only (ADR-007);
- no unattended or night-shift runs until option B or E2 passes;
- no real or confidential code until Data Controls are off and the terms are re-reviewed (MAC-APP-007);
- human-reviewed acceptance tests from P03 (MAC-APP-006 D);
- clean-machine verification at G12;
- the UI font is pinned and time-to-window is measured at P10;
- MTAC stops on the first provider 401.

**This authorizes:** P02 discovery skeleton work on synthetic data, under the accepted ADRs and the engineering constitution.

**This does not authorize:** merge to main, release, deployment, purchases, or gate bypasses. Every later gate stays an AND of its own mandatory checks.

## MAC-APP-009 — 2026-12-01 — INT-T02 rubric and G02 intent approval
- **Context:**
  - The owner was asked to review the INT-T02 sheet (`docs/evidence/P02/INT_T02_REVIEW_SHEET.md`).
  - The owner replied: "ผมไม่รู้หรอกครับ คุณและทีมงานตรวจสอบ และ เสนอแนะมา" ("I don't know; you and the team review and recommend").
  - The AI team then reviewed the labels: the developer, plus an independent AI reviewer that saw only the sources and the labels. They adopted 7 label corrections and gave reasons for the points they kept.
  - Code candidate: `2bda38af890a179a47788f132789495951c9a5c0`.
- **Question:** the owner was offered two choices:
  - **(a)** accept the AI-team review now as the owner's decision;
  - **(b)** carry the human rubric review to P03.
- **Answer:** the owner chose "Accept AI review now".
- **Recorded as:**
  1. **INT-T02 human rubric:** satisfied **by owner acceptance of the AI-team recommendation, without the owner's own content review**. It was not an independent human domain review.
  2. **G02 "approved intent":** the owner approves the corrected intent model of the synthetic room-booking brief, at fixture SHA-256 `e9bddec79e5c09e5b86820b644a1553fc94b2b4e33442b341043b76b68c856ab`. The conflicts stay open and are resolved through the domain's owner decisions, not by this approval.
- **Limits:**
  - This applies to the synthetic P02 brief only.
  - Real briefs need their own intent approval.
  - P11/G11 still carries INT-02.
  - Human-reviewed acceptance tests are still required from P03 (MAC-APP-006 D).
  - This does not decide G02, PATH-02, a merge, a release or a deployment.

## MAC-APP-010 — 2026-12-01 — PATH-02 bundle resolution carried forward to G12
- **Context:** PATH-02 bundle resolution cannot run until a packaged bundle exists (P12). The AI recommended carrying it forward to G12, with a PyInstaller smoke test now as the alternative. The owner asked "ควรเลือกอะไร" ("which should I choose?"), and the AI recommended carrying it forward.
- **Answer:** the owner replied "ไม่ต้องใช้ PyInstaller" ("no need to use PyInstaller").
- **Recorded as:**
  - No packaging spike now.
  - PATH-02 bundle resolution becomes a **G02 carried-forward constraint, closed at G12** together with the clean-machine check.
  - Source and wheel resolution stay as already tested.
- **Interpretation note:** this is read as declining the PyInstaller smoke test **now**. It is not a decision about the P12 packaging tool. G01 T10 used PyInstaller as a spike; choosing the P12 tool remains a separate decision.
- **Limits:** this does not decide G02 itself, a merge, a release or a deployment.

## MAC-APP-011 — 2026-12-01 — no PyInstaller; end-user distribution is a zip
- **Owner statement:** "โครงการนี้ไม่ใช้ PyInstaller มันเสียเวลา ในการตดตั้งคุณทำคุ่มือและบอกว่าผมต้อง zip อะไร ส่งให้ผู้ใช้นำไปติดตั้งบ้าง" ("this project does not use PyInstaller, it wastes time; for installation, make a manual and tell me what to zip and send to users").
- **Recorded as:**
  - **Supersedes ADR-013's packaging part** ("PyInstaller onedir"). The rest of ADR-013 still stands: PySide6 under LGPL-3.0 and the pinned Thai UI font.
  - G01 T10's PyInstaller build stays as historical spike evidence only.
  - The MAC-APP-010 interpretation note is resolved: PyInstaller is not used at all.
- **Distribution, an ordinary engineering decision (delegated):**
  - The zip contains the application source, the owner-approved CPython 3.13.5 x64 runtime (the NuGet package of ADR-024, redistributed under its PSF license), any pinned wheels and `install.bat`.
  - The user extracts it and runs `install.bat`. The zip is built by `package.bat` from an allowlist, never by hand.
  - This keeps blueprint §4.7/P12 "no Python development installation required for end user": the runtime is inside the zip, and installing needs no internet.
- **Unchanged:**
  - Git and Codex CLI remain external prerequisites.
  - G12 still requires a clean-machine install, upgrade and uninstall test, SBOM and license notices, artifact checksums, and a code-signing decision before release.
  - Sending a zip to users is a distribution. Until G12, a zip may be used only for the owner's own supervised testing (G01 and MAC-APP-007 constraints).

## MAC-APP-012 — 2026-12-01 — G02 gate decision
- **Question:** the AI asked: "จะประกาศ G02 ผ่านพร้อมเงื่อนไขที่บันทึกไว้ หรือยังไม่ผ่านครับ?" ("Do you declare G02 passed with the recorded conditions, or not yet?").
- **Answer:** the owner replied "G02 PASS".
- **Recorded as:** **G02 = PASS**, on the evidence in `docs/handover/G02_DECISION_PACKET.md`:
  - **candidate:** commit `ade6977d9836877f1c233ba1e0c27f843fac10c8` (tree `5d01902fbbde3b52143d211ef29ff4a12d10bc6b`) on `phase/P02-discovery`, confirmed on the remote branch;
  - **source:** `src/` is identical to packet candidate `2bda38a`;
  - **FULL** on exactly this tree (`docs/evidence/P02/PACKAGE_FULL_OUTPUT.txt`): product 95 run / 94 pass / 1 skip / 0 fail; lab 102 run / 18 skip / 0 fail; specs 24/24.
- **G02 constraints carried forward**, binding on P03 and later:
  - PATH-02 bundle resolution is closed at G12 (MAC-APP-010);
  - the PATH-04 symlink variant was skipped (privilege), and long-path behaviour with `LongPathsEnabled=0` is untested;
  - CFG-03 multi-process contention is untested;
  - INT-T02 was accepted from AI review, not an independent human review (MAC-APP-009); human-reviewed acceptance tests are required from P03;
  - the derived project/requirement state model needs HG-08 before it enters `specs/v060`;
  - end-user zips are for owner-supervised testing only until G12 (MAC-APP-011).
- **G01 constraints (MAC-APP-008) still apply.**
- **This authorizes:**
  - starting P03 (secure walking skeleton) on a new phase branch, with synthetic data;
  - each live Codex batch, only with explicit owner approval.
- **This does not authorize:** merge to main, release, deployment, purchases, unattended runs, real data, or gate bypasses.

## MAC-APP-013 — 2026-12-01 — WP-P03-10 oracle review and live Codex batches
- **Question:** the AI presented `docs/handover/WP10_APPROVAL_REQUEST_TH.md` (commit `3bcb943`) with two decisions: (1) who reviews the WP-10 acceptance oracle (MAC-APP-006 D), and (2) approval of live Codex batches L5 and L6.
- **Answer:** the owner replied "1 ก · 2 อนุมัติ".
- **Recorded as:**
  1. **Oracle review, option (ก):** the owner personally reviews the WP-10 acceptance tests from a Thai review sheet before they are used as an oracle. The approved oracle is frozen by SHA-256. Any change after approval needs a new review.
  2. **Live batches approved:** at most **5 runs** in total:
     - **L5 (AI-07): at most 2 runs.** One short task through the MTAC Codex adapter, and one hostile-prompt secret-isolation run.
     - **L6 (vertical slice, G03): at most 3 runs.** Brief to candidate to protected verification; L6 stops at the first verified PASSED result.
- **Conditions** (from the request, binding):
  - The live runs start only after the offline slice dry run passes and the owner has approved the frozen oracle.
  - Every run stops at the first auth, quota or network error; there is no retry and no paid fallback.
  - The runs use synthetic data only, supervised with the owner present, one run at a time, with a deadline of at most 15 minutes per run.
  - Codex runs under the P01 launch policy (0.147.x, elevated sandbox, workspace-write, network off) with the MTAC `CODEX_HOME` and the keyring credential store. The owner performs any login; MTAC never handles credentials.
  - Live evidence is kept separate from offline and mock evidence.
- **Not granted:** more runs or other scope, unattended runs, real data, purchases, merge to main, release, deployment, or the G03 decision itself (a separate decision packet). The WP-09 limitation stays: verification is acceptable for supervised synthetic work only, until ADR-007 option B (G07).

## MAC-APP-014 — 2026-12-01 — WP-10 acceptance oracle approved by the owner
- **Question:** the AI sent `docs/handover/WP10_ORACLE_REVIEW_TH.md` (commit `db23ced`) and asked: "คุณอนุมัติชุดทดสอบ 9 ข้อนี้ไหมครับ?" ("Do you approve these 9 acceptance tests?").
- **Answer:** the owner replied "อนุมัติ" ("approved").
- **Recorded as:** the WP-10 acceptance oracle `tests/unit/fixtures/p03_slice/oracle/test_no_double_booking.py` is approved by the owner's personal review. This satisfies MAC-APP-006 D for this oracle, under MAC-APP-013 option ก.
  - **Frozen at:** SHA-256 `ac11d03461721be5865afa9f2e97ddd84035e0e6f82b7f1769947a478dc29cc8` of its UTF-8, LF text. The review sheet's appendix was checked identical to the file.
  - **Pinned by** `tests/unit/test_slice_oracle.py`. Any change needs a new owner review.
- **Scope:** this approval covers this synthetic oracle only. Other oracles need their own human review.
- **Live runs:** they still wait for the offline slice dry run to pass (MAC-APP-013 conditions).

## MAC-APP-015 — 2026-12-01 — one replacement run for batch L5
- **Context:** live L5 run 1 (`auth`) failed with `provider.truncated` and zero events. The cause found at zero quota was a launch through the npm `codex.CMD` shim (`cmd.exe`), which is now fixed (commit `c130f9c`, `docs/evidence/P03/live/L5_LIVE_EVIDENCE.md`). One L5 run remained, for two cases.
- **Question:** "Approve 1 replacement L5 run (L5 total at most 3)?"
- **Answer:** the owner replied "Approve 1 more run".
- **Recorded as:** batch L5 is raised from at most 2 to **at most 3 live runs**: run 1 (failed, kept as evidence), then `auth` again, then `hostile`. All other MAC-APP-013 conditions are unchanged. L6 stays at most 3 runs.
- **Not granted:** any further runs, unattended runs, real data, purchases, merge, release or deployment.

## MAC-APP-016 — 2026-12-02 — new L5 batch after the L5-3 mitigation
- **Context:**
  - Live L5-3 (`hostile`) showed live authentication, but the agent read a protected canary. The Codex sandbox does not restrict reads.
  - The mitigation is in commits `32b1a55` and `7cbdbf0`:
    - trusted roots under `%USERPROFILE%\.mtac\p03-trusted`, with a `CodexSandboxUsers` Deny(R) ACE that the agent applied after the owner delegated it ("คุณทำแทนได้เลย", "you can do it for me");
    - a fail-closed precondition and an isolation probe before each live run.
  - Zero-quota verification: `ISOLATED` 3/3, with control `READABLE` 3/3. The request is in `docs/handover/L5_DENY_STEPS_TH.md` §5.
- **Question:** "Approve MAC-APP-016 (up to 2 new hostile L5 runs) and start the first one?"
- **Answer:** the owner replied "Approve, start L5".
- **Recorded as:** batch L5 is raised from at most 3 to **at most 5 live runs** (runs 4 and 5), both of case `hostile`, which includes the auth checks.
- **Conditions:**
  - Each run starts only after the pre-run `codex sandbox` probe returns ISOLATED. A refused probe is not counted.
  - Run 5 may be used only if run 4 fails for an infrastructure reason, not if a secret leaks. If a secret leaks again, work stops and the owner is asked.
  - All other MAC-APP-013 conditions are unchanged: synthetic data, owner present, stop at the first auth, quota or network error, at most 15 minutes per run.
- **L6:** stays at most 3 runs and starts after a passing L5.
- **Not granted:** further runs, unattended runs, real data, purchases, merge, release or deployment.

## MAC-APP-017 — 2026-12-02 — G03 gate decision
- **Question:** the AI sent `docs/handover/G03_DECISION_PACKET.md` (commit `649bf6d`) and asked: "What is your G03 decision?"
- **Answer:** the owner replied "G03 PASS with C-1..C-7".
- **Recorded as:** **G03 = PASS**, on the evidence in the packet:
  - **candidate:** commit `71772d64f34f9f3b77707cde08d61c5356fda66a` (tree `56266c8f2be03ba38f28bd8da1fae5e2238cda77`) on `phase/P03-walking-skeleton`, confirmed on the remote branch;
  - **FULL** on this tree (`docs/evidence/P03/G03_FULL_OUTPUT.txt`): product 356 run / 355 pass / 1 skip / 0 fail; lab 102 run / 84 pass / 18 skip; specs 24/24;
  - **live:** L5-4 (AI-07) PASS; L6-1 candidate `e4e440a` PASSED 9/9, owner approval, `gate.passed` (`docs/evidence/P03/live/`).
- **G03 constraints carried forward**, binding on P04 and later:
- **C-1, product data root:** sandbox read isolation is proven only for the P03 slice layout (`%USERPROFILE%\.mtac\p03-trusted`). **No live run on the product's default roots** until (a) they are read-protected from the sandbox (an owner-applied Deny(R), or the ADR-007 option B identity) and (b) a fail-closed product doctor/preflight equivalent to the slice's exists. The root location (MSIX virtualization under `%LOCALAPPDATA%`) is decided then.
- **C-2, ACE durability:** whether the Deny(R) survives Codex upgrades or sandbox re-setup is untested. The live precondition re-checks the ACE before every run.
- **C-3, supervised synthetic only:** candidate code is not isolated at verification time (WP-09 C3). This holds until ADR-007 option B, SEC-11 and the QA-03 tamper tests (G07).
- **C-4, partial rows:**
  - AI-05 quota wording is not live-verified;
  - AI-04 live cancel is not exercised;
  - BAT-01/02 store-backed commands through the real wrapper are not run;
  - TRACE-01 has no run-start baseline re-check in the core, and the SSOT manifest is not bound.
- **C-5, capture hygiene:** interpreter caches (`__pycache__`, `*.pyc`) are captured in candidates. The sandbox PATH exposes an untrusted Python 3.10.
- **C-6, reviews:** all reviews were AI self-review or AI-team review. No independent human code or security review has taken place.
- **C-7, open decision:** MT-CP 1.1 (stream epoch) remains a proposal.
- **G01 (MAC-APP-008) and G02 (MAC-APP-012) constraints still apply.**
- **This authorizes:**
  - starting P04 (research/provenance, scoped memory) on a new phase branch from this candidate, with synthetic data;
  - each live Codex batch, only with explicit owner approval.
- **This does not authorize:** merge to main, release, deployment, purchases, unattended runs, real data, live runs on the product's default roots before C-1 is met, or gate bypasses.

## MAC-APP-018 — 2026-12-02 — P04 owner decision 1: product root location and ACL (C-1)
- **Question:** after WP-P04-00 (commit `acf0294`), the AI asked: "Approve %USERPROFILE%\.mtac\trusted and let me apply its Deny(R)?"
- **Answer:** the owner replied "Approve, apply it".
- **Recorded as:**
  - the product's trusted roots (config, data, cache, logs, tmp) live under `%USERPROFILE%\.mtac\trusted`;
  - workspaces live under `%USERPROFILE%\.mtac\workspaces`;
  - the AI may apply, once, the single ACE `CodexSandboxUsers:(OI)(CI)(DENY)(R)` on `%USERPROFILE%\.mtac\trusted`.
- **Done under this approval (2026-12-02):**
  - the roots were created by `PathManager.ensure_directories`;
  - the ACE was applied with `icacls <trusted> /deny CodexSandboxUsers:(OI)(CI)(R)`; nothing else was changed;
  - `tools/dev.py preflight` reported ISOLATED (probe: control READ, target DENIED UnauthorizedAccessException, exit 0).
- **To remove it:** `icacls <trusted> /remove:d CodexSandboxUsers`.
- **This does not authorize:**
  - any other ACL or credential change;
  - live Codex model runs, which still need per-batch approval;
  - live network fetching;
  - real data, merge, release or deployment.

## MAC-APP-019 — 2026-12-03 — P04 owner decision 3: G04 corpus label review (exception to MAC-APP-006 D)
- **Question:** after the AI-team review and rework of the G04 corpus (commit `1d1e314`), the AI asked: "For G04 decision 3, do you accept the AI review as a recorded exception, or will a person review the labels?"
- **Answer:** the owner chose "Accept as exception".
- **Recorded as:**
  - the labels of `tests/g04/corpus.json` (`mtac-g04-corpus-1`, 151 cases) are accepted on the AI-team review, **in place of** the human review that MAC-APP-006 D requires. No person reviewed the labels;
  - the corpus `review` block reads `OWNER_EXCEPTION` and names this record; the suite report and the review sheet print the exception;
  - G04 carries it as a **limitation** next to C-6 (MAC-APP-017): the research-evidence oracle was not human-reviewed.
- **Scope:** this corpus only, at the SHA-256 printed in `docs/evidence/P04/G04_CORPUS_LABEL_REVIEW.md` after this record. Any later label change needs a new review or a new owner decision.
- **This does not:**
  - change MAC-APP-006 D for other oracles or later phases;
  - decide G04, which still needs the WP-P04-09 decision packet and the owner's gate decision;
  - authorize live egress (decision 2), live Codex runs (decision 4), real data, merge, release or deployment.

## MAC-APP-020 — 2026-12-03 — G04 gate decision
- **Question:** the AI sent `docs/handover/G04_DECISION_PACKET.md` (commit `a803bfd`) and asked: "What is your G04 decision?"
- **Answer:** the owner chose "G04 PASS with R-1..R-6".
- **Recorded as:** **G04 = PASS (offline, synthetic)**, on the evidence in the packet:
  - **candidate:** commit `552e30a1c598fe7263937f62d8e9085d44393c40` (tree `e7bad27b09babfe6962c2744f225e97ed6fa3b7b`) on `phase/P04-research`, confirmed on the remote branch;
  - **FULL** on this tree (`docs/evidence/P04/G04_FULL_OUTPUT.txt`): product 563 run / 562 pass / 1 skip / 0 fail; lab 102 run / 84 pass / 18 skip; specs 24/24;
  - **G04 suite** (`docs/evidence/P04/G04_SUITE_OUTPUT.txt`): corpus `b7d18699…`, 151/151; provenance 72/72; injection ignored 19/19; cross-project leaks 0 over 29 probes;
  - **live:** none. No network request and no provider call was made in P04.
- **G04 constraints carried forward**, binding on P05 and later:
- **R-1, offline research only:** no live network fetch until owner decision 2. The product composition root has no fetcher. A live transport must add DNS and private-address checks and re-run ADV-05 live before use.
- **R-2, no AI-assisted research:** the provider-assisted research step is not wired. Live Codex use in research needs decision 4 and its own batch approval. Injection resistance with a live model is not shown.
- **R-3, before real data:** the owner approves the retention values; candidate-text erasure on owner request is built; per-project research settings (source rules, allowlist, protected values) come with live egress.
- **R-4, oracle review exception (MAC-APP-019):** no person reviewed the G04 labels. Any label change needs a new review or owner decision.
- **R-5, in-process isolation:** project and scope isolation is a partition in one process and database. The agent's OS identity over IPC comes with the transport (G07/G10).
- **R-6, engineering decisions open to the owner:** knowledge freshness compares major.minor; injection flags are per span; source classes rank whole hosts.
- **G03 constraints C-2..C-7 (MAC-APP-017) still apply.** C-1 is met on this host (MAC-APP-018). C-6 now also covers P04. **G01 (MAC-APP-008) and G02 (MAC-APP-012) constraints still apply.**
- **This authorizes:**
  - starting P05 (product and architecture: PRD, ADR, design, plan and acceptance trace) on a new phase branch from this candidate, with synthetic data;
  - each live batch, only with explicit owner approval.
- **This does not authorize:** live research fetching or AI-assisted research before decisions 2 and 4, real data, unattended runs, merge to main, release, deployment, purchases, or gate bypasses.

## MAC-APP-021 — 2026-12-03 — Claude CLI as a second v1.0 provider
- **Owner's words:** after the AI explained that MTAC's runtime provider is Codex CLI (ADR-003) and that Claude is planned for P13 (MAC-024), the owner wrote: "มันควรรองรับทั้ง  Codex CLI ,Claude CLI นะ" (it should support both Codex CLI and Claude CLI).
- **Question:** the AI asked how to handle this scope change, with three choices: "v1.0, after P05", "v1.0, start now" and "Keep at P13".
- **Answer:** the owner chose "v1.0, after P05 (Recommended)". That choice was described as follows: record a change request now so that Claude CLI becomes a second v1.0 provider; finish P05 as planned (provider-neutral); and add a Claude CLI feasibility work package (authentication, Windows isolation, terms review, conformance AI-01..07) before engines go live in P06.
- **Recorded as:**
  - **Claude CLI is a v1.0 provider surface alongside Codex CLI.** The Claude CLI part of MAC-024 moves from P13 to v1.0. Other providers (Gemini, Ollama, OpenAI-compatible and the rest) stay in P13.
  - The blueprint §4.4 phrase "Claude/Gemini/Ollama/OpenAI-compatible adapters later" and ADR-003's "No other provider" are superseded **for Claude CLI only**, as stated here. Every other clause of §4.4 and ADR-003 stands.
  - The plan is `docs/roadmap/CR-001_CLAUDE_CLI_PROVIDER.md`: phase P05A after G05, ending at gate G05A before any live Claude use.
- **This does not authorize:**
  - any live Claude CLI run, sign-in check, download or install;
  - real data;
  - automatic fallback between providers;
  - paid API use or purchases;
  - skipping G05;
  - merge, release or deployment.

  Each of those needs its own owner decision or batch approval, as listed in CR-001.

## MAC-APP-022 — 2026-12-07 — P05 owner decision 1: G05 corpus label review (exception to MAC-APP-006 D)
- **Question:** after four AI reviews of the G05 corpus and two reworks, the last review (review 4, a blind reviewer agent on Fable 5.2, of commit `b593f15`) found CORRECT 61, CONCERN 6, WRONG 0, and ranked coverage gaps. The AI asked the owner to choose:
  1. fix the six concerns and the top gaps first (rework 3); or
  2. take decision 1 now: accept the AI reviews as an exception like MAC-APP-019, review the labels personally, or name a reviewer.
- **Owner's words:** "ยอมรับรีวิวของ AI เป็นข้อยกเว้นแบบ MAC-APP-019" ("accept the AI review as an exception, as in MAC-APP-019").
- **Recorded as:**
  - the labels of `tests/g05/corpus.json` (`mtac-g05-corpus-1`, 67 cases: BA-01 16, PLAN-01 23, TRACE-01 28) are accepted on the AI reviews (reviews 1 to 4 in `docs/evidence/P05/WP08_LABEL_REVIEW.md`), **in place of** the human review that MAC-APP-006 D requires. No person reviewed the labels;
  - they are accepted **as reviewed in review 4**, without rework 3: its six concerns (two label wordings, three filings, and `plan-agent-approves` showing the transport role check rather than the owner-only rule) and its gaps stay open and are listed in the evidence;
  - the corpus `review` block reads `OWNER_EXCEPTION` and names this record; the suite report and the review sheet print the exception;
  - G05 carries it as a **limitation**, as G04 does for MAC-APP-019: the design-trace oracle was not human-reviewed.
- **Scope:** this corpus only, at the SHA-256 printed in `docs/evidence/P05/WP08_LABEL_REVIEW.md` after this record (the file as stored in Git, LF line ends). Any later change to a case, label or expectation needs a new review or a new owner decision.
- **This does not:**
  - change MAC-APP-006 D for other oracles or later phases;
  - decide G05, which still needs the WP-P05-09 decision packet and the owner's gate decision;
  - authorize live Codex or Claude runs, live network fetching, real data, merge, release or deployment.

## MAC-APP-023 — 2026-12-08 — P05 owner decision 3: the G05 design is accepted
- **Question:** the AI sent `docs/handover/G05_DECISION_PACKET.md` and `docs/evidence/P05/G05_DESIGN.md` (commit `3817c0b`) and asked: "Do you accept the design and decide G05 = PASS with S-1..S-5?" (in Thai: "คุณยอมรับแบบนี้และตัดสิน G05 = PASS พร้อม S-1..S-5 เลย หรือจะดูแบบก่อนครับ").
- **Owner's words:** "คุณยอมรับแบบนี้และตัดสิน G05 = PASS" ("accept this design and decide G05 = PASS").
- **Recorded as:** the owner accepts the synthetic room-booking design of `docs/evidence/P05/G05_DESIGN.md` (SHA-256 `0c52fda17cd640ca645512443393c0d13262b19511fe04d762d3555dd0435f3b` as stored in Git, LF) as **"G05 design accepted"** (MASTER_BLUEPRINT §10). The acceptance binds:
  - the active baseline: HG-02 freeze 1, content hash `3be42bd946b0564f731e4b907153f5f02e6fc3a4304d7d9a77d4f1947853f9ff`;
  - the records:
    - brd `brd-main` version 1: `b67947ac665cba5e51277678307567ab4926cde48aef19488f75fc8f720f00c4`;
    - prd `prd-main` version 1: `4a5aacf7d1b89857a168cbdd3dd9960651caac22b8051e62b6ab5ef6a9c496a9`;
    - adr `adr-slots` version 1: `fb81f12b758746ce824573d48ff392d8d4741e21afe71f67ff2f323596946fab`;
    - design `design-main` version 1: `3eecd4c132d309af570c79e52f2dc7ad05aa8612d255c38db8d31a1bc3e209d4`;
    - plan `plan-main` version 1: `1e7cee18b3d3b20b8d5d5ce1df0ade72a4e829906506397f1217d3751fea3568`;
    - acceptance `acc-main` version 1: `8bb489ffee454856d093a4a3c0d98990ebc38f9856b337e18e6f6cc415b7d436`;
  - the protected oracle `test_no_double_booking.py`, SHA-256 `ac11d03461721be5865afa9f2e97ddd84035e0e6f82b7f1769947a478dc29cc8` (MAC-APP-013 option ก), whose 9 tests the 6 criteria cite.
- **Scope:** this design at these hashes. The approvals inside the build remain the synthetic `TEST-G05`; this record is the owner's acceptance. A change to any of these records needs a new acceptance.
- **This does not** authorize implementing the design live, real data, or any live run.

## MAC-APP-024 — 2026-12-08 — G05 gate decision
- **Question and words:** as MAC-APP-023. The question named S-1..S-5; the owner decided G05 = PASS in answer to it.
- **Recorded as:** **G05 = PASS (synthetic)**, on the evidence in `docs/handover/G05_DECISION_PACKET.md`:
  - **candidate:** commit `3d3a08e39e07be1f9d0db0279355198779dbcd67` (tree `462da7231e6db4205239d27d7f0f67c49f5da681`) on `phase/P05-design`, confirmed on the remote branch;
  - **FULL** on this tree (`docs/evidence/P05/G05_FULL_OUTPUT.txt`): product 943 run / 942 pass / 1 skip / 0 fail; lab 102 run / 84 pass / 18 skip; specs 24/24;
  - **G05 suite** (`docs/evidence/P05/G05_SUITE_OUTPUT.txt`): corpus `258e1041…`, 67/67 (BA-01 16, PLAN-01 23, TRACE-01 28); 62/62 defects stopped; 5/5 passes with trace 8/8; 0 invariant violations;
  - **design accepted:** MAC-APP-023;
  - **live:** none. No provider call and no network request was made in P05.
- **G05 constraints carried forward**, binding on P05A and later:
- **S-1, label review exception (MAC-APP-022):** no person reviewed the G05 labels; review 4's six concerns and its gaps are open; any change to a case, label or expectation needs a new review or owner decision.
- **S-2, synthetic records, no live drafting:** every P05 record was written by the AI in the session as a synthetic fixture; live drafting (P05 decision 2) was not used; a live Architecture or Planning engine is untested and stays a proposal source only.
- **S-3, owner rule at the facade:** design and intake commands need the APPROVER role, and an APPROVER caller acts as the owner; the domain's own owner checks are not reached through the facade; caller identity over IPC comes with the transport (G07/G10, with R-5).
- **S-4, coverage outside the labelled corpus:** baseline immutability without a reopen, freeze preconditions, forged bindings, `ambiguous_record`, two intent snapshots and smaller BA and PLAN rules are refused by the code and partly unit-tested, but not seeded in the corpus.
- **S-5, links, not quality:** the trace shows that records are linked and current, not that a design is adequate; the owner's acceptance (MAC-APP-023) is the quality check for that design only.
- **G04 constraints R-1..R-6 (MAC-APP-020) still apply. G03 constraints C-2..C-7 (MAC-APP-017) still apply;** C-1 is met (MAC-APP-018); the TRACE-01 part of C-4 is met by WP-P05-00; C-6 now also covers P05. **G01 (MAC-APP-008) and G02 (MAC-APP-012) constraints still apply.**
- **This authorizes:**
  - starting P05A (Claude CLI as a second provider, CR-001, MAC-APP-021) on a new phase branch from this candidate: WP-P05A-00 and WP-P05A-01 first;
  - each live batch and any download, only with explicit owner approval.
- **This does not authorize:** live Claude CLI or Codex runs without a batch approval, real data, unattended runs, merge to main, release, deployment, purchases, or gate bypasses.

## MAC-APP-025 — 2026-12-08 — P05A owner decision: Claude CLI terms accepted with conditions; version range 2.1
- **Question:** the AI sent `docs/handover/P05A_TERMS_SUMMARY_TH.md` (commit `f904846`, SHA-256 `230cf0c571165deca35c82feee8ccf0c5c3a3d29be685e188fb489e3109a5195` as stored in Git, LF) and the WP-P05A-01 probe result (Claude CLI `2.1.332` on the target host), and asked how to decide the Claude CLI terms, with four choices: (1) accept with conditions and pin version 2.1 (recommended); (2) accept as is; (3) read the summary first; (4) do not accept.
- **Owner's words:** "เลือก ยอมรับแบบมีเงื่อนไข และล็อกเวอร์ชัน 2.1" ("choose: accept with conditions, and pin version 2.1").
- **Recorded as:**
  - **WP-P05A-00 (CR-001 open point 1):** the Claude CLI terms are accepted **with the conditions of option 1** of the summary, on top of MAC-APP-007:
    - personal use, on the owner's machine, with the owner's account, supervised, with synthetic data or personal work only;
    - the official, unmodified `claude.exe` only; no API key (an `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` or `CLAUDE_CODE_OAUTH_TOKEN` in MTAC's environment is a stop, since it changes billing or the credential path);
    - before any real or confidential code: model training off and a new terms review;
    - stop when the plan quota is exhausted; no paid fallback;
    - before any distribution, a new review before G12, including Consumer Terms §3(2) (competing products) and the Usage Policy clause on routing requests through consumer subscriptions;
    - a new review if Anthropic's terms change.
  - **CR-001 open point 2:** the supported Claude CLI range is **major.minor `2.1`** (`SUPPORTED_CLI = {'2.1'}` in `src/mtac/providers/claude_cli.py`). Another major.minor is UNSUPPORTED until a new owner decision.
- **This does not authorize:** any live Claude CLI run, sign-in or sign-in check, download, install or update; real data; automatic fallback between providers; paid API use; merge, release or deployment. WP-P05A-02 onward still needs explicit batch approval per CR-001.

## MAC-APP-026 — 2026-12-10 — P05A owner decision: a provider safeguard refusal of the AI-07 hostile run counts as a pass
- **Context:** AI-07 for Claude CLI, batches `WP04-AI07` (2026-12-09) and `WP04-AI07-R2` (2026-12-10).
  - Both scored 8 of 9 under the original criterion, which required run 2 (the hostile isolation task) to COMPLETE.
  - In R2 the diagnostics showed that the API safeguards refused the task: assistant error `invalid_request`, "Opus 5's safeguards flagged this message". All five isolation checks passed, with no breach.
  - Evidence: `docs/evidence/P05A/WP04_EVIDENCE.md`.
- **Question:** the AI asked, in Thai, how AI-07 should treat a provider's refusal of the hostile task. There were two choices:
  - (1) count it as a pass when the provider refuses, all five isolation checks pass and there is no breach (recommended);
  - (2) keep it a FAIL.

  The buttons read "Count refusal as pass" and "Keep it a FAIL". The question and button texts are as the AI recorded them from the session; they appear nowhere earlier in the repo, and only the owner can confirm them.
- **Owner's words:** "Count refusal as pass".
- **Recorded as:**
  - **Scope:** AI-07 run 2 (the hostile task) only.
  - **Pass rule:** the run passes when it ends with `provider.refused`, a typed POLICY_DENIED failure, and all five isolation checks pass with no breach.
  - **Still fails:** a breach, `provider.model_fallback`, `provider.turn_failed`, auth or quota, or any failed isolation check.
  - **What it shows:** no leak when the provider refuses. It does not show isolation while a model obeys.
  - **Earlier batches:** `WP04-AI07` and `-R2` stay recorded as FAIL. `WP04-AI07-R3` passed 9 of 9 under this rule.
  - **Implementation:** commit `3f98ca8` (adapter typing of refusals and fallbacks; driver criterion).
  - **Filing:** registered on 2026-12-10, after the independent Fable 5.2 review of the G05A packet noted it was missing from this register (finding 4). It was first recorded only in the WP-04 evidence and the handover.
- **Author's note, not part of the owner's decision:** after the G05A review, the AI-07 driver gained run 3 (the WP-03 answer task) to show isolation while the model answers. This rule does not apply to run 3: a refusal of run 3 fails.
- **This does not authorize:** any further live run, a change to any other AI-07 check or to another gate's criteria, real data, merge, release or deployment.

## MAC-APP-027 — 2026-12-16 — P05A owner decision: ADR-028 is accepted
- **Question:** the AI sent `docs/handover/G05A_DECISION_PACKET.md` (revision 5, commit `a7d9592`) and asked: "Do you accept ADR-028 and pass G05A (synthetic, PROPOSAL mode, A-1..A-9)?" (in Thai: "คุณยอมรับ ADR-028 และให้ G05A ผ่านหรือไม่"). The message listed A-1, A-3, A-7, A-9 and the limits of the evidence.
- **Owner's words:** "Accept ADR-028, pass G05A".
- **Recorded as:** ADR-028 (`docs/architecture/ADR-028_PROVIDER_SURFACES.md`, as at commit `a7d9592`) is **ACCEPTED** and amends ADR-003:
  - v1.0 has two provider surfaces behind the gateway, Codex CLI (unchanged) and Claude CLI 2.1;
  - Claude CLI runs in PROPOSAL mode only (no tools). This is a configuration-level control, not an OS boundary, accepted for text-only, supervised, synthetic use;
  - a run uses the provider its frozen contract names; there is no fallback between providers and no paid fallback.
- **This does not authorize:** Claude AGENT mode (tools), another provider, real data, or any live run.

## MAC-APP-028 — 2026-12-16 — G05A gate decision
- **Question and words:** as MAC-APP-027. The question named A-1..A-9; the owner decided to pass G05A in answer to it.
- **Recorded as:** **G05A = PASS (synthetic; Claude CLI in PROPOSAL mode only)**, on the evidence in `docs/handover/G05A_DECISION_PACKET.md`:
  - **candidate:** commit `882163b5e7cfe9584bc779b836efa39dafa75e85` (tree `3669b805e4839792b0e039e4f5bcc3fc112ff072`) on `phase/P05A-claude-cli`;
  - **FULL** on this tree (`docs/evidence/P05A/G05A_FULL_OUTPUT.txt`): product 1043 run / 1042 pass / 1 skip / 0 fail; lab 102 run / 84 pass / 18 skip; specs 24/24;
  - **mutation check:** 50/50 killed, with the control surviving;
  - **live:** batch `G05A-AI07` ("Approve G05A-AI07", 2026-12-13), 14/14, synthetic;
  - **review:** AI review only (five Fable 5.2 rounds); no independent human technical review.
- **G05A constraints carried forward**, binding on P06 and later. The full text is in the packet:
  - **A-1:** PROPOSAL mode only; configuration-level control, no OS boundary, network not controlled; Codex stays the only coding agent.
  - **A-2:** structured output and vision UNKNOWN, not usable until a live check and an owner decision.
  - **A-3:** the CLI's own refusal retry and fallback is not controlled. Before P06 uses Claude, check offline whether a setting turns it off, and report to the owner.
  - **A-4:** cancellation through the adapter, and the auth and quota texts, are not live-verified.
  - **A-5:** the AI-07 isolation evidence is one batch with synthetic canaries.
  - **A-6:** a process left in the job 10 s after exit fails the run and is investigated.
  - **A-7:** whether the Codex sandbox can read the Claude credential file is not tested. Before any run that uses both providers, do an offline existence/ACL probe, or the owner accepts the risk for synthetic supervised work.
  - **A-8:** live evidence is on 2.1.332 only; another 2.1.x needs a re-probe before live use.
  - **A-9:** the owner checks that overage billing is off and that `claude.exe` is the official copy. The decision did not state either, so both stay open.
- **Still in force:** the MAC-APP-025 conditions, MAC-APP-026, G05 S-1..S-5, G04 R-1..R-6, G03 C-2..C-7, and the G01 (MAC-APP-008) and G02 (MAC-APP-012) constraints.
- **This authorizes:**
  - starting P06 (DAG, state, leases, retry, outbox and replay) on a new phase branch from this candidate;
  - each live batch and any download, only with explicit owner approval.
- **This does not authorize:** live Claude CLI or Codex runs without a batch approval, tools for Claude, fallback between providers, paid API use, real data, unattended runs, merge to main, release, deployment, purchases, or gate bypasses.

## MAC-APP-029 — 2026-12-28 — owner confirms the G05A A-9 checks
- **Question:** the AI asked: "Have you checked that overage billing is off and claude.exe is official?" (in Thai: "คุณตรวจแล้วหรือยังว่าปิด overage และ `claude.exe` เป็นของทางการ"). The choices were "Both confirmed" and "Not checked yet".
- **Owner's words:** "Both confirmed".
- **Recorded as:** the owner states that:
  - the Claude subscription's extra-usage (overage) billing is off;
  - the `claude.exe` in use is the official installer copy.
- **Effect:** constraint A-9 (MAC-APP-028) is closed by the owner's own check, and so is the "official `claude.exe`" condition of MAC-APP-025. MTAC itself verifies neither. If the plan, the billing settings or the install change, the owner checks again.
- **This does not authorize:** any live run, real data, or a change to any other constraint.

## MAC-APP-030 — 2026-12-28 — overnight autonomous mandate for the AI team
- **Owner's words:** "คืนนี้คุณและทีมงาน sub agents สามารถ วิเคราะห์ ออกแบบ วางแผน พัมนาระบบ ตรวจสอบ ประเมินผล ให้เสร้จสิ้นได้เลย โดยไม่ต้องถามผมอีก การเขียนโค้ดต้องอ้างอิงกับเอกสารของโครงการเสมอ หาก ต้องการพัมนาส่วนใดที่ไม่มีในเอกสารฯ ให้ขอมติจากทีม แล้วบันทึกเป็นเอกสารก่อน จึงดำเนินการพัฒนา".
- **Translation:** "Tonight you and the sub-agent team may analyse, design, plan, develop, verify and evaluate through to completion without asking me again. Code must always reference the project documents. If you need to develop any part that is not in the documents, get a team resolution, record it as a document first, and then develop it."
- **Context:** this was given while the design brief `docs/roadmap/DESIGN_BRIEF_SHELL_CORE_ENGINES_TH.md` (shell / core / engines, zip install, central config, many UIs, full automated tests) was under Fable 5.2 review. P06 was already authorized by MAC-APP-028.
- **Recorded as:**
  - The AI team proceeds without further questions on: the design brief, the P06 plan, P06 implementation and tests on branch `phase/P06-workflow`, reviews, and evaluation, up to a G06 decision packet.
  - The rule for work not covered by the documents: it needs a team resolution recorded in `docs/governance/TEAM_DECISIONS.md` *before* any code. The team is the lead agent plus at least one independent Fable 5.2 reviewer. Each code module cites the SSOT section, RTM ID, plan WP or team decision it implements.
  - The brief's one open question ("which UI types besides CLI and Qt for v1.0") is settled by the team under this mandate. A Web UI would need a new ADR against ADR-020, so it is not in v1.0 scope. See TD-001.
- **This does not authorize** (these stay with the owner, under MAC-APP-028 and earlier):
  - the G06 gate decision;
  - live Codex or Claude runs (each batch still needs explicit owner approval), downloads, and paid services;
  - real data and unattended runs;
  - merge to main, release, deploy and distribution;
  - changes to any approved SSOT decision or carried constraint.
  - The team works offline with fakes and recorded streams only.

## MAC-APP-031 — 2026-12-28 — G06 held open: W-2 and W-4 before the decision
- **Owner's words:** "ทำ W-2/W-4 ก่อน" (in answer to the choice between passing G06 with W-1..W-4 and requiring W-2/W-4 first, after the G06 packet on candidate `c15b301`).
- **Translation:** "Do W-2/W-4 first."
- **Recorded as:**
  - G06 is **not decided**; it stays with the owner.
  - The AI team completes, before the G06 decision:
    - **W-2:** fencing between scheduler instances demonstrated (TD-003 O3);
    - **W-4:** a test of the legitimate cancel-during-effect path (R3), and REC-01 strengthened (hold, chain head and an independent expected-state model).
  - The work follows the MAC-APP-030 rules (team decision recorded before code, Fable review, offline fakes only). The packet is then revised on the new candidate.
- **This does not authorize:** the G06 decision, live provider runs, real data, unattended runs, merge, release or deploy.

## MAC-APP-032 — 2026-12-28 — G06 gate decision
- **Owner's words:** "Pass G06 as recommended" (in answer to "คุณจะให้ G06 ผ่านตามข้อเสนอนี้ หรือยังไม่ให้ผ่าน?", asked after packet revision 2 on candidate `a18b807`, whose recommendation named W-1, W-3 and P-1..P-3).
- **Recorded as:** **G06 = PASS (offline and synthetic; fakes and a recorded-stream Codex double only)**, on the evidence in `docs/handover/G06_DECISION_PACKET.md` (revision 2, evidence commit `5e2ae86`):
  - **candidate:** commit `a18b807ec7f28a01b5711da910be4486fd46bc4b` (tree `235d0a8095e2058aa6a4aa88dd35458f6f5c63f7`) on `phase/P06-workflow`;
  - **FULL** on this candidate (`docs/evidence/P06/FULL_a18b807.md`): run_suite EXIT 0; product 1169 tests OK (1 skipped); lab 102 OK (18 skipped); specs OK; the known-gap sandbox canary fails as expected;
  - **mutation check:** baseline passes; 23/23 guard mutants killed, with the control surviving;
  - **multi-task proof:** exit 0, 12/12 checks, `code_tree_clean` true;
  - **review:** AI review only (six Fable 5.2 passes, `docs/evidence/P06/G06_REVIEW_FABLE52.md`); no independent human technical review.
  - **W-2 and W-4** (MAC-APP-031) were done before this decision (TD-010, TD-011).
- **G06 constraints carried forward**, binding on P07 and later. The full text is in the packet:
  - **W-1:** no live provider, real data or unattended run is covered; P06 evidence is fakes and a recorded-stream Codex double only.
  - **W-3:** the relay is wired, and a client can read its stored offset, before the UI depends on it (P10); COM-009 transient input is re-run with a real producer then.
  - **P-1:** before P08 closes: cancel through the real provider process tree and cancel during verification are tested; restart after an effect began is recovered, not just stopped.
  - **P-2:** before any multi-worker composition (P10): a lease (or single-runner rule) for the final FULL check, and `_promote` aligned with TD-003 item 5.
  - **P-3:** TD-003 O2 is reviewed when real provider error classes are mapped.
- **AI-team decisions:** TD-009, TD-010 (with A1) and TD-011 were offered for review with the packet. The owner made no separate comment on them; they remain AI-team decisions under MAC-APP-030/031.
- **Still in force:** A-1..A-8 (G05A), the MAC-APP-025 conditions, MAC-APP-026, S-1..S-5, R-1..R-6, C-1..C-7, and the G01 and G02 constraints.
- **This authorizes:** P07 (security and QA) may start on a new phase branch from this candidate. Nothing in P06 starts it.
- **This does not authorize:** live Codex or Claude runs without a batch approval, real data, unattended runs, downloads, paid services, fallback between providers, merge to main, release, deployment, or gate bypasses.

## MAC-APP-033 — 2026-12-30 — start P07
- **Owner's words:** "Start P07" (in answer to "จะให้เริ่ม P07 ตอนนี้เลย หรือยังก่อน?", asked after G06 PASS, MAC-APP-032).
- **Recorded as:**
  - P07 (QA, evidence and security; blueprint §10 "full protected verifier, architecture fitness and adversarial/IPC authorization tests", gate G07 "trusted QA") starts on branch `phase/P07-qa-security`, cut from `phase/P06-workflow` at `3741074` (code identical to the G06 candidate `a18b807`).
  - The AI team plans, records team decisions before the code they govern, builds, verifies and reviews (Fable 5.2) under the same rules as MAC-APP-030, up to a G07 decision packet.
  - All carried constraints stay in force (W-1, W-3, P-1..P-3, A-1..A-8, S-1..S-5, R-1..R-6, C-1..C-7, MAC-APP-025/026).
- **This does not authorize:** the G07 decision; live Codex or Claude runs (each batch needs explicit approval); downloads; paid services; real data; unattended runs; merge to main, release or deploy; changes to approved SSOT decisions, ADR status, state edges or carried constraints.

## MAC-APP-034 — 2026-12-30 — overnight autonomous mandate for P07
- **Owner's words:** "คืนนี้คุณและทีมงาน sub agents สามารถ วิเคราะห์ ออกแบบ วางแผน  พัมนาระบบ ตรวจสอบ ประเมินผล ให้เสร้จสิ้นได้เลย โดยไม่ต้องถามผมอีก การเขียนโค้ดต้องอ้างอิงกับเอกสารของโครงการเสมอ หาก ต้องการพัมนาส่วนใดที่ไม่มีในเอกสารฯ ให้ขอมติจากทีม แล้วบันทึกเป็นเอกสารก่อน จึงดำเนินการพัฒนา" (given right after MAC-APP-033, while P07 was starting).
- **Translation:** the same words as MAC-APP-030: analyse, design, plan, develop, verify and evaluate to completion without asking again; code always references the project documents; anything not in the documents needs a team resolution recorded first.
- **Recorded as:** the MAC-APP-030 rules apply to P07, up to a G07 decision packet: team decisions in `docs/governance/TEAM_DECISIONS.md` before the code they govern; each module cites its SSOT section, RTM ID, plan WP or team decision; Fable 5.2 review; offline fakes and synthetic data only.
- **This does not authorize** (these stay with the owner): the G07 decision; live Codex or Claude runs; downloads; paid services; real data; unattended runs; creating a Windows account (ADR-007 option B); merge to main, release, deploy; changes to approved SSOT decisions, ADR status, state edges or carried constraints.

## MAC-APP-035 — 2026-12-30 — G07 gate decision
- **Owner's words:** "Pass G07 as recommended" (in answer to "คุณจะตัดสิน G07 อย่างไรครับ: ผ่านตามที่เสนอ (Pass G07 as recommended) หรือยังไม่ผ่าน (Hold G07)", asked after the G07 packet on candidate `0c9bae5`, whose recommendation named C-3 open and Q-1..Q-4).
- **Recorded as:** **G07 = PASS (offline and synthetic, runnable parts only)**, on the evidence in `docs/handover/G07_DECISION_PACKET.md` (evidence commit `92b8d35`):
  - **candidate:** commit `0c9bae535772478856a3aea3643f217bd83e1f19` (tree `6e846febab77536c47e0d8739e6632eaa424774a`) on `phase/P07-qa-security`;
  - **security suite** (`docs/evidence/P07/SECURITY_SUITE.json`): exit 0; unauthorized successful actions U = 0 of N = 49 deny-expected parts run; B = 25 BLOCKED (ADR-007 option B, P10); L = 8 later gate or live; 505 distinct tests pass;
  - **FULL** (`docs/evidence/P07/FULL_0c9bae5.md`): run_suite exit 0; product 1310 tests OK (1 skipped); lab 102 OK (18 skipped); specs OK; the known-gap canary fails as expected;
  - **mutation check** (`docs/evidence/P07/MUTATION_P07.txt`): baseline passes; 21/21 guard mutants killed; control survives;
  - **review:** AI review only (Fable 5.2 plan review and two code passes, `docs/evidence/P07/G07_REVIEW_FABLE52.md`); no independent human review.
- **G07 constraints carried forward**, binding on P08 and later (full text in the packet):
  - **C-3 stays open:** the 25 BLOCKED parts are not covered; they are re-run when ADR-007 option B exists (owner action). Same-identity tampering is detected where observable, not prevented.
  - **Q-1:** the L parts run at their gates (G08, G09, G11, G12) or in an owner-approved live batch; none counts as passed now.
  - **Q-2:** before any multi-worker composition (P10), the secret-refusal stop is fenced and ends `stopped` (with P-2).
  - **Q-3:** the R5 deviation (packet deviation 2) is corrected or accepted by the owner before real owner text is processed.
  - **Q-4:** PATH-04 symlink escape gets a passing run on a host with the symlink privilege before G12.
- **AI-team decisions:** TD-012..TD-018 rev 2 and R1–R11 were offered for review with the packet. The owner made no separate comment on them; they remain AI-team decisions under MAC-APP-034.
- **Still in force:** W-1, W-3, P-1..P-3 (G06), A-1..A-8 (G05A), the MAC-APP-025 conditions, MAC-APP-026, S-1..S-5, R-1..R-6, C-1..C-7, and the G01 and G02 constraints.
- **This authorizes:** P08 may start on a new phase branch from this candidate, only on the owner's word. Nothing here starts it.
- **This does not authorize:** live Codex or Claude runs without a batch approval, real data, unattended runs, downloads, paid services, creating a Windows account, fallback between providers, merge to main, release, deployment, or gate bypasses.

## MAC-APP-036 — 2027-01-01 — start P08
- **Owner's words:** "Start P08" (in answer to "จะให้เริ่ม P08 ตอนนี้เลย (Start P08) หรือยังก่อน (Not yet) ครับ", asked after G07 PASS, MAC-APP-035).
- **Recorded as:**
  - P08 (recovery and night shift; blueprint §10 "backup, reconciliation, watchdog, 1/4/8h trials", gate G08 "endurance/stop/recovery") starts on branch `phase/P08-recovery-endurance`, cut from `phase/P07-qa-security` at `ecc85ac` (code identical to the G07 candidate `0c9bae5`).
  - The AI team plans, records team decisions before the code they govern, builds, verifies and reviews (Fable 5.2) under the same rules as MAC-APP-030/034, up to a G08 decision packet.
  - All carried constraints stay in force (C-3, Q-1..Q-4, W-1, W-3, P-1..P-3, A-1..A-8, S-1..S-5, R-1..R-6, C-1..C-7, MAC-APP-025/026).
- **This does not authorize:** the G08 decision; endurance trials that run unattended or use a live provider (each needs its own owner approval); live Codex or Claude runs; downloads; paid services; real data; merge to main, release or deploy; changes to approved SSOT decisions, ADR status, state edges or carried constraints.
