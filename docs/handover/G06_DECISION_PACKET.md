# G06 decision packet — P06 autonomous core (Windows target host, offline)

**Prepared:** 2026-12-28 by Claude Code (Opus 5.5) under the owner's overnight mandate MAC-APP-030. **Revision 2** after the owner's MAC-APP-031 ("ทำ W-2/W-4 ก่อน"): W-2 and W-4 are done; new candidate `a18b807`.
**Review status:** AI work reviewed by a Fable 5.2 sub-agent in six read-only passes (`docs/evidence/P06/G06_REVIEW_FABLE52.md`). This is AI review, not an independent human review.
**Decision owner:** the Product Owner. This packet recommends; it does not decide.
**Decision (2026-12-28):** the owner answered "Pass G06 as recommended". Recorded as **MAC-APP-032: G06 = PASS** offline/synthetic on candidate `a18b807`, with W-1, W-3 and P-1..P-3 carried forward. The text below is the packet as decided; it is not changed.

## สรุปสำหรับเจ้าของ (ภาษาไทย)
- **G06 ต้องพิสูจน์อะไร:** แกนอัตโนมัติ (DAG, สถานะงาน, ลองซ้ำแบบมีขอบเขต, journal/replay, event stream) ผ่าน "multi-task proof + COM replay tests" ตาม blueprint §10
- **สร้างอะไรแล้ว (WP-P06-01..10):**
  - ตัวจัดตารางงาน (scheduler): สร้างงานจากแผนที่อนุมัติแล้ว, ทำทีละขั้น, ทุกการเปลี่ยนสถานะบันทึกพร้อม event และ checkpoint ใน transaction เดียว, lease/fence, ตารางความล้มเหลว, ลองซ้ำ ≤3 ครั้ง, หยุดเมื่อพลาดซ้ำแบบเดิม, รออนุมัติ, gate ต่องาน, หยุด/พัก/ทำต่อ, ตรวจชุดทดสอบเต็มก่อนจบ run
  - ผู้ติดตาม stream (subscription) และ relay แบบมีขอบเขต: snapshot, replay, ตัดซ้ำ, ซ่อมช่องว่าง, ACK แยกต่อผู้รับ, resync เมื่อไม่รู้จักเวอร์ชัน
  - ต่อเข้ากับของจริง: engine ผ่าน EngineHost, gateway ที่ core ผูกไว้, Git candidate, ตัวตรวจที่ได้รับความไว้วางใจ (ตรวจรายงาน)
- **W-2 และ W-4 ที่คุณสั่งให้ทำก่อน (MAC-APP-031): ทำเสร็จแล้ว**
  - **W-2 (fence ระหว่าง scheduler หลายตัว, TD-010):** แต่ละ worker มีชื่อของตัวเอง; ถ้าอีกตัวถือ lease อยู่ จะรอ (`busy`) ไม่รันซ้ำ; ถ้า lease หมดอายุ อีกตัวรับงานต่อได้ และผลที่มาช้าของตัวเดิมถูกปฏิเสธด้วย `stale_fence` โดยไม่เขียนอะไรเลย; ถ้า run ถูกหยุดระหว่างทำงาน ผลที่มาช้าก็ถูกทิ้ง
  - **W-4 (TD-011):** มี test การยกเลิกระหว่าง provider กำลังรัน (token ถูกตั้งโดยตัวเฝ้าของ core → งานเป็น CANCELLED → run หยุด); REC-01 replay เพิ่ม hold และ chain head; เพิ่มโมเดลตรวจกฎแบบอิสระที่อ่านเส้นทางสถานะจาก spec (ห้ามข้ามขั้น, dependency ก่อน, retry เฉพาะเมื่อควร, ≤3 ครั้ง, อนุมัติ+gate ก่อน ACCEPTED, ไม่มี event งานหลัง run จบ) และพิสูจน์ว่าทุกกฎจับผิดได้จริง
- **หลักฐานบน candidate `a18b807`:**
  - ชุดทดสอบเต็ม (FULL): exit 0 — lab 102 ผ่าน (ข้าม 18), product 1169 ผ่าน (ข้าม 1), spec validators ผ่านทั้งหมด; canary ~/.codex ล้มตามที่คาด (known gap เดิม)
  - mutation P06: ฆ่าได้ 23/23 mutation, baseline ผ่าน, control รอด (ถูกต้อง)
  - multi-task proof (ทดลองแบบออฟไลน์ ไม่ใช่ live): ผ่าน 12/12, exit 0
    - run หลัก: 3 งานต่อกัน, t-store ครั้งแรกเขียนผิดโดยตั้งใจ ถูกตรวจจับ (FAILED จริง) แล้วลองใหม่จากฐานเดิม ผ่าน, ชุดทดสอบเต็มผ่านบนหัว chain, run จบ COMPLETED
    - run กักกัน: harness แก้ไฟล์ oracle ที่ป้องกันไว้ → ตรวจพบ `suite.tampered` → งานถูก QUARANTINED, run หยุด
    - การอนุมัติใน proof เป็นของ harness **ไม่ใช่การอนุมัติของคุณ** และติดป้ายไว้ในหลักฐาน
