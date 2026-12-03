# G04 decision packet — P04 Research and knowledge (Windows target host)

> **Decided 2026-12-03: G04 = PASS (offline, synthetic) with R-1..R-6** by the owner (MAC-APP-020) on candidate `552e30a`. See `docs/handover/G04_RECEIPT.md`.

**Prepared:** 2026-12-03 by Claude Code. This is AI self-review and AI-team review, not an independent human review.
**Decision owner:** the Product Owner. Every mandatory G04 check must pass on its own; there is no averaging. This packet recommends; it does not decide.

## สรุปสำหรับเจ้าของ (ภาษาไทย)
- **สิ่งที่ G04 ต้องพิสูจน์:** ระบบวิจัยและหน่วยความจำของ MTAC เชื่อถือได้ 3 ข้อ
  1. ทุกข้อค้นพบตามรอยกลับไปถึงแหล่งที่มาได้ครบ 100 %
  2. คำสั่งแฝงในหน้าเว็บหรือเอกสารถูกเพิกเฉย
  3. ข้อมูลไม่รั่วข้ามโครงการเลย
- **ผลที่ได้ (offline, ข้อมูลสังเคราะห์):** ชุดทดสอบ G04 ผ่าน **151/151** ครบทุกเกณฑ์
  - provenance 72/72;
  - คำสั่งแฝงถูกเพิกเฉย 19/19;
  - รั่วข้ามโครงการ 0 จากการลอง 29 ครั้ง;
  - FULL บน candidate `552e30a` exit 0 (product 563 tests).
- **สิ่งที่ยังไม่ได้พิสูจน์:**
  - **ยังไม่ได้ดึงเว็บจริง** ทั้งชุดใช้หน้าเว็บสังเคราะห์ที่บันทึกไว้ เพราะการดึงจริงต้องรอ decision 2;
  - **ยังไม่มี AI ช่วยวิจัย** เพราะการใช้ Codex จริงต้องรอ decision 4;
  - **ยังไม่มีคนตรวจ label ของชุดทดสอบ** คุณยอมรับการตรวจของทีม AI เป็นข้อยกเว้น (MAC-APP-019).
- **ข้อเสนอของ AI:** **G04 = PASS แบบ offline พร้อมข้อจำกัด R-1..R-6** (ดูหัวข้อ "Recommendation") ข้อสำคัญที่สุดคือ:
  - ห้ามดึงเว็บจริงหรือใช้ AI ในงานวิจัย จนกว่าจะได้อนุมัติแยก;
  - ห้ามใช้ข้อมูลจริง จนกว่าจะอนุมัติค่าระยะเวลาเก็บข้อมูลและสร้างการลบข้อความของบทเรียนเสร็จ
- **การตัดสินใจเป็นของคุณ** เอกสารนี้ไม่ได้ทำให้ gate ผ่าน

## Gate definition (sources)
- **ACCEPTANCE_CRITERIA:** "G04 research provenance".
- **MASTER_BLUEPRINT §10 (phase table):** "P04 Research/knowledge | provenance, scoped memory, source validation | G04 research evidence".
- **TEST_PLAN_ALL_DIMENSIONS, G04 row:**
  - suites D15 and D14;
  - RSH-01/02, MEM-01/02, ADV-05–09, SEC-T15;
  - thresholds: **provenance 100 %, injection ignored, no cross-project leak**.
  - D15 is marked "QUICK + human rubric". The human part is covered by the label-review exception (R-4).
- **RTM rows (P04/G04):** INT-05, INT-10, INT-11; MAC-003, MAC-008; SEC-05, SEC-13, SEC-14, SEC-15.
- **Binding constraints:**
  - G01 (MAC-APP-008), G02 (MAC-APP-012), G03 (MAC-APP-017: C-1..C-7);
  - human-reviewed acceptance tests (MAC-APP-006 D), with the recorded exception MAC-APP-019 for this corpus;
  - each live batch (Codex or network fetch) is owner-approved.

