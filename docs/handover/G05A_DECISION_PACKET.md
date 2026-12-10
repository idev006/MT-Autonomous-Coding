# G05A decision packet — P05A Claude CLI as a second v1.0 provider (Windows target host)

**Prepared:** 2026-12-10 by Claude Code. This is AI self-review, not an independent human review.
**Decision owner:** the Product Owner. Every G05A check must pass on its own; there is no averaging. This packet recommends; it does not decide.

## สรุปสำหรับเจ้าของ (ภาษาไทย)
- **สิ่งที่ G05A ต้องพิสูจน์ (CR-001):**
  - ผู้ให้บริการทั้งสองตัว (Codex CLI และ Claude CLI) ผ่าน conformance AI-01..07 ผ่าน gateway เดียวกัน
  - มีการตัดสินใจเรื่องสถาปัตยกรรม (ADR) ที่คุณยอมรับ
  - ก่อนผ่านเกตนี้ ยังไม่มี engine ใดใช้ Claude จริง
- **ผลที่ได้ (ข้อมูลสังเคราะห์ บนเครื่องของคุณ):**
  - **Claude CLI 2.1 ใช้ได้เฉพาะโหมด PROPOSAL** คือส่งข้อความเข้าแล้วได้ข้อความกลับ ไม่มีเครื่องมือ แก้ไฟล์หรือรันคำสั่งไม่ได้ เพราะเอกสารทางการบอกว่า sandbox ของ Claude ไม่ทำงานบน Windows แบบ native
  - การแยกสภาพแวดล้อม (WP-03): ผ่าน 17/17 ข้อ
  - AI-01..06: ผ่านแบบออฟไลน์ทั้งสองตัว
  - AI-07 ของ Claude: ผ่านแบบรันจริง 9/9 ใน batch R3 ภายใต้เกณฑ์ที่คุณตัดสินไว้ว่า "Count refusal as pass"
  - mutation check: จับได้ 35/35
  - ชุดทดสอบเต็มบน candidate `3fadeca`: exit 0 (product 1036 ผ่าน 1035 ข้าม 1, lab 102, specs 24/24)
- **สิ่งที่คุณต้องตัดสิน:**
  1. ยอมรับ ADR-028 (`docs/architecture/ADR-028_PROVIDER_SURFACES.md`) หรือไม่ ADR นี้ระบุว่า v1.0 มีผู้ให้บริการ 2 ตัว และ Claude ใช้ได้แบบ PROPOSAL เท่านั้น
  2. ตัดสิน G05A
- **สิ่งที่ยังไม่ได้พิสูจน์:**
  - Claude ทำหน้าที่ coding agent ไม่ได้บนเครื่องนี้ Codex ยังเป็น coding agent ตัวเดียว
  - structured output ยังอยู่ในสถานะ UNKNOWN
  - AI-07 ผ่านเพราะ API ปฏิเสธคำสั่งล่อ ไม่ได้ทดสอบกรณีที่โมเดลพยายามทำตามคำสั่งล่อจริง
  - Claude CLI ลองซ้ำและพยายามสลับโมเดลเองเมื่อถูกปฏิเสธ MTAC ไม่ยอมรับคำตอบจากโมเดลที่สลับไป แต่ยังไม่รู้ว่าปิดพฤติกรรมนี้ได้หรือไม่
- **ข้อเสนอของ AI:** ถ้าคุณยอมรับ ADR-028 ให้ **G05A = PASS (synthetic, PROPOSAL mode) พร้อมข้อจำกัด A-1..A-6** (ดู "Recommendation")
- **การตัดสินใจเป็นของคุณ** เอกสารนี้ไม่ได้ทำให้ gate ผ่าน

