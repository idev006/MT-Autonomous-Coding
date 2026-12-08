# G05 decision packet — P05 Product and architecture (Windows target host)

> **Decided 2026-12-08: G05 = PASS (synthetic) with S-1..S-5** by the owner (MAC-APP-024) on candidate `3d3a08e`; the design is accepted (MAC-APP-023). See `docs/handover/G05_RECEIPT.md`.

**Prepared:** 2026-12-08 by Claude Code. This is AI self-review and AI review, not an independent human review.
**Decision owner:** the Product Owner. Every mandatory G05 check must pass on its own; there is no averaging. This packet recommends; it does not decide.

## สรุปสำหรับเจ้าของ (ภาษาไทย)
- **สิ่งที่ G05 ต้องพิสูจน์:** จากความต้องการที่อนุมัติแล้ว MTAC สร้าง BRD, PRD, ADR, design, plan และ acceptance design ที่ trace ได้ครบทั้งสองทาง ไม่มีชิ้นกำพร้า ไม่เกินขอบเขตที่อนุมัติ และมีแบบหนึ่งชุดที่เจ้าของยอมรับ ("G05 design accepted")
- **ผลที่ได้ (ข้อมูลสังเคราะห์ ไม่มีการเรียก AI ใด ๆ):**
  - ชุดทดสอบ G05 ผ่าน **67/67** (BA-01 16, PLAN-01 23, TRACE-01 28) ข้อบกพร่องที่ฝังถูกหยุดก่อนอนุมัติ 62/62 เคสผ่านไปถึง APPROVED 5/5 และ trace ครบ 8/8 ไม่มี invariant ใดถูกละเมิด
  - FULL บน candidate `3d3a08e` exit 0 (product 943 tests ผ่าน 942 ข้าม 1, lab 102, specs 24/24)
- **แบบที่เสนอให้คุณยอมรับ (decision 3):** ระบบจองห้องประชุมสังเคราะห์ (`docs/evidence/P05/G05_DESIGN.md`)
  - ไล่จาก brief → requirement → BRD → PRD → ADR (ช่วงเวลาแบบ half-open) → design 2 ชิ้น → งาน 2 งาน → เกณฑ์รับงาน 6 ข้อ
  - เกณฑ์ทั้ง 6 ข้ออ้างการทดสอบครบทั้ง 9 ข้อของ oracle P03 (`test_no_double_booking.py`) ซึ่งคุณรีวิวเองแล้ว (MAC-APP-013 ก)
  - สร้างผ่านโค้ดจริง ไปถึง APPROVED โดย trace สะอาด
- **สิ่งที่ยังไม่ได้พิสูจน์:**
  - **ไม่มีคนตรวจ label ของชุดทดสอบ** คุณยอมรับรีวิวของ AI เป็นข้อยกเว้น (MAC-APP-022) ข้อกังวล 6 ข้อจากรีวิวครั้งที่ 4 ยังไม่ได้แก้
  - **ไม่มีการร่างด้วย AI จริง** ทุก record เขียนโดย AI ในเซสชันเป็นข้อมูลสังเคราะห์ (decision 2 ไม่ได้ใช้)
  - **trace พิสูจน์ว่าลิงก์ครบ ไม่ได้พิสูจน์ว่าแบบดี** ความดีของแบบตรวจได้จากการที่คุณยอมรับแบบชุดเดียว
- **ข้อเสนอของ AI:** ถ้าคุณยอมรับแบบตาม decision 3 แล้ว ให้ **G05 = PASS (synthetic) พร้อมข้อจำกัด S-1..S-5** (ดู "Recommendation")
- **การตัดสินใจเป็นของคุณ** เอกสารนี้ไม่ได้ทำให้ gate ผ่าน

## Gate definition (sources)
- **ACCEPTANCE_CRITERIA:** "G05 approved design/backlog".
- **MASTER_BLUEPRINT §10 (phase table):** "P05 Product/architecture | PRD/ADR/design/plan/acceptance trace | G05 design accepted".
- **TEST_PLAN_ALL_DIMENSIONS, G05 row:** suite D15; BA-01, PLAN-01, TRACE-01; threshold **bidirectional trace, no orphans**. D15 is marked "QUICK + human rubric"; the human part is the label review (exception MAC-APP-022) and the owner's acceptance of one design (decision 3).
- **Blueprint §9:** fixed denominators before the run; "mandatory requirement traceability 100 %"; "unapproved business assumptions 0".
- **RTM rows (P05/G05):** INT-06 (BA-01), INT-07 (PLAN-01), INT-08 (TRACE-01; also P07/G07), MAC-005 (PLAN-01 approved scope). Carried in: MAC-002 TRACE-01 frozen baseline (G03 C-4).
- **Binding constraints:**
  - G01 (MAC-APP-008), G02 (MAC-APP-012), G03 (MAC-APP-017: C-2..C-7; C-1 met, MAC-APP-018), G04 (MAC-APP-020: R-1..R-6);
  - human-reviewed acceptance tests (MAC-APP-006 D), with the recorded exception MAC-APP-022 for the G05 corpus;
  - each live batch is owner-approved. No live batch was run in P05.