- **รีวิว Fable 5.2:** 6 รอบ (อ่านอย่างเดียว) — MAJOR ข้อสุดท้าย (security event) ปิดด้วย TD-009 ในรอบ 4; รอบ 5 ยืนยัน W-2 และ W-4 ปิดแล้ว ไม่มี blocker/major มีข้อย่อย 9 ข้อ (แก้แล้ว 2 ข้อ m1, m7 และยืนยันในรอบ 6); **ไม่มี MAJOR ค้าง**
- **สิ่งที่ต้องรู้ก่อนตัดสิน (ไม่ซ่อน):**
  - โมเดลของ REC-01 ตรวจ "กฎ" ได้ แต่ไม่ได้ทำนายผลลัพธ์ที่ควรเกิด (เช่น scheduler ที่หยุดงานเร็วเกินไปก็ยังผ่านกฎ)
  - relay ยังไม่ได้ต่อเข้ากับ UI/IPC (ต้องรอ P10) และ transient ใน COM-009 เป็นข้อมูลสังเคราะห์
  - หลาย worker: ยังเหลือเงื่อนไขย่อยก่อน P10 (การตรวจชุดทดสอบเต็มตอนจบไม่มี lease จึงอาจรันซ้ำ 2 ครั้ง แต่ไม่ commit ซ้ำ; `_promote` ไม่ดู action ล่าสุด) และการยกเลิกผ่าน process จริงของ provider ยังไม่ได้ทดสอบ (P08)
  - ไม่มีรีวิวอิสระ มีแค่การอนุมัติของ harness ใน proof
  - ไม่มีอะไรรันกับ Codex/Claude จริง ไม่มีข้อมูลจริง ไม่มีการ merge/deploy
- **สิ่งที่คุณต้องตัดสิน:** G06
- **ข้อเสนอของ AI:** แนะนำให้ **G06 = PASS แบบออฟไลน์/สังเคราะห์** พร้อมเงื่อนไขติดตัว W-1 และ W-3 และเงื่อนไขย่อยก่อน P10/P08 (P-1..P-3 ในหัวข้อ Recommendation) — W-2 และ W-4 ทำเสร็จแล้ว — ไม่ได้อนุมัติการรันจริง ข้อมูลจริง หรือการ merge
- **การตัดสินใจเป็นของคุณ** เอกสารนี้ไม่ได้ทำให้ gate ผ่าน

## Gate definition (sources)
- MASTER_BLUEPRINT §10, P06: "DAG, state, bounded retry, transactional journal/replay, event stream/resource management"; gate **"G06 multi-task proof + COM replay tests"**.
- `docs/roadmap/P06_PLAN.md`: G06 test IDs DAG-01 (MAC-006), REC-01 (MAC-009), ROLE-01 (INT-09), COM-004/005/006/009/026/027/028 (AES-016/018), the multi-task proof; and the definition of done.
- Team decisions TD-001..TD-011 (`docs/governance/TEAM_DECISIONS.md`), each ACCEPTED by the AI team under MAC-APP-030 (TD-010/011 also under MAC-APP-031) before the code it governs. TD-003 O3 is closed by TD-010; O2 stays open for the owner.
- Owner decisions: MAC-APP-030 (mandate), MAC-APP-031 (G06 held open, W-2/W-4 first).

