# G06 decision packet — P06 autonomous core (Windows target host, offline)

**Prepared:** 2026-12-28 by Claude Code (Opus 5.5) under the owner's overnight mandate MAC-APP-030.
**Review status:** AI work reviewed by a Fable 5.2 sub-agent in four read-only passes (`docs/evidence/P06/G06_REVIEW_FABLE52.md`). This is AI review, not an independent human review.
**Decision owner:** the Product Owner. This packet recommends; it does not decide. Nothing here marks the gate passed, and no RTM row changes status until the owner decides.

## สรุปสำหรับเจ้าของ (ภาษาไทย)
- **G06 ต้องพิสูจน์อะไร:** แกนอัตโนมัติ (DAG, สถานะงาน, ลองซ้ำแบบมีขอบเขต, journal/replay, event stream) ผ่าน "multi-task proof + COM replay tests" ตาม blueprint §10
- **สร้างอะไรแล้ว (WP-P06-01..10):**
  - ตัวจัดตารางงาน (scheduler): สร้างงานจากแผนที่อนุมัติแล้ว, ทำทีละขั้น, ทุกการเปลี่ยนสถานะบันทึกพร้อม event และ checkpoint ใน transaction เดียว, lease/fence, ตารางความล้มเหลว, ลองซ้ำ ≤3 ครั้ง, หยุดเมื่อพลาดซ้ำแบบเดิม, รออนุมัติ, gate ต่องาน, หยุด/พัก/ทำต่อ, ตรวจชุดทดสอบเต็มก่อนจบ run
  - ผู้ติดตาม stream (subscription) และ relay แบบมีขอบเขต: snapshot, replay, ตัดซ้ำ, ซ่อมช่องว่าง, ACK แยกต่อผู้รับ, resync เมื่อไม่รู้จักเวอร์ชัน
  - ต่อเข้ากับของจริง: engine ผ่าน EngineHost, gateway ที่ core ผูกไว้, Git candidate, ตัวตรวจที่ได้รับความไว้วางใจ (ตรวจรายงาน)
- **หลักฐานบน candidate `c15b301`:**
  - ชุดทดสอบเต็ม (FULL): exit 0 — lab 102 ผ่าน (ข้าม 18), product 1161 ผ่าน (ข้าม 1), spec validators ผ่านทั้งหมด; canary ~/.codex ล้มตามที่คาด (known gap เดิม)
  - mutation P06: ฆ่าได้ 19/19 mutation, baseline ผ่าน, control รอด (ถูกต้อง)
  - multi-task proof (ทดลองแบบออฟไลน์ ไม่ใช่ live): ผ่าน 12/12, exit 0
    - run หลัก: 3 งานต่อกัน, t-store ครั้งแรกเขียนผิดโดยตั้งใจ ถูกตรวจจับ (FAILED จริง) แล้วลองใหม่จากฐานเดิม ผ่าน, ชุดทดสอบเต็มผ่านบนหัว chain, run จบ COMPLETED
    - run กักกัน: harness แก้ไฟล์ oracle ที่ป้องกันไว้ → ตรวจพบ `suite.tampered` → งานถูก QUARANTINED, run หยุด
    - การอนุมัติใน proof เป็นของ harness **ไม่ใช่การอนุมัติของคุณ** และติดป้ายไว้ในหลักฐาน
- **รีวิว Fable 5.2:** รีวิว 4 รอบ (อ่านอย่างเดียว) — รอบ 3 ยังมี MAJOR ค้าง 1 ข้อ (เหตุการณ์ `security.policy_violation` ไม่ถูกส่งเมื่อพบปัญหาความปลอดภัยตอน capture/launch) ทีม AI จึงออกมติ TD-009 ก่อนเขียนโค้ด แล้วแก้; รอบ 4 ยืนยันว่าปิดแล้ว **ไม่มี MAJOR ค้าง** เหลือข้อย่อย (minor) ที่ระบุไว้ในหัวข้อข้อจำกัด
- **สิ่งที่ต้องรู้ก่อนตัดสิน (ไม่ซ่อน):**
  - REC-01 ใช้ "สถานะในฐานข้อมูลที่อ่านกลับมา" เป็น oracle ไม่ใช่โมเดลอิสระ
  - relay ยังไม่ได้ต่อเข้ากับ UI/IPC (ต้องรอ P10) และ transient ใน COM-009 เป็นข้อมูลสังเคราะห์
  - fence ระหว่าง scheduler หลายตัวยังพิสูจน์ไม่ได้ (มีตัวเดียวใน P06) — เป็นเงื่อนไขก่อน P10
  - ไม่มีรีวิวอิสระ มีแค่การอนุมัติของ harness ใน proof
  - ไม่มีอะไรรันกับ Codex/Claude จริง ไม่มีข้อมูลจริง ไม่มีการ merge/deploy
- **สิ่งที่คุณต้องตัดสิน:** G06
- **ข้อเสนอของ AI:** แนะนำให้ **G06 = PASS แบบออฟไลน์/สังเคราะห์** พร้อมเงื่อนไขติดตัว W-1..W-4 (ดูหัวข้อ Recommendation) — ไม่ได้อนุมัติการรันจริง ข้อมูลจริง หรือการ merge
- **การตัดสินใจเป็นของคุณ** เอกสารนี้ไม่ได้ทำให้ gate ผ่าน

