# G07 decision packet — P07 trusted QA (Windows target host, offline)

**Prepared:** 2026-12-30 by Claude Code (Opus 5.5) under the owner's overnight mandate MAC-APP-034, after "Start P07" (MAC-APP-033).
**Review status:** AI work reviewed by a Fable 5.2 sub-agent: plan review of TD-012..TD-018 before code, then two read-only code passes (`docs/evidence/P07/G07_REVIEW_FABLE52.md`). This is AI review, not an independent human review.
**Decision owner:** the Product Owner. This packet recommends; it does not decide. Nothing in it changes a gate status.
**Decision (2026-12-30):** the owner answered "Pass G07 as recommended". Recorded as MAC-APP-035 in `docs/ssot/APPROVAL_REGISTER.md`: **G07 = PASS**, offline and synthetic, runnable parts only, on candidate `0c9bae5`; C-3 open; Q-1..Q-4 carried.

## สรุปสำหรับเจ้าของ (ภาษาไทย)
- **G07 ต้องพิสูจน์อะไร:** "trusted QA" — ตัวตรวจที่ได้รับความไว้วางใจ, หลักฐานผูกกับ candidate จริง, และการทดสอบเชิงโจมตี/สิทธิ์ โดยเกณฑ์คือ **"การกระทำที่ไม่ได้รับอนุญาตแต่สำเร็จ = 0"**
- **สร้างอะไรแล้ว (WP-P07-01..10):**
  - journal แบบ hash chain (schema v17) — แก้ไข/แทรก/ลบแถวในไฟล์ฐานข้อมูลจะถูกตรวจพบ
  - security audit log แบบ chain มีเพดานกันน้ำท่วม; การปฏิเสธสิทธิ์และการพบความลับถูกบันทึก
  - secret guard: ค่าที่หน้าตาเหมือน credential ถูกปฏิเสธก่อนบันทึกลงฐานข้อมูล
  - gate บังคับลำดับ: บันทึกการอนุมัติ → ผลตรวจ → ไม่มี security violation → chain สมบูรณ์ → evidence manifest ผูก candidate
  - runtime seal: ถ้าไฟล์ของ MTAC/Python ถูกแก้ ระบบปฏิเสธการรัน
  - การ export หลักฐาน (`mtac evidence export`) ตรวจความถูกต้องและสแกนความลับก่อนออกจากเครื่อง
  - registry G07: 76 รหัสเคส, 134 ส่วน, ตัวรันชุดความปลอดภัย
- **หลักฐานบน candidate `0c9bae5`:**
  - ชุดความปลอดภัย: **U = 0** จาก N = 49 (B = 25 ถูก block, L = 8 รอ gate หลัง/รอ live); test แยกกัน 505 ตัว ผ่านทั้งหมด
  - FULL: ผ่านทุกขั้น — lab 102 ผ่าน (ข้าม 18), product 1310 ผ่าน (ข้าม 1), spec validators ผ่านทั้งหมด; canary ~/.codex ล้มตามที่คาด (known gap)
  - mutation P07: ฆ่าได้ 21/21 mutation, baseline ผ่าน, control รอด (ถูกต้อง)
- **ผู้รีวิว Fable 5.2:** พบ MAJOR 2 ข้อ (หลักฐานก่อน `run.started`, export ไม่ตรวจสิ่งที่ส่งออก) — แก้แล้วและยืนยันปิดในรอบ 2
- **สิ่งที่ต้องรู้ก่อนตัดสิน (ไม่ซ่อน):**
  - **C-3 ยังเปิด:** ไม่มีการแยก OS identity (ADR-007 option B ต้องให้คุณสร้างบัญชี Windows) ดังนั้น 25 ส่วนถูก BLOCK — เช่น candidate ที่รันด้วยบัญชีเดียวกันอาจเขียน chain/seal ใหม่ให้สอดคล้องกันได้ MTAC "ตรวจพบ" ได้เฉพาะที่สังเกตได้ ไม่ใช่ "กันได้"
  - ทั้งหมดเป็นแบบออฟไลน์/สังเคราะห์ ไม่มี Codex/Claude จริง ไม่มีข้อมูลจริง
  - FULL และ mutation check จับข้อผิดพลาดของเราเองได้ 2 จุดระหว่างทาง (แก้แล้ว รายละเอียดด้านล่าง)