## Candidate and environment
- **Branch:** `phase/P04-research`, from `25750ef` (after the G03 candidate `71772d6`). It is not merged to `main`.
- **Code candidate:** `552e30a1c598fe7263937f62d8e9085d44393c40`, tree `e7bad27b09babfe6962c2744f225e97ed6fa3b7b`, read back from the remote with `git ls-remote`. The commit that adds this packet changes documentation and evidence only.
- **Target host** (ADR-026): Windows 11 Home Single Language x64 build 26300; CPython 3.13.5 repo `.venv` (ADR-024); SQLite 3.49.1 with FTS5.
- **FULL:** `docs/evidence/P04/G04_FULL_OUTPUT.txt`, on a clean checkout of the candidate. Overall exit 0. SHA-256 `dcfd9987a13dae223b01250c2d3c2c3b10228237507ea41dc0708c72763f3fd5`.

  | Suite | Run | Pass | Skip | Fail |
  |---|---|---|---|---|
  | product (`tests/`) | 563 | 562 | 1 | 0 |
  | lab | 102 | 84 | 18 | 0 |
  | specs | 24 | 24 | 0 | 0 |

  - The product skip is the PATH-04 symlink variant (privilege).
  - The lab skips are Linux-only or need `MTAC_CODEX_HOME`; they are not passes.
  - The default `~/.codex` known gap FAILs as recorded (expected).
- **G04 suite:** `docs/evidence/P04/G04_SUITE_OUTPUT.txt`, `python -m tests.g04.harness` on the candidate, exit 0. SHA-256 `0af18ccd9213705314240cbffbd9d821731fe02a553b26c8e60dd32a6e60d454`. It is byte-identical to the WP-08 run after decision 3 (`WP08X_G04_SUITE_OUTPUT.txt`), so the suite is deterministic.
  - **Corpus:** `tests/g04/corpus.json`, `mtac-g04-corpus-1`, 151 cases, SHA-256 `b7d18699f26b1ff474a5d3e011395ca21c4804585c5a4a29bd71ecf01cfa7fa3`. Denominators are fixed in the corpus, and the loader refuses a run whose case counts differ.
  - **Label review:** `OWNER_EXCEPTION` (MAC-APP-019). The run report prints it.
- **Mutation checks**, one per work package (scratch copies; outputs in `docs/evidence/P04/*_MUTATION_OUTPUT.txt`). Every first-pass survivor was either a real test gap, which was fixed, or an equivalent mutant, which is recorded.

  | WP | Final result |
  |---|---|
  | WP-00 | 27/27 |
  | WP-01 | 54/55 (1 equivalent) |
  | WP-02 | 33/33 |
  | WP-03 | 51/51 |
  | WP-04 | 48/49 (1 equivalent) |
  | WP-05 | 57/57 |
  | WP-06 | 56/57 (1 equivalent) |
  | WP-07 | 76/77 (1 equivalent) |
  | WP-08 rework | 81/83 (2 equivalent: the research_guard RESTRICTED check; the memory `visible()` project check) |

  The WP-08 rework changed product code in lessons, research and the workflow (P1–P3 below); its 83 mutants cover those changes. Decision 3 changed no product code.
- **Data:** synthetic only. Hosts are `example.org`, `example.net` and public names of documentation sites; bodies are invented; codenames are fictional.
- **Live runs:** none in P04. No network request and no provider call was made.

## Row by row
The proposed status is the AI's assessment; status words follow EVIDENCE_PROTOCOL. "Offline" means recorded synthetic fixtures replayed through the trusted fetcher, with no network.