## Candidate and environment
- **Candidate:** `a18b807ec7f28a01b5711da910be4486fd46bc4b` on `phase/P06-workflow` (pushed; not merged). Earlier candidates and their FULL runs: `af5d160` and `c15b301` (packet revision 1), both EXIT 0.
- **Evidence commit:** the commit that adds this packet (evidence files are generated from the candidate, then committed on top of it).
- **Host:** Windows 11 (10.0.26300), Python 3.13.5 (venv), SQLite WAL. Offline. Recorded-stream Codex double for the proof; no live provider.
- **FULL:** `docs/evidence/P06/FULL_a18b807.md` — run_suite EXIT=0: lab/p01 102 tests OK (skipped 18); product 1169 tests OK (skipped 1); specs/v060 validate + 3 spec test files OK; known-gap sandbox canary FAIL as expected.
- **Mutation (P06 guards):** `docs/evidence/P06/MUTATION_P06.txt` — exit 0; unmutated baseline passes; 23/23 guard mutants killed (incl. lease holder not checked, superseded outcome committed, fenced commit after the run ended, stop intent never cancels the effect); the comment-only control survives.
- **Multi-task proof:** `docs/evidence/P06/multi_task_proof.json` (+ `.stdout.txt`), command `.venv\Scripts\python.exe lab\p06\multi_task_proof.py --root <scratch> --out docs\evidence\P06\multi_task_proof.json`, exit 0, 12/12 checks, 18.5 s, `mtac_commit` = candidate, `code_tree_clean: true`.