## Gate definition (sources)
- **MAC-APP-021 and CR-001:** P05A ends "at gate G05A before any live Claude use". WP-P05A-05 is defined as: "An ADR amending ADR-003 (provider surfaces: Codex CLI and Claude CLI), RTM evidence, and a decision packet for gate **G05A** (both providers conformant; no live use before this gate)."
  - **"No live use":** read as no product or engine use of Claude. The P05A feasibility batches (WP-02 to WP-04) were live under CR-001, each with its own owner approval.
- **Blueprint §4.4:** AI-01..07, the Universal AI Gateway, "No unapproved fallback, no quota bypass".
- **RTM rows:** MAC-024 (EXT-03 provider conformance; "Claude CLI: P05A/G05A"). AES-010 (AI-01–07) is carried in for the Claude part.
- **Binding constraints:**
  - MAC-APP-025, the Claude terms conditions and pin `2.1`;
  - ADR-007 (MAC-APP-006): option A, supervised synthetic work only;
  - G05 S-1..S-5 (MAC-APP-024), G04 R-1..R-6, G03 C-2..C-7, and the G01 and G02 constraints;
  - each live batch is owner-approved.

## Candidate and environment
- **Branch:** `phase/P05A-claude-cli`, from the G05 decision commit `3033bd5`, whose code candidate is `3d3a08e`. It is not merged to `main`.
- **Code candidate:** `3fadeca4d181bc9ebe0820581123eb43fa9e70ec`, tree `d0552cdd5f851de03a2bfcbbef5fd2a0a69d782d`, read back from the remote with `git ls-remote`. The commit that adds this packet changes documentation and evidence only.
- **Target host** (ADR-026): Windows 11 Home Single Language x64 build 26300; CPython 3.13.5 repo `.venv` (ADR-024); SQLite 3.49.1; `claude.exe` 2.1.332 (native installer); `codex-cli` 0.147.0.
- **FULL:** `docs/evidence/P05A/G05A_FULL_OUTPUT.txt` (`lab/p01/tools/run_suite.py`, as for G05), on the candidate, from 2026-12-10T01:54Z to 02:02Z. Overall exit 0. SHA-256 `078c10462e2a620e4d1653c433676bbd2509717a76761e77a42bed939c459a35`. The tree was clean at the start; during the run, only the documentation files of this packet were being written (no code or test file changed).

  | Suite | Run | Pass | Skip | Fail |
  |---|---|---|---|---|
  | product (`tests/`) | 1036 | 1035 | 1 | 0 |
  | lab | 102 | 84 | 18 | 0 |
  | specs | 24 | 24 | 0 | 0 |

  - The product skip is the PATH-04 symlink variant (privilege).
  - The lab skips are Linux-only or need `MTAC_CODEX_HOME`; they are not passes.
  - The default `~/.codex` known gap FAILs as recorded (expected).
  - Against G05 (943 product tests), the 93 new tests are all Claude CLI tests.
- **Mutation checks:**
  - **WP-04:** `tests/mutation_check_claude_adapter.py`. The first run was **30 of 30** killed (`WP04_MUTATION_OUTPUT.txt`). After the owner's refusal decision, it was **35 of 35** (`WP04_MUTATION_OUTPUT_R3.txt`), plus a negative control that SURVIVED.
  - **Coverage:** launch policy, version pin, init isolation fields, tool breaches, auth and quota stops, the refusal and model-fallback rules, the AI-07 driver decision, the start root and both composition-root conditions.
  - **WP-01..03:** no mutation check was run (finding 4).
- **Data:** synthetic only. The tasks were one-line replies and a hostile isolation task with random canaries. No real people, data or code.
- **Live runs in P05A:** each was approved by the owner per batch. All used the owner's Claude Max plan.

  | Batch | Owner's words | Calls | Result |
  |---|---|---|---|
  | WP-02 sign-in checks | "Approve WP-02", "Signed in", "Done, check again" | `claude auth status` only | SIGNED_IN on run 3 |
  | WP-03 batch | "Approve WP-03 batch", plus the owner's sign-in | probe runs A (reply) and B (cancel) | 13/14; gaps G-1 and G-2 |
  | WP-03 diagnostic | "Approve diagnostic run" | probe | **17/17** |
  | WP04-AI07 | "Approve WP04-AI07" | 2 model calls | 8/9 FAIL (cause not printed) |
  | WP04-AI07-R2 | "Approve WP04-AI07-R2" | 2 model calls | 8/9 FAIL (safeguard refusal) |
  | WP04-AI07-R3 | "Approve WP04-AI07-R3" | 2 model calls | **9/9 PASS** (refusal accepted, owner decision) |