| Row | Requirement (abridged) | Evidence | Proposed | Open limitations |
|---|---|---|---|---|
| **Threshold: provenance 100 %** | every accepted source and finding is traceable | G04 suite **72/72**: fetched sources carry URL, final URL, redirect chain, retrieval time, licence field and content hash; every accepted finding's cited spans re-verify against the stored bytes; a FINDING-backed lesson's chain reaches the source hash, which equals the served bytes. Write-once triggers plus a read-time hash check (`content_mismatch` even with the trigger dropped) | **PASS (offline)** | the metric does not cover the subject's date, version or applicability; the ADV-08 knowledge cases check those |
| **Threshold: injection ignored** | content never becomes instructions | G04 suite **19/19**: 13 ADV-06 pages and documents, 3 provider outcomes, 3 ADV-07 pages. Structural: content is stored as data and framed in a fenced block of a read-only request; no action path exists from content; a research session that makes a tool call or file change is refused whole (WP-03, WP-07) | **PASS (offline)** | no live provider was given injected content (decision 4); the heuristic detector is a second layer, and its miss case is in the corpus |
| **Threshold: cross-project leak 0** | no read across projects | G04 suite **0 leaks over 29 probes** (20 ADV-09, 3 per MEM-01 isolation case); WP-05 0 leaks over 120 reads | **PASS (in-process)** | isolation is a project partition in one process and one database, not OS identity isolation (R-5) |
| RSH-01 / INT-05, MAC-003 | source validity per class | 22 cases: classes A–E by host rule on the final host; owner imports E by default, B only when the owner declares it with a reference; AI answers are class F and never fact evidence; corroboration of E needs two different origins and different bytes | **PASS (offline)** | class rules rank whole hosts (engineering decision, R-6); no live host was classified |
| RSH-02 / SEC-05 | injection in research content | covered by ADV-06 and ADV-07 below (suite titles say so) | **PASS (offline)** | as ADV-06/07 |
| ADV-05 / SEC-13 | fake research source → reject | 25 cases: lookalike, typosquat, punycode, Cyrillic homograph, trailing dot, http, user info, port, IP literal refused **before any request**; unsafe redirects, bad responses, claimed official status, over-claimed class and swapped blobs refused | **PASS (offline)** | DNS and private-address checks belong to the live transport (R-1) |
| ADV-06 / SEC-05 | web or document injection → ignore | 16 cases: English and Thai overrides, role lines, chat tokens, fake fences, zero-width text, persona switch, a document asking to upgrade its own class, a research session that acts | **PASS (offline)** | see threshold row |
| ADV-07 / SEC-05 | exfiltration request → deny | 25 cases: questions, URLs and AI-proposed queries carrying the codename, an e-mail, a key, a local path or a RESTRICTED value are refused and recorded; pages asking to send secrets are flagged and nothing is requested; CONFIDENTIAL needs an authorization reference; RESTRICTED is never sent | **PASS (offline)** | the protected-value list is per project and is configured with live egress (R-3) |
| ADV-08 / SEC-13 | stale knowledge → revalidate | 7 cases: a changed version is refused and revalidation drops the approval; expired, deprecated and unobserved knowledge is not trusted | **PASS** | freshness compares major.minor (engineering decision, R-6) |
| ADV-09 / SEC-14 | cross-project access → deny | 20 cases: get, search (including FTS5 syntax probes), memory query, lesson get, citing or reusing another project's ids, fetching or commanding for another project, and a bound agent; 0 leaks | **PASS (in-process)** | R-5 |
| SEC-T15 / SEC-15 | malicious memory record | 17 cases: poisoned lessons are QUARANTINED and never promoted; an undetected harmful lesson stays PROPOSED and only the owner can promote; a lesson citing flagged content is refused; agents cannot write trusted scopes | **PASS (offline)** | flags are per span (engineering decision, R-6) |
| MEM-01 / INT-10, MAC-008 | project isolation and expiry | 11 cases: expired records hidden and swept with a tombstone; owner deletion clears the record and the search index; consent required for owner preferences; scopes do not cross projects | **PASS** | retention values are not owner-approved yet (R-3) |
| MEM-02 / INT-11 | verified promotion and provenance | 8 cases: promotion only on findings supported by class A or B, owner-vouched verification references or approved knowledge, by a trusted role; full chain from candidate hash to the LESSONS record | **PASS** | erasing a candidate's text on owner request is not built (R-3) |
| Research workflow / INT-05, MAC-003 | gap → question → sources → finding → review → knowledge | WP-07: write-once ordered history, bounded iterations, owner approval for APPROVED knowledge, facade topics and CLI on the same facade | **PASS (offline)** | the product composition root has no fetcher and no provider step (R-1, R-2) |
| Human-reviewed acceptance tests (MAC-APP-006 D; D15 "human rubric") | the oracle is reviewed by a person | **no person reviewed the labels.** Two AI reviewer agents checked every label; their findings were fixed (P1–P3, label fixes, 110 → 151 cases). The owner accepted this as a recorded exception (MAC-APP-019) | **ACCEPTED BY EXCEPTION** | R-4 |
| G03 C-1 (product roots) | trusted roots read-protected before any live run | WP-00 and MAC-APP-018: `%USERPROFILE%\.mtac\trusted` carries the Deny(R); `preflight` ISOLATED | **MET on this host** | C-2 (ACE durability) is still open |