## Gate definition (sources)
- MASTER_BLUEPRINT §10, P06: "DAG, state, bounded retry, transactional journal/replay, event stream/resource management"; gate **"G06 multi-task proof + COM replay tests"**.
- `docs/roadmap/P06_PLAN.md`: G06 test IDs DAG-01 (MAC-006), REC-01 (MAC-009), ROLE-01 (INT-09), COM-004/005/006/009/026/027/028 (AES-016/018), the multi-task proof; and the definition of done.
- Team decisions TD-001..TD-009 (`docs/governance/TEAM_DECISIONS.md`), each ACCEPTED by the AI team under MAC-APP-030 before the code it governs. TD-003 notes O2 and O3 are open for the owner.

## Candidate and environment
- **Candidate:** `c15b30145cf3b8d29c7c8fe610b098908d2145cd` on `phase/P06-workflow` (pushed; not merged). `src/` is identical to `af5d160`, where FULL also exited 0 (`docs/evidence/P06/FULL_af5d160.md`); `c15b301` adds one test and fixes the mutation harness.
- **Evidence commit:** the commit that adds this packet (evidence files are generated from the candidate, then committed on top of it).
- **Host:** Windows 11 (10.0.26300), Python 3.13.5 (venv), SQLite WAL. Offline. Recorded-stream Codex double for the proof; no live provider.
- **FULL:** `docs/evidence/P06/FULL_c15b301.md` — run_suite EXIT=0: lab/p01 102 tests OK (skipped 18); product 1161 tests OK (skipped 1); specs/v060 validate + 3 spec test files OK; known-gap sandbox canary FAIL as expected.
- **Mutation (P06 guards):** `docs/evidence/P06/MUTATION_P06.txt` — exit 0; unmutated baseline passes; 19/19 guard mutants killed; the comment-only control survives.
- **Multi-task proof:** `docs/evidence/P06/multi_task_proof.json` (+ `.stdout.txt`), command `.venv\Scripts\python.exe lab\p06\multi_task_proof.py --root <scratch> --out docs\evidence\P06\multi_task_proof.json`, exit 0, 12/12 checks, 14.9 s, `mtac_commit` = candidate, `code_tree_clean: true`.

## Row by row
| G06 item | Evidence | Result on `c15b301` | Notes |
|---|---|---|---|
| DAG-01 (MAC-006) dependency/cycle | `tests/unit/test_task_runtime.py` (+ plan DAG checks in `test_plan.py`); scheduler promotes only when every dependency is ACCEPTED | PASS in FULL | |
| REC-01 (MAC-009) durable checkpoint; "replay equals oracle under randomized interleavings" | `tests/unit/test_scheduler.py` Rec01: 12 seeds of outcomes, intents, approvals, clock advances, crashes inside commits, real DB reopen; replay of run state and per-task state, revision, attempts, candidate equals the stored state after every step; one checkpoint per transition; crash in a commit leaves nothing (task move, gate, security finding) | PASS in FULL | Oracle = the durable store read back, not an independent model; hold, chain head, run revision and intents not replayed |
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
| Fable review: no open MAJOR | `docs/evidence/P06/G06_REVIEW_FABLE52.md` | PASS after pass 4: finding 2 closed by TD-009; no open MAJOR; minors listed below | |

## Deviations and limitations the owner must know
1. **Security before VERIFYING** ends BLOCKED (SECURITY) + run stop, not QUARANTINED (no such edge in the spec; TD-003). The finding is now also published as `security.policy_violation` v2 (TD-009).
2. **REC-01 oracle** is the durable store read back independently of the scheduler, not a separate model of expected outcomes.
3. **Relay** is not wired into any composition (no UI/IPC before P10); a client cannot yet read its stored offset through the port; the transient half of COM-009 uses synthetic input.
4. **Fencing between scheduler instances** is not demonstrated (TD-003 O3): one scheduler, `stale_fence` unreachable; exclusion rests on the task-revision check and the store owner lock. Entry condition for P10.
5. **Implement-failure digest** is the reason alone: two FAILED provider runs in a row hold the task after 2 of 3 attempts (TD-003 O2). Fails safe.
6. **Taxonomy coverage of real effects:** a provider FAILED run is BUILD_FAILURE by status (no error-class mapping); nothing in `src/` produces NETWORK_TRANSIENT, SCHEMA_INVALID, DB_LOCK or DISK_FULL yet, so those paths are tested with fakes only.
7. **Cancel during an effect** (R3: token cancelled while the provider runs → CANCELLED) has no test; an engine's own cancel claim without the core's token is refused (fails closed).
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
Recommend **G06 = PASS, offline and synthetic**, with these carried constraints:
- **W-1** No live provider, real data or unattended run is covered; P06 evidence is fakes and a recorded-stream Codex double only.
- **W-2** Fencing between scheduler instances (TD-003 O3) must be demonstrated before any multi-worker composition (P10 entry).
- **W-3** The relay must be wired, and a client must be able to read its stored offset, before the UI depends on it (P10); COM-009 transient input to be re-run with a real producer then.
- **W-4** The legitimate cancel-during-effect path (R3) gets a test before P08 (recovery) closes, and REC-01 gains an independent model or replays hold, chain head and intents at G08.
The owner may instead: require W-2/W-4 now (G06 stays open), or decide otherwise. TD-009 changed a topic schema by AI-team decision under MAC-APP-030; the owner may review it as part of this decision.

## If G06 passes: what may follow
- P07 (security and QA) may start on a new phase branch; nothing in P06 starts it.
- Carried forward: items 3, 4 and 7 above as P07/P10 entry work, and every earlier carried constraint (C-1..C-7, R-1..R-6, S-1..S-5, A-1..A-8).
- Still not authorized by G06 itself: live Codex or Claude runs, real data, unattended runs, merge to main, release, deploy.