## Row by row
| G06 item | Evidence | Result on `a18b807` | Notes |
|---|---|---|---|
| DAG-01 (MAC-006) dependency/cycle | `tests/unit/test_task_runtime.py` (+ plan DAG checks in `test_plan.py`); scheduler promotes only when every dependency is ACCEPTED | PASS in FULL | |
| REC-01 (MAC-009) durable checkpoint; "replay equals oracle under randomized interleavings" | `tests/unit/test_scheduler.py` Rec01: 12 seeds of outcomes, intents, approvals, clock advances, crashes inside commits, real DB reopen; replay of run state and per-task state, revision, attempts, candidate, hold and chain head equals the stored state after every step; an independent invariant model of the journal (spec task edges, dependencies, retry rule, ≤3 attempts, approval+gate before ACCEPTED, pipeline ≤1, completion, nothing after the run ended), each rule shown to fire; intents survive restarts; one checkpoint per transition; crash in a commit leaves nothing | PASS in FULL | invariant model, not an expected-outcome model; run revision and intents have no events (TD-003 item 3) |
| W-2 fencing between workers (TD-010) | `test_scheduler.Workers`: busy on a live foreign lease (no effect, nothing written); takeover after expiry and the late commit refused by `stale_fence`; operator stop during implement or verification discards the outcome; same worker resumes after restart | PASS in FULL | P10 conditions P-2 below |
| W-4 cancel during the effect (R3, TD-011) | `Lifecycle.test_cancel_during_the_effect_cancels_the_task` (the core's watcher sets the token) | PASS in FULL | effects seam only; real provider tree at P08 |
| ROLE-01 (INT-09) scoped capabilities | `tests/unit/test_engine_roles.py`; `tests/architecture/test_imports.py` (engines import only ports/domain) | PASS in FULL | review step = harness approvals only (TD-007) |
| COM-004 duplicate event and ACK | `test_subscription.Subscriptions.test_com004_and_com006_duplicates_and_reordering` | PASS | |
| COM-005 disconnect, replay missed range, matching snapshot | `test_com005_reconnect_replays_the_missed_range` | PASS | |
| COM-006 deliver 12 before 11 | same test as COM-004 (buffer, gap repair by journal replay) | PASS | |
| COM-009 stall subscriber, exceed bounds | `RelayBackpressure` (laggard disconnected, writer completes, replay from journal; byte bound; transient coalesce/drop) | PASS | transient input synthetic; relay not wired into a composition before P10 |
| COM-026 independent offsets | `test_com026_independent_offsets` (server-stored offsets per principal+client; resume from stored ACK) | PASS | no client-facing read of the stored offset yet |
| COM-027 snapshot + concurrent commits, randomized | `Com027.test_randomized` (10 seeds; duplicates, reordering, reconnects; no missing seq; projection equals a fresh snapshot) | PASS | G08 part (crash/IPC) not in scope |
| COM-028 unknown event version | `test_com028_unknown_schema_version_forces_resync` | PASS | |
| Multi-task proof | `docs/evidence/P06/multi_task_proof.json` | PASS 12/12 | OFFLINE DRY RUN; harness approvals labelled "NOT an owner approval" |
| Schema migration (AES-006 P06 part) | `test_runtime_store` v15→v16 migration | PASS | |
| State enums equal `specs/v060/state-machines.json` / `persistence.sql` | `test_task_runtime`, specs validators in FULL | PASS | schema deviations as listed in TD-003 |
| Fable review: no open MAJOR | `docs/evidence/P06/G06_REVIEW_FABLE52.md` | PASS after pass 6: no open MAJOR; minors listed below | |

## Deviations and limitations the owner must know
1. **Security before VERIFYING** ends BLOCKED (SECURITY) + run stop, not QUARANTINED (no such edge in the spec; TD-003). The finding is now also published as `security.policy_violation` v2 (TD-009).
2. **REC-01 oracles** are the durable store read back and an independent invariant model; neither predicts the expected outcome of injected failures (TD-011 "does not cover").
3. **Relay** is not wired into any composition (no UI/IPC before P10); a client cannot yet read its stored offset through the port; the transient half of COM-009 uses synthetic input.
4. **Fencing between scheduler workers** is demonstrated (TD-010, closes O3). Remaining for P10: the final FULL check holds no lease (two workers may both run it; the second commit fails closed); `_promote` retries any BLOCKED task without hold regardless of the last action (unreachable today); two instances with the same worker id rely on the store owner lock; a restart after the effect began stops the run UNCLASSIFIED (fails closed; recovery P08).
5. **Implement-failure digest** is the reason alone: two FAILED provider runs in a row hold the task after 2 of 3 attempts (TD-003 O2). Fails safe.
6. **Taxonomy coverage of real effects:** a provider FAILED run is BUILD_FAILURE by status (no error-class mapping); nothing in `src/` produces NETWORK_TRANSIENT, SCHEMA_INVALID, DB_LOCK or DISK_FULL yet, so those paths are tested with fakes only.
7. **Cancel during an effect** (R3) is tested at the effects seam (TD-011); cancel through the real engine → gateway → provider process tree, and cancel during verification, are not tested (P08). An engine's own cancel claim without the core's token is refused (fails closed).
8. **Final full-suite check** reports `final_suite_failed` for any non-PASS, including a cancel or tamper during that check.
9. **Run intents** (`run.pause/resume/cancel`) bump the run revision with no durable event until the scheduler acts on them (TD-003 item 3 allows intent-only).
10. **INITIALIZING→STOPPED** is also taken on a stop intent or a passed deadline (the spec guard names only a failed preflight).
11. **A discarded outcome** (lease lost during the effect) still leaves `candidate.created` and the Git ref; the task does not use them.
12. **`gateway.run` port** is not single-use within an attempt (one attempt may call the provider more than once; the core trusts its own last record).
13. **No independent review**: the proof's approvals are harness approvals (TD-007); no live provider, no real data.
14. **Review-pass-4 minors (TD-009):** security identity checked at the first SECURITY outcome, not at construction; kind-to-field rule not enforced by the schema; `run_id` on CAPTURE/LAUNCH envelopes only; v1 journal events kept as written.
15. **Mutation harness history:** the first P06 mutation run (on `af5d160`) was invalid (scratch copy lacked `specs/`; every mutant and the control failed with the same errors). Fixed with a mandatory unmutated baseline; the valid run then found one survivor ("task oracle not cumulative"), killed by a new test in `c15b301`.
16. **Existing mutation harnesses** (`mutation_check_domain.py`, `mutation_check_claude_adapter.py`) were not re-run on this candidate (each runs the full product suite per mutant); P06 did not change the code they mutate except through shared imports. 

## Recommendation
**W-2 and W-4 are done** (MAC-APP-031; TD-010, TD-011, TD-010 A1; Fable passes 5–6; evidence above). Recommend **G06 = PASS, offline and synthetic**, with these carried constraints:
- **W-1** No live provider, real data or unattended run is covered; P06 evidence is fakes and a recorded-stream Codex double only.
- **W-3** The relay must be wired, and a client must be able to read its stored offset, before the UI depends on it (P10); COM-009 transient input to be re-run with a real producer then.
- **P-1** Before P08 closes: cancel through the real provider process tree and cancel during verification are tested; restart after an effect began is recovered, not just stopped.
- **P-2** Before any multi-worker composition (P10): a lease (or single-runner rule) for the final FULL check, and `_promote` aligned with TD-003 item 5 (retry only after a RETRY outcome).
- **P-3** TD-003 O2 (implement-failure digest is the reason alone) is reviewed when real provider error classes are mapped.
The owner may instead decide otherwise. TD-009 (topic schema) and TD-010/TD-011 are AI-team decisions under MAC-APP-030/031; the owner may review them as part of this decision.

## If G06 passes: what may follow
- P07 (security and QA) may start on a new phase branch; nothing in P06 starts it.
- Carried forward: W-1, W-3, P-1..P-3, and every earlier carried constraint (C-1..C-7, R-1..R-6, S-1..S-5, A-1..A-8).
- Still not authorized by G06 itself: live Codex or Claude runs, real data, unattended runs, merge to main, release, deploy.