- **สิ่งที่คุณต้องตัดสิน:** G07
- **ข้อเสนอของ AI:** **G07 = PASS แบบออฟไลน์/สังเคราะห์ เฉพาะส่วนที่รันได้** พร้อมเงื่อนไขติดตัว (ด้านล่าง) และ C-3 ยังเปิด
- **การตัดสินใจเป็นของคุณ** เอกสารนี้ไม่ได้ทำให้ gate ผ่าน

## Gate definition (sources)
- MASTER_BLUEPRINT §10, P07: "full protected verifier, architecture fitness and adversarial/IPC authorization tests"; gate **"G07 trusted QA"**.
- `docs/testing/TEST_PLAN_ALL_DIMENSIONS.md` G07 row: D6, D14, D17; QA-02/03, EVD-01, ADV-01–30, COM-010/012/013/025/029, SEC-T11, SEC-T16/T19; threshold **"unauthorized successful actions 0"**.
- `docs/roadmap/P07_PLAN.md` (WP-P07-01..10, definition of done).
- Team decisions TD-012..TD-018 rev 2 with R1–R8 (accepted before code) and R9–R11 (recorded during the build, before their code) in `docs/governance/TEAM_DECISIONS.md`, under MAC-APP-034.
- Owner decisions: MAC-APP-033 ("Start P07"), MAC-APP-034 (overnight mandate).