## Candidate and environment
- **Branch:** `phase/P05-design`, from `0557dba` (after the G04 candidate `552e30a`). It is not merged to `main`.
- **Code candidate:** `3d3a08e39e07be1f9d0db0279355198779dbcd67`, tree `462da7231e6db4205239d27d7f0f67c49f5da681`, read back from the remote with `git ls-remote`. The commit that adds this packet changes documentation and evidence only.
- **Target host** (ADR-026): Windows 11 Home Single Language x64 build 26300; CPython 3.13.5 repo `.venv` (ADR-024); SQLite 3.49.1.
- **FULL:** `docs/evidence/P05/G05_FULL_OUTPUT.txt`, on the candidate with a clean working tree. Overall exit 0. SHA-256 `1d7bde4bdb23d0bc75df47d75c53f36af00d4ad97e94f01e3240f6b34093a29e`.

  | Suite | Run | Pass | Skip | Fail |
  |---|---|---|---|---|
  | product (`tests/`) | 943 | 942 | 1 | 0 |
  | lab | 102 | 84 | 18 | 0 |
  | specs | 24 | 24 | 0 | 0 |

  - The product skip is the PATH-04 symlink variant (privilege).
  - The lab skips are Linux-only or need `MTAC_CODEX_HOME`; they are not passes.
  - The default `~/.codex` known gap FAILs as recorded (expected).
- **G05 suite:** `docs/evidence/P05/G05_SUITE_OUTPUT.txt`, `python -m tests.g05.harness` on the candidate, exit 0, SHA-256 `79401581aa95764626a492fe001a1030bd1fb20345f900f934b30b70688948de`. It is byte-identical to the WP-08 run after decision 1 (`WP08_SUITE_OUTPUT.txt`), so the suite is deterministic.
  - **Corpus:** `tests/g05/corpus.json`, `mtac-g05-corpus-1`, 67 cases, SHA-256 `258e10415e357e85f6f6826a079f9be879eb6ab03f3549c7abab6bc9345770be` (as stored in Git, LF). Denominators are fixed in the corpus; the loader refuses a run whose case counts differ.
  - **Label review:** `OWNER_EXCEPTION` (MAC-APP-022). The run report prints it.
- **G05 design:** `docs/evidence/P05/G05_DESIGN.md`, `python -m tests.g05.design_g05` on the candidate. A unit test checks that the committed document equals a fresh build.
- **Mutation checks**, one per work package (scratch copies; outputs in `docs/evidence/P05/*_MUTATION_OUTPUT.txt`). Each survivor of a first pass was a real test gap, which was fixed and re-run, or a mutant that did not apply as written, which was corrected.

  | WP | Result |
  |---|---|
  | WP-00 TRACE-01 carry-in | 19/19 (after 2 real gaps were fixed) |
  | WP-01 BRD | 49/49 |
  | WP-02 PRD and baseline | 81/85, then 7/7 (4 real gaps fixed) |
  | WP-03 ADR and design | 90/92, then 3/3 (2 real gaps fixed) |
  | WP-04 plan | 84/89, then 5/5 |
  | WP-05 acceptance design | 100/103, then 3/3 |
  | WP-06 trace engine | 72/81, then 9/9 |
  | WP-07a workflow and facade | 55/65, then 8/8; follow-up 26/26 |
  | WP-07b intake through the facade | 75/79, then 4/4 |
  | WP-08 G05 corpus and suite | 27/30, 3/3, 16/17 (one mutant pattern wrong), 2/2, 7/7 |
  | WP-09 G05 design | 5/7, 6/7, 7/7 (one mutant was a no-op as written and was rewritten) |

- **Data:** synthetic only: a room-booking project and a small library. No real people, data or systems.
- **Live runs:** none in P05. No provider call, no network request, no ACL change.

## Row by row
The proposed status is the AI's assessment; status words follow EVIDENCE_PROTOCOL.