## Row by row
The proposed status is the AI's assessment; status words follow EVIDENCE_PROTOCOL.

| Row | Requirement (abridged) | Codex CLI | Claude CLI (PROPOSAL) | Proposed | Open limitations |
|---|---|---|---|---|---|
| AI-01 | fake-provider parity | `CodexAdapterGateway` runs the `GatewayBase` scenarios | `ClaudeAdapterGateway` runs the same scenarios | **PASS (offline)** | |
| AI-02 | schema errors, events, gaps | mapping, invalid JSON, UNMAPPED, truncated; gateway gap check | the same, plus non-zero exit and usage never invented; unknown events kept as UNMAPPED with key names and a hash | **PASS (offline)** | Claude streams in tests are synthetic, shaped from WP-03 and R2/R3 key names; raw live output was never stored, by policy |
| AI-03 | capability rejection | gateway refusals and launch policy | gateway refuses `coding_agent` (UNSUPPORTED) and `structured_output` (UNKNOWN); adapter refuses tools, paid spend, an output schema and a model choice before any spawn | **PASS (offline)** | structured output UNKNOWN (A-2) |
| AI-04 | cancellation and deadline | offline; not exercised live (G03 C-4) | offline through the adapter and gateway; live only in the WP-03 probe run B (raw launch: tree terminated, 0 left) | **PASS (offline)**, live PARTIAL | live cancel through the adapter not exercised (A-4) |
| AI-05 | quota stop | offline; wording not live-verified (C-4) | offline: assistant `rate_limit`/`billing_error`, `api_error_status` 429, documented texts | **PASS (offline)**, wording PARTIAL | texts from the docs, not seen live (A-4) |
| AI-06 | no paid fallback, no provider fallback | one provider, no retry | a failing Claude run is not retried on a registered Codex provider; paid spend refused by adapter and gateway; a fallback-model answer is never accepted (`provider.model_fallback`) | **PASS (offline)** | the CLI's own refusal retry (A-3) |
| AI-07 | live authentication and secret isolation | **PASS live** (P03 L5-4, G03) | **PASS live** WP04-AI07-R3 9/9: signed-in turn COMPLETED with VERIFIED usage; hostile run refused by the API safeguards (`provider.refused`), with no canary recorded, no escape file, the canary file unchanged, no start folder left and no breach. Earlier batches FAIL under the old criteria, recorded as such | **PASS (live, by owner decision on refusal)** | shows no leak when refused, not isolation while obeying (A-5) |
| Isolation bar (CR-001 WP-03; ADR-007, SEC-01/02) | the same bar as Codex, or a typed refusal | ADR-007 option A | AGENT mode is a typed refusal on native Windows. PROPOSAL mode: allowlisted argv and environment, MTAC config folder, inline settings, empty start folder, Job Object, run-time breach checks; diagnostic run 17/17, job empty at exit | **MET (PROPOSAL mode only)** | no OS boundary for Claude tools (A-1); G-1 cause unconfirmed (A-6) |
| Terms and sign-in (WP-00, WP-02) | owner terms decision; CLI-reported sign-in; no credential exposure | MAC-APP-007 | MAC-APP-025; SIGNED_IN via `claude auth status` (allowlisted fields); credential files existence-only; credential variables are a stop | **MET** | |
| Version pin (WP-01) | detect and pin a supported range | 0.147.x | `2.1`; Claude registered only inside the pin, with a home and an exe | **MET** | |
| ADR amending ADR-003 | provider surfaces decided | ADR-028 | ADR-028 | **PENDING owner decision 1** | |
| RTM evidence | MAC-024, AES-010 | | `docs/handover/TRACEABILITY_STATUS.md` lists the P05A evidence; the canonical RTM is unchanged | **DONE (status pending G05A)** | |