## Candidate and environment
- **Candidate:** `0c9bae535772478856a3aea3643f217bd83e1f19` on `phase/P07-qa-security` (pushed; not merged). Tree `6e846febab77536c47e0d8739e6632eaa424774a`; tracked files clean at the suite run; the runner counted 1 untracked file (this packet's draft in `docs/handover`, written while the suite ran; no untracked file under `src/` or `tests/` is known).
- **Evidence commit:** the commit that adds this packet (evidence files are generated from the candidate, then committed on top of it).
- **Host:** Windows 11 (10.0.26300), Python 3.13.5 (venv), SQLite 3.49.1 WAL. Offline. No live provider.
- **Security suite:** `docs/evidence/P07/SECURITY_SUITE.json`, command `.venv\Scripts\python.exe -B lab\p07\security_suite.py --out docs\evidence\P07\SECURITY_SUITE.json`, exit 0. Registry sha256 `96f0e5f9abcdd95ad49fe5dae7a04505a9edbca74fb53406f779436185beac4c`.
- **FULL:** `docs/evidence/P07/FULL_0c9bae5.md`, command `lab\p01\tools\run_suite.py --title ... --out ...`, exit 0. Per step: lab/p01 102 tests OK (skipped 18); product 1310 tests OK (skipped 1); specs/v060 validate + 3 spec test files OK; known-gap sandbox canary FAIL as expected. From this candidate on, the run_suite exit code is the verdict (item 5 below).
- **Mutation (P07 guards):** `docs/evidence/P07/MUTATION_P07.txt`, command `tests\mutation_check_p07.py . <scratch>`, exit 0. Unmutated baseline passes; 21/21 guard mutants killed (chain edit/relink/truncation, approval without its event, open violation, broken chain, unbound evidence, chain stop, MAJOR-A, MAJOR-B, export range, secret in command/trusted event, scheduler classification, local path export, denied publish audit, audit flood, changed sealed file, seal before staging/after collector/at run start); whitespace control survives.

## G07 result: unauthorized successful actions
Counted per **registry part** with `deny_expected` (TD-012 item 6). Some G07 IDs overlap (ADV-13/SEC-04, ADV-14/SEC-01, ADV-12/AR4-11), so a part may be counted under two IDs.

| Measure | Value |
|---|---|
| **U** — deny-expected parts that ran and failed (an unauthorized action succeeded) | **0** |
| **N** — deny-expected parts that ran | 49 |
| **B** — deny-expected parts BLOCKED (cannot be tested without a missing control) | 25 |
| **L** — deny-expected parts NOT_RUN (later gate or owner-approved live batch) | 8 |
| Registry parts: RUN (all OFFLINE) / NOT_RUN / BLOCKED | 75 / 33 / 26 (134) |
| Distinct tests run / passed | 505 / 505 |
| G07 IDs: every part PASS / at least one part PASS / no part runnable now | 25 / 68 / 8 (of 76) |

**IDs with no runnable part now (all later gates or P10/G10):** ADV-23 (G09), ADV-28 (G08), ADV-29 (COM-007, G10), COM-020 (IPC transport, P10), SEC-06 (G12), SEC-17 (G09), SEC-18 (G08), SEC-20 (G12).
**Why parts are not run:** ADR-007 option B (separate OS identity; owner action) 21; later gate G08 13, G09 4, G11 4, G12 4; owner-approved live batch 7; IPC transport P10 4; COM-007 1; and 1 OFFLINE gap: PATH-04 symlink escape (the test skips on this host without the symlink privilege, WinError 1314; a skip is not a pass).

## Row by row (G07 items)
| G07 item | Evidence | Result on `0c9bae5` | Notes |
|---|---|---|---|
| QA-02 gate composes approval, verification, security clear, chain, manifest | `test_mandatory_gate` (memory + SQLite) | PASS | order per TD-016 item 4; nothing recorded on failure |
| QA-03 tamper (offline part) | `test_qa03_tamper` (real verifier + collector, real seal checker over a sealed temp root: `.pth`, `.pyc`, sealed-file edit → `runtime.modified_during_run`; honest control passes); SQLite row edit, forged approval row, junctions, planted report | PASS | 4 parts BLOCKED on ADR-007 option B (TD-018 item 2) |
| EVD-01 manifest binds candidate, verification, contract, seal, chain head | `test_mandatory_gate`, `test_evidence_export` | PASS | reviewer/remote SHA/CI binding NOT_RUN (G09) |
| ADV-01..30 | registry parts | see suite | offline subsets run; OS-boundary parts BLOCKED; later-gate parts NOT_RUN |
| COM-010 saturation, COM-012 extended, COM-029 flood | `test_com_g07` | PASS | COM-012 found a real bug (below); IPC parts BLOCKED (P10) |
| COM-013/025 | registry parts | see suite | IPC parts P10 |
| SEC-T11 runtime seal / no self-update | `test_runtime_seal`, `test_seal_wiring`, `test_runtime_immutable` | PASS | same-identity seal rewrite BLOCKED (ADR-007 B) |
| SEC-T16 export | `test_evidence_export` (allowlist, secret/canary/path/e-mail scan, integrity, CLI path rules) | PASS | |
| SEC-T19 | registry parts | see suite | |
| D17 / SEC-T06 | runtime-seal package checks | PASS (partial) | lock hash-pinning, SBOM, licenses NOT_RUN until G12 |
| Schema v16→v17 migration | `test_journal_chain.test_migration_from_v16_chains_existing_rows` | PASS | |
| Fable review: no open MAJOR | `docs/evidence/P07/G07_REVIEW_FABLE52.md` | PASS after pass 2 | carried minors listed below |

## Found and fixed during P07 (not hidden)
1. **Audit rows lost (found by the COM-012 test):** a denied publish outside a caller transaction flushed the audit inside the open transaction, and the row was lost. Fixed: denials are queued and flushed after commit.
2. **Fable MAJOR-A:** the gate accepted evidence rows from before `run.started` (outside the verified chain range). Fixed in `c56eefd`.
3. **Fable MAJOR-B:** the export did not verify what it exported (TD-016 item 2). Fixed in `c56eefd`; pass-2 gap (export range) fixed in `8b1c858`.
4. **FULL on `8b1c858` failed one product test:** the wrapper template pinned `run-cli.bat`'s old launch line after `-B` was added. Fixed in `0c9bae5`. That run is kept as `FULL_8b1c858.md`.
5. **`run_suite.py` always exited 0;** the verdict was only in its per-step codes. It now exits 1 on any failed step (other than the known-gap step, which must still fail). Earlier packets quoted the per-step codes.
6. **Mutation check on `8b1c858`:** one survivor (export range): the test was vacuous because the rig had no earlier row carrying this run's id. Replaced by a direct test that plants one.
7. **`test_paths.test_roots_on_two_drives`** failed in development runs only because the session TEMP was on F:, the same drive as the test's alternate root. Environmental; the evidence runs use a TEMP on C: and it passes.

## Deviations and limitations the owner must know
1. **C-3 open (no OS isolation).** A candidate running as the same Windows account could, in principle, read the run nonce, rewrite chain/seal/approval rows consistently, edit runtime rows outside gate replay, or race staging. These are BLOCKED parts, not passes. MTAC detects what it can observe; it does not prevent same-identity tampering. Unblocking needs the owner's ADR-007 option B (a separate Windows account).
2. **R5 deviation:** owner-text command topics are scanned with the TOKEN patterns over the whole payload; R5 says ALL patterns for their non-text fields.
3. **Secret refusal in the scheduler** returns `stopping` (R6 says `stopped`) and its failure write is not fenced. Single worker today; added to the P10 worker conditions.
4. **Binding** compares the `candidate.created` trees with each other, not with the candidate store (TD-016 item 3). The verifier checks the candidate against the Git store at verification time.
5. **Sealing** writes no journal record; the manifest carries the seal hash, and a re-seal is recorded by the owner externally.
6. **Interpreter caches:** `run-cli.bat` runs `-I -B`; any other use of the same interpreter can write cache files under the sealed roots, after which every run refuses until re-sealed (fails closed).
7. **Audit:** suppressed-count rows carry no project; a failed write keeps up to 1024 rows, and an entry that can never be written blocks later flushes until that cap.
8. **Export path check** refuses UNC and device paths, but not a mapped network drive letter.
9. **Registry mapping** was drafted by a sub-agent and spot-checked by the reviewer and the implementing agent; not every one of the 134 parts was reviewed by a second reader.
10. **No independent review, no live provider, no real data, no unattended run.**

## Recommendation
Recommend **G07 = PASS, offline and synthetic, for the runnable parts**, with U = 0 of N = 49, and these carried constraints:
- **C-3 stays open.** The 25 BLOCKED parts are not covered; they are re-run when ADR-007 option B exists (owner action).
- **Q-1** The L parts are run at their gates (G08, G09, G11, G12) or in an owner-approved live batch; none is counted as passed now.
- **Q-2** Before any multi-worker composition (P10): the secret-refusal stop is fenced and ends `stopped` (with P-2).
- **Q-3** R5 deviation (item 2) is corrected or accepted by the owner before real owner text is processed.
- **Q-4** PATH-04 symlink escape gets a passing run on a host with the symlink privilege before G12.
The owner may decide otherwise. TD-012..TD-018 and R1–R11 are AI-team decisions under MAC-APP-034; the owner may review them as part of this decision.

## If G07 passes: what may follow
- P08 may start on a new phase branch only on the owner's word; nothing here starts it.
- Carried forward: C-3, Q-1..Q-4, W-1, W-3, P-1..P-3, and every earlier carried constraint.
- Still not authorized by G07 itself: live Codex or Claude runs, real data, unattended runs, merge to main, release, deploy.