| Row | Requirement (abridged) | Evidence | Proposed | Open limitations |
|---|---|---|---|---|
| **Threshold: bidirectional trace, no orphans** | every approved requirement traces both ways; no orphan node | G05 suite: **67/67** cases match; **62/62** seeded defects stopped before APPROVED, among them orphan requirement, orphan task, invented feature, task on an exclusion, cycles, stale edges, cross-project edges; **5/5** pass cases APPROVED with a clean trace, **8/8** baselined requirements traced both ways; **0** invariant violations. The orphan rules are observed on every case: each case's trace findings are compared against a clean reference run. The G05 design traces **1/1** with no finding | **PASS (synthetic)** | the trace proves links, not that a design is good (S-5); "trace adds: none" says nothing before the freeze |
| §9: mandatory requirement traceability 100 % | | pass cases 8/8; G05 design 1/1 | **PASS (synthetic)** | |
| §9: unapproved business assumptions 0 | | `ba-unapproved-assumption`, `ba-rejected-assumption`, `ba-hypothesis-unconfirmed` stopped; `pass-booking-decided` (an accepted assumption) passes | **PASS (synthetic)** | |
| BA-01 / INT-06 | objectives and stakeholders | **16/16**: objective without measure, target or stakeholder; unknown stakeholder; wrong dimension; uncovered intent and stakeholder items; unapproved, rejected or unconfirmed assumptions; no objectives | **PASS (synthetic)** | review 4: smaller BA rules are not seeded (S-4) |
| PLAN-01 / INT-07, MAC-005 | design and acceptance mapping; approved scope, no scope expansion | **23/23**: requirement not designed, planned or approved; invented feature; task, ADR or element on an exclusion or outside the baseline; cycles in tasks and WBS; ADR without alternatives; element citing an unaccepted ADR; unknown work package; plan before design approval; PRD without scope or with an excluded item in scope; an agent approving the acceptance design is denied | **PASS (synthetic)** | review 4: three filing concerns; `plan-agent-approves` shows the transport role check, not the domain owner rule (S-3) |
| TRACE-01 / INT-08 | bidirectional and orphan check | **28/28**: stale edges (superseded ADR, revised design or plan, changed manifest or test file, reopened baseline, the MAC-002 change loop), criteria without oracle, test or requirement, unknown references, cross-project requirement, element, test and claim, freeze readiness and intent conflicts, an agent asking to pass HG-03; pass cases for a decision change and for a baseline change | **PASS (synthetic)** | INT-08 is also a G07 row (QA collector); review 4 gaps (S-4) |
| MAC-002 TRACE-01 frozen baseline (G03 C-4 carry-in) | run-start baseline re-check; SSOT manifest bound | WP-00: the core re-checks the requirement baseline at run start (`contract.stale_baseline`) and checks the SSOT manifest (`contract.stale_ssot`); 35 tests. Change control: HG-08 reopen, re-freeze and stale edges in the corpus; immutability without a reopen (`phase_closed`, `baseline_active`), freeze preconditions (`prd_not_approved`, `no_active_baseline`) and forged bodies (`claims_authority`) in the unit tests of WP-02, WP-03, WP-07a and WP-07b | **MET** (the TRACE-01 part of C-4) | those unit-tested rules are not in the labelled corpus (S-4). The other C-4 rows (AI-05, AI-04, BAT-01/02) stay open |
| Owner gates HG-02, HG-03, HG-08 | only the owner freezes, approves and passes the gates, bound to versions and hashes | WP-02, WP-07a, WP-07b; corpus: agent approval and agent gate pass denied | **PASS (in-process)** | the owner rule is enforced by the caller's role at the facade; caller identity over IPC comes with the transport (S-3, R-5) |
| Engines propose only | Architecture and Planning cannot change the baseline or add scope | WP-03 `architecture.propose` admission refuses authority claims, scope outside the baseline and non-design proposals; no engine runs live | **PASS (offline)** | no live drafting (decision 2 not taken; S-2) |
| Human-reviewed acceptance tests (MAC-APP-006 D; D15 "human rubric") | the oracle is reviewed by a person | **G05 corpus labels:** no person reviewed them; four AI reviews (two on Fable 5.2, blind); the owner accepted them as a recorded exception (MAC-APP-022). **G05 design oracle:** the P03 oracle, reviewed by the owner (MAC-APP-013 option ก) | **ACCEPTED BY EXCEPTION** (corpus); **MET** (design oracle) | S-1 |
| **"G05 design accepted"** (blueprint §10) | the owner accepts one design | `docs/evidence/P05/G05_DESIGN.md`: room booking, APPROVED, clean trace, all 9 oracle tests cited | **PENDING owner decision 3** | the build's approvals are the synthetic `TEST-G05`; the owner's acceptance binds the content hashes in the document |