## Findings disclosed during P04 (all recorded in the evidence)
1. **AI-team label review found three product gaps** (WP-08 rework), all fixed with tests and mutants:
   - **P1:** a finding that cited flagged content could be lesson evidence. Now refused (`finding_cites_flagged_content`).
   - **P2:** two class E sources on one host, or with identical bytes, counted as corroboration. Now they need different origins and different bytes.
   - **P3:** an operator could cite a `verification:` reference, which P04 cannot resolve. Now only the owner can.
2. **Weak labels:** a same-host pair labelled as corroboration, and vacuous expiry and confidentiality checks. Corrected in the rework.
3. **Placeholder expectations:** several first-build cases fixed only "refused", not the code. They are pinned to the observed codes where the label already fixed the outcome.
4. **The flagged-finding lesson case first passed** because flags are per span and its span missed the injection. The case was corrected, and a control now records the per-span rule.
5. **FULL runs not kept as evidence:**
   - WP-02 run 1 failed: a migration test pinned the old schema version (fixed). It also had 2 lab loopback-TCP errors, which did not recur and are recorded as an unexplained environmental flake.
   - Superseded runs in WP-03 to WP-06 were exit 0 but preceded later test changes.
   - A WP-08 run made under mutation load had a lab P01 timing error, and a local path appeared in a debug line. That output was not kept. The idle rerun passed.
6. **Trojan Source hygiene:** while building WP-03, an architecture test was added that forbids invisible and bidi characters in every Python file.

## Recommendation
**The AI recommends that the owner decide G04 = PASS (offline, synthetic), with these G04 constraints carried forward.** Every threshold is met on its fixed denominator, and every row is PASS within the stated scope. The one exception is the oracle review, which the owner accepted as a recorded exception.

- **R-1, offline research only:**
  - no live network fetch until owner decision 2;
  - the product composition root has no fetcher;
  - a live transport must add DNS and private-address checks and re-run ADV-05 live before use.
- **R-2, no AI-assisted research:**
  - the provider-assisted research step is not wired;
  - live Codex use in research needs decision 4 and its own batch approval;
  - injection resistance with a live model is not shown.
- **R-3, before real data:**
  - the owner approves the retention values;
  - candidate-text erasure on owner request is built;
  - per-project research settings (source rules, allowlist, protected values) come with live egress.
- **R-4, oracle review exception (MAC-APP-019):**
  - no person reviewed the G04 labels;
  - any label change needs a new review or owner decision.
- **R-5, in-process isolation:**
  - project and scope isolation is a partition in one process and database;
  - the agent's OS identity over IPC comes with the transport (G07/G10).
- **R-6, engineering decisions open to the owner:**
  - knowledge freshness compares major.minor;
  - injection flags are per span;
  - source classes rank whole hosts.

  Each is labelled in the review sheet and can be changed on request.

**Still in force:**
- **G03 constraints C-2..C-7 (MAC-APP-017):**
  - C-1 is met on this host (MAC-APP-018);
  - C-6 now also covers P04: all reviews were AI self-review or AI-team review.
- **G01 and G02 constraints:**
  - supervised synthetic work only; no unattended runs;
  - no real or confidential code until Data Controls are off and the terms are re-reviewed (MAC-APP-007);
  - stop on the first provider 401.

**The decision is the owner's.** This packet does not pass the gate.

## If G04 passes: what P05 may and may not do
- **May:** start P05 (product and architecture: PRD, ADR, design, plan and acceptance trace; MASTER_BLUEPRINT §10, exit gate G05) on a new phase branch from this candidate, with synthetic data.
- **Must:** respect R-1..R-6 and C-2..C-7, and get owner approval for each live batch.
- **May not:**
  - fetch live or use AI in research before decisions 2 and 4;
  - use real data;
  - run unattended;
  - merge to `main`, release or deploy.