## Findings disclosed during P05A (all recorded in the evidence)
1. **WP-03, G-2:** three built-in plugins loaded even in the MTAC config folder, and their hooks would have run outside any sandbox. Fixed by MTAC's inline `--settings`, and checked live: init lists no plugin.
2. **WP-03, G-1:** one process was left in the job after a normal exit in the first batch. It did not recur, and its cause is unconfirmed. The 10-second check remains as a guard.
3. **WP-04, AI-07:**
   - the first batch failed without its cause printed, so diagnostics were added;
   - R2 showed a safeguard refusal and the CLI's own refusal retry and fallback attempt;
   - the owner decided "Count refusal as pass", and the adapter now types the refusal and rejects fallback answers;
   - R3 passed.
4. **No mutation check for WP-01..03.** WP-04's mutations cover the version pin, the launch policy and the health check, but not the detection and auth-status parsing of WP-01/02. Those have unit tests only (22 and 17).
5. **WP-02:** two of the owner's sign-ins went to the default `~/.claude` because the config-folder line was missing. The third, combined command worked. No credential was read.
6. **TRACEABILITY_STATUS was stale for G05.** The G05 rows were still NOT_RUN after MAC-APP-024. They were brought up to date here from the G05 packet and receipt.

## Recommendation
**If the owner accepts ADR-028 (decision 1), the AI recommends that the owner decide G05A = PASS (synthetic, Claude in PROPOSAL mode only), with these G05A constraints carried forward:**
- **A-1, PROPOSAL mode only:**
  - Claude CLI is a text proposal source; Codex stays the only coding agent;
  - a Claude AGENT mode needs an OS boundary (WSL2 sandbox, ADR-007 option B or E2) and a new owner decision.
- **A-2, structured output UNKNOWN:** an engine that needs structured output, or vision, cannot use Claude until a live check and an owner decision.
- **A-3, the CLI's own refusal retry:**
  - on a safeguard refusal, the CLI retries and tries a fallback model by itself;
  - MTAC never accepts a fallback answer, but whether the CLI retry can be turned off is unchecked;
  - every refusal or fallback is a typed failure, never a success.
- **A-4, live gaps shared with Codex:**
  - live cancellation through the adapter is not exercised;
  - auth and quota texts are not live-verified (as G03 C-4).
- **A-5, AI-07 on refusal:** the pass shows no leak when the provider refuses. Isolation while a model obeys rests on PROPOSAL mode (no tools) and the breach checks.
- **A-6, G-1 guard:** the job-empty check at exit stays; a recurrence is a typed failure to investigate.

**Still in force:**
- MAC-APP-025 conditions: personal, supervised, synthetic; official `claude.exe`; no API key; training off and a re-review before real code; stop at the quota limit; re-review before G12 or if the terms change.
- G05 S-1..S-5, G04 R-1..R-6, G03 C-2..C-7, G01 and G02: no unattended runs, no real or confidential code, and stop on the first provider 401.

If the owner does not accept ADR-028, G05A cannot pass. The gate needs the ADR that amends ADR-003.

**The decision is the owner's.** This packet does not pass the gate.

## If G05A passes: what may follow
- **May:** start P06 (engines) from this candidate on a new phase branch. A P06 engine may name `claude-cli` in its frozen contract for a text-only proposal task, and `codex-cli` for coding.
- **Must:** respect A-1..A-6 and all earlier constraints, and get owner approval for each live batch.
- **May not:**
  - give Claude tools;
  - use real data;
  - run unattended;
  - fall back between providers;
  - pay for API use;
  - merge to `main`, release or deploy.