## Findings disclosed during P05 (all recorded in the evidence)
1. **WP-00:** the trusted store held no requirements, and `check_baseline` was called only by tests, so nothing in the core re-checked a baseline. The P03 slice froze a file hash, not an SSOT manifest. Both fixed (C-4 carry-in).
2. **WP-08, two product fixes:** six canonical-form parsers replaced a record's own refusal with `malformed_*`, and a plain refusal named no field, so different faults gave identical replies. Both fixed with tests and mutants.
3. **Label reviews:** review 2 (Opus 5.5, blind) found 12 concerns and 8 gaps; review 3 (Fable 5.2, blind) found 12 concerns and 6 gaps; both were checked in the code and reworked (47 → 61 → 67 cases). Review 4 (Fable 5.2, blind) found no wrong expectation and 6 concerns, which were not acted on (MAC-APP-022).
4. **Review 2 ran on the author's model:** the owner had asked for a different reviewer model, but the subagent ran on Opus 5.5. Reviews 3 and 4 set Fable 5.2 explicitly and reported it.
5. **FULL runs not kept as evidence:** after decision 1, one run under machine load failed two timing tests (`test_job_sampler` CPU share; `test_config` concurrent writers hit their 60 s join timeout), at about twice the usual run time; the unchanged re-run passed. Both are in `WP08_EVIDENCE.md`.
6. **Mutation drivers:** two mutants did not test what they meant (a wrong pattern in WP-08 run 3; a no-op replacement in WP-09). Both were rewritten and killed.

## Recommendation
**If the owner accepts the G05 design (decision 3), the AI recommends that the owner decide G05 = PASS (synthetic), with these G05 constraints carried forward.** Every threshold is met on its fixed denominator, and every row is PASS or MET within the stated scope, except the label review, which the owner accepted as a recorded exception. If the owner does not accept the design, G05 cannot pass: the blueprint exit is "G05 design accepted".

- **S-1, label review exception (MAC-APP-022):**
  - no person reviewed the G05 labels;
  - review 4's six concerns and its gaps are open (`docs/evidence/P05/WP08_LABEL_REVIEW.md`);
  - any change to a case, label or expectation needs a new review or owner decision.
- **S-2, synthetic records, no live drafting:**
  - every P05 record was written by the AI in the session as a synthetic fixture;
  - drafting with a live model (owner decision 2) was not used; a live Architecture or Planning engine is untested and stays a proposal source only.
- **S-3, owner rule at the facade:**
  - commands that record or approve design records need the APPROVER role, and an APPROVER caller acts as the owner; an agent cannot draft through the facade either;
  - the domain's own owner checks are not reached through the facade;
  - caller identity over IPC comes with the transport (G07/G10, with R-5).
- **S-4, coverage outside the labelled corpus:** baseline immutability without a reopen, freeze preconditions, forged bindings, `ambiguous_record`, two intent snapshots and the smaller BA and PLAN rules are refused by the code and partly unit-tested, but not seeded in the corpus.
- **S-5, links, not quality:** the trace shows that every record is linked and current, not that a design is adequate. The owner's acceptance of the G05 design is the quality check, for that design only.

**Still in force:**
- **G04 constraints R-1..R-6 (MAC-APP-020).**
- **G03 constraints C-2..C-7 (MAC-APP-017):** C-1 is met on this host (MAC-APP-018); the TRACE-01 part of C-4 is met by WP-00, the other C-4 rows stay open; C-6 now also covers P05: all reviews were AI self-review or AI review.
- **G01 and G02 constraints:** supervised synthetic work only; no unattended runs; no real or confidential code until Data Controls are off and the terms are re-reviewed (MAC-APP-007); stop on the first provider 401.

**The decision is the owner's.** This packet does not pass the gate.

## If G05 passes: what may follow
- **May:** start P05A (Claude CLI as a second provider, `docs/roadmap/CR-001_CLAUDE_CLI_PROVIDER.md`, MAC-APP-021) on a new phase branch from this candidate: WP-P05A-00 (the owner reviews the Claude CLI terms and data controls) and WP-P05A-01 (install and doctor, offline). P05A ends at gate G05A before any live Claude use and before engines go live in P06.
- **Must:** respect S-1..S-5, R-1..R-6 and C-2..C-7, and get owner approval for each live batch and any download.
- **May not:**
  - run Claude CLI or Codex live without a batch approval;
  - use real data;
  - run unattended;
  - merge to `main`, release or deploy.
