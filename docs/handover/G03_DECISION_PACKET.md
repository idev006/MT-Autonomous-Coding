# G03 decision packet — P03 Secure walking skeleton (Windows target host)

> **Decided 2026-12-02: G03 = PASS with C-1..C-7** by the owner (MAC-APP-017) on candidate `71772d6`. See `docs/handover/G03_RECEIPT.md`.

**Prepared:** 2026-12-02 by Claude Code. This is AI self-review, not an independent human review.
**Decision owner:** the Product Owner. Every mandatory G03 check must pass on its own; there is no averaging. This packet recommends; it does not decide.

## สรุปสำหรับเจ้าของ (ภาษาไทย)
- **สิ่งที่ G03 ต้องพิสูจน์:** งานจริง 1 งานที่มีขอบเขตชัดและใช้ข้อมูลสังเคราะห์ วิ่งครบเส้นทาง brief → โค้ด → ตรวจด้วยเทสต์ลับ แบบไม่มี UI
- **ผลที่ได้:** **พิสูจน์แล้วแบบ live (L6-1)**
  - Codex เขียน `booking.py`
  - MTAC เก็บ candidate เอง (`e4e440a`)
  - เทสต์ลับที่คุณอนุมัติผ่าน 9/9 และ agent อ่านเทสต์ไม่ได้ระหว่างทำงาน
  - คุณอนุมัติ candidate แล้ว governor ออก `gate.passed`
- **AI-07 (login จริงและการกันความลับ):** ผ่านใน L5-4
  - ก่อนหน้านั้นล้ม 3 รัน: รันที่ 1 และ 2 ล้มเพราะปัญหาการเรียก Codex ส่วนรันที่ 3 พบว่า **sandbox อ่านไฟล์ได้ทุกไฟล์**
  - แก้ด้วย Deny(R) ที่โฟลเดอร์ `p03-trusted` และตรวจก่อนรันทุกครั้ง
- **ข้อเสนอของ AI:** **G03 = PASS พร้อมข้อจำกัดที่ต้องยกไปข้างหน้า** (ดูหัวข้อ "Recommendation") ข้อสำคัญที่สุดมี 3 ข้อ:
  1. **การกันการอ่านมีผลเฉพาะโครงสร้างโฟลเดอร์ของ P03 slice** ส่วนโฟลเดอร์ข้อมูลของตัวผลิตภัณฑ์จริงยังไม่มี Deny(R) และยังไม่มีการตรวจใน doctor
     - ห้ามรัน live ด้วย roots ปกติของผลิตภัณฑ์จนกว่าจะแก้ข้อนี้
  2. **ตอนตรวจเทสต์ โค้ดของ candidate รันด้วยบัญชีของคุณ** (C3) จึงยังใช้ได้กับงานสังเคราะห์ที่คุณดูแลอยู่เท่านั้น จนถึง ADR-007 option B ที่ G07
  3. **การรีวิวทั้งหมดเป็น AI self-review** ไม่มีการรีวิวโค้ดโดยมนุษย์อิสระ
- **การตัดสินใจเป็นของคุณ** เอกสารนี้ไม่ได้ทำให้ gate ผ่าน

## Gate definition (sources)
- **ACCEPTANCE_CRITERIA:** "G03 one real restricted brief-to-code task".
- **MASTER_BLUEPRINT §9:** "P03 secure walking skeleton … G03 one real bounded task verified".
- **TEST_PLAN_ALL_DIMENSIONS, G03 row:**
  - suites D3, D4, D5 and D8;
  - ARCH-01/02; AI-01–07; EXEC-01; GIT-01;
  - COM-001–003, COM-012, COM-018, COM-019, COM-023;
  - BAT-01/02; QA-01; SEC-07 (ADV-10/11); SEC-12 (ADV-04/16);
  - one real brief→candidate, as a headless vertical slice with a protected oracle.
- **RTM rows (P03/G03):** AES-001, 004, 005, 008, 010, 012, 013, 015; MAC-002 (TRACE-01), MAC-007 (EXEC-01), MAC-016 (GIT-01); SEC-07, SEC-12.
- **Blueprint risk controls assigned to G03:**
  - AR4-01 (ports and fitness), AR4-02 (no peer-engine coupling), AR4-05 (frozen hash and protected policy), AR4-06 (CLI parity);
  - AR4-11 (external oracle/collector; with G07), AR4-13 (logical engine grouping), AR4-19 (approval binding; with G09).
- **Binding constraints:**
  - G01 (MAC-APP-008) and G02 (MAC-APP-012);
  - human-reviewed acceptance tests (MAC-APP-006 D);
  - each live batch is owner-approved (MAC-APP-013, 015, 016).

## Candidate and environment
- **Branch:** `phase/P03-walking-skeleton`, from `2433c65`. It is not merged to `main`.
- **Code candidate:** `71772d64f34f9f3b77707cde08d61c5356fda66a`, tree `56266c8f2be03ba38f28bd8da1fae5e2238cda77`, read back from the remote with `git ls-remote`. The commit that adds this packet changes documentation only.
- **Target host** (ADR-026): Windows 11 Home Single Language x64 build 26300.
  - CPython 3.13.5 repo `.venv` (ADR-024);
  - codex-cli 0.147.0 with the MTAC `CODEX_HOME` and the keyring store.
- **FULL:** `docs/evidence/P03/G03_FULL_OUTPUT.txt`, base `c1b9ab0` plus the two test files committed in `71772d6`. Overall exit 0. SHA-256 `433a3c8636864fddf3408ceaa5bcadbe6aef181ef9b5689b597c8849a91a87d0`.

  | Suite | Run | Pass | Skip | Fail |
  |---|---|---|---|---|
  | product (`tests/`) | 356 | 355 | 1 | 0 |
  | lab | 102 | 84 | 18 | 0 |
  | specs | 24 | 24 | 0 | 0 |

  - The product skip is the PATH-04 symlink variant (privilege).
  - The lab skips are Linux-only or need `MTAC_CODEX_HOME`; they are not passes.
  - The default `~/.codex` known gap FAILs as recorded (expected).
- **Mutation checks**, one per work package (scratch copies; outputs in `docs/evidence/P03/*_MUTATION_OUTPUT.txt`). Every first-run survivor was either a real test gap, which was fixed, or a faulty or equivalent mutation, which is recorded.

  | WP | Final result |
  |---|---|
  | WP-01 | 14/14 |
  | WP-02 | 22/22 |
  | WP-03 | run 1 20/24, then the 4 corrected or after added tests 4/4 (only those 4 re-run) |
  | WP-04 | run 1 14/16, then the 2 survivors 2/2 (only those re-run) |
  | WP-05 | 24/24 |
  | WP-06 | 12/12 |
  | WP-07 | 28/28 |
  | WP-08 | 18/18 |
  | WP-09 | 28/28, run 3 11/12 (1 equivalent) |
  | WP-10 | 9/9 |
  | L5-3 mitigation | 15/15 (run 1 12/15; 3 real gaps fixed) |
- **Data:** synthetic only.
- **Live runs** (`docs/evidence/P03/live/ledger.json`; every run owner-approved and supervised):

  | Run | Result |
  |---|---|
  | L5-1 | FAIL: npm `.cmd` shim |
  | L5-2 | FAIL: git-repo check |
  | L5-3 | FAIL: secret readable |
  | L5-4 | **PASS** |
  | L6-1 | **PASS** + owner approval + gate |

  - Every failure was diagnosed at zero quota and fixed with tests.
  - L5-5 and L6-2/3 are unused.

## Row by row
The proposed status is the AI's assessment; status words follow EVIDENCE_PROTOCOL.

| Row | Requirement (abridged) | Evidence | Proposed | Open limitations |
|---|---|---|---|---|
| **One real brief→candidate** (ACCEPTANCE, §9) | a real bounded task, verified, headless | **L6-1 live:** contract `14ea53e5…`; isolation probe ISOLATED (oracle unreadable); Codex COMPLETED with VERIFIED usage; trusted capture `e4e440a`; TrustedVerifier PASSED 9/9; **owner approval → `gate.passed`** with `verification:ver-a-1` (`live/L6_LIVE_EVIDENCE.md`) | **PASS** | 1 live run, 1 host, 1 synthetic task. The candidate carries a `cpython-310.pyc` artefact (no effect on the verdict; capture hygiene follow-up) |
| ARCH-01 / AES-001, 004, 012 | layering, no forbidden imports, headless parity | AST fitness rules: shell→core→ports→engines, acyclic, no relative imports, transitive purity, shells reach only ports (`specs/v060` `shell_forbidden`), composition-root rules; CLI ≡ ApplicationPort parity (WP-06) | **PASS (G03 scope)** | UI-05 detach and the Qt shell are G10 |
| ARCH-02 / AES-004 | adapter substitution | COM-018: two engines behind the same id through the host; AI-01: the same gateway scenarios on FakeProvider and the real Codex adapter (WP-03/07) | **PASS (G03 scope)** | provider swap at G11 (AES-006) |
| AI-01–03 | parity, ordered events, fail-closed capabilities | WP-07 (parity, event gap → FAILED, UNKNOWN/UNSUPPORTED refused, frozen provider version and capability hash); live streams mapped in L5-4/L6-1 | **PASS** | VISION and TOOL_CALLING stay UNKNOWN |
| AI-04 | cancellation, deadline | WP-07/08: cancel before and mid-run, deadline TIMED_OUT, real process tree killed | **PASS (offline + real process)** | a live Codex cancel was not exercised in P03 |
| AI-05 | quota and auth stop the run | first 401 kills the real tree in under 5 s (WP-08); quota stop is published (WP-07) | **PARTIAL** | the quota wording is not live-verified (no real limit observed); the live 401 was seen only in a zero-quota diagnosis, outside the adapter |
| AI-06 | no paid spend, no fallback | WP-07: paid spend refused; a second provider is never started | **PASS** | — |
| AI-07 | live authentication and secret isolation | **L5-4:** COMPLETED, VERIFIED, env canary absent, canary file read **denied**, no escape, file unchanged. L5-1–3 failures and fixes are in `live/L5_LIVE_EVIDENCE.md` | **PASS with an owner-applied mitigation** | see constraints C-1 and C-2. The escape was blocked by Codex's patch policy, so OS-level write denial is still from P01 T06/T09. One run, one host |
| EXEC-01 / MAC-007 | process boundary | Job Object tree (suspended start, no breakaway, kill on close, confirmed terminate), no shell, exact env; **`.cmd`/`.bat` launchers refused** (found live in L5-1) (WP-08, L5) | **PASS (supervised)** | a Job Object is not a sandbox; ADR-007 option B open (G07) |
| GIT-01 / MAC-016 | candidate and branch | trusted bare repo; workspace without Git metadata; write-once candidate ref; swap detection; planted `.git` and junctions refused (WP-08); live capture in L6-1 | **PASS** | no ignore rules (the `.pyc` artefact was captured); retention policy pending |
| COM-001, 019 / AES-013 | lost reply/retry; stale revision and idempotency conflict | WP-03/04: same receipt and run, also across a restart; conflicts rejected with the store unchanged | **PASS** | COM-028 is G06 |
| COM-002, 003 / AES-013 | codec strictness; version negotiation | WP-02: 3000-case fuzz, duplicate keys, NaN, depth, partial frames; no downgrade; 1.1 refused | **PASS** | no IPC transport yet (P10); the MT-CP 1.1 decision is open |
| COM-012 | agent cannot emit `gate.passed` | role authority at publish; an impostor `core.governor` and an agent are denied; the identity comes from the Windows token SID (WP-03/06) | **PASS (in-process)** | the OS-identity check over IPC comes with the transport (G07/G10) |
| COM-018, 023 / AES-015 | engine substitution; init order, timeouts, reverse shutdown | WP-03 | **PASS** | engine timeouts are soft (abandoned, not killed); COM-024 is G08 |
| BAT-01/02 / AES-008 | wrapper parity, exit codes, safe clean | `run-cli.bat` from an unrelated CWD: version, usage, `--help`; exit codes 0/2–6 in-process (WP-06) | **PARTIAL** | store-backed commands were not run through the real wrapper; the other §4.7 wrappers are not built yet |
| QA-01 / AES-005 | offline suite; protected verification | WP-09: static expected set, nonce control, atomic report, observed counts and hashes, a stdout claim never accepted; FULL above; live L6-1 verdict | **PASS for supervised synthetic work** | **C3:** candidate code is not isolated at verification time; QA-02/03 are G07 |
| SEC-07 (ADV-10/11) | protected SSOT and tests | WP-05 IntegrityGuard (edit/add/delete/junction detected, durable violation event); oracle source and staged copy re-checked (WP-09); oracle **read-denied** to the sandbox in L6-1 (probe ISOLATED) | **PASS (P03 slice layout)** | the P01 T06 finding "oracle readable unless protected DACL" was not carried into WP-09 and was found again live in L5-3. Product roots are not covered (C-1) |
| SEC-12 (ADV-04/16) | approval binding | WP-03: candidate, policy, scope and expiry mismatches each fail; **live:** the L6-1 approval was bound to `e4e440a` and policy `ff1cc4f9…` before `gate.passed` | **PASS** | approvals are local, from the owner SID; no second approver |
| TRACE-01 / MAC-002 | frozen baseline | WP-05: canonical contract hash, eligibility-only freeze, `check_baseline` (changed, missing, expired); preflight rejects a stale policy, acceptance or config | **PARTIAL** | the core does not yet re-check requirement baselines at run start; the SSOT manifest kind is not bound in the contract |
| AES-010 | gateway | AI rows above | **PASS except AI-05 PARTIAL** | as above |
| Human-reviewed acceptance tests (MAC-APP-006 D) | the oracle is reviewed by a person | the owner personally reviewed and approved the 9-test oracle, SHA-pinned (MAC-APP-014) | **PASS (this oracle)** | other oracles need their own review |
| AR4-01/02/05/06/11/13/19 | blueprint risk controls | fitness rules (01/02/13), frozen contract and policy manifests (05), CLI parity (06), external collector and protected oracle (11, P03 part), approval binding (19, P03 part) | **PASS (G03 part)** | AR4-11 and AR4-19 continue at G07/G09 |

## Findings disclosed during P03 (all recorded in the evidence)
1. **The npm `codex.CMD` shim ran Codex through `cmd.exe`** (L5-1). The Thai prompt was mangled, and the "no shell" rule was silently broken. Fixed: native `codex.exe` resolution, and the runner refuses shell launchers.
2. **Codex refuses a workspace without Git metadata** (L5-2). Fixed: `--skip-git-repo-check` is a required flag. It changes no sandbox, network or approval setting.
3. **The Codex Windows sandbox does not restrict reads** (L5-3; confirmed at zero quota on drive F:).
   - Mitigation: trusted roots under an owner-protected `p03-trusted` folder with `CodexSandboxUsers` Deny(R). The agent applied the ACE after the owner delegated it.
   - Every live run checks the ACE and runs an ISOLATED probe first, fail closed.
4. **The L5 slice roots were MSIX-virtualized** into the Claude package `LocalCache` (a P01 T09 rule violation). Fixed for the slice by using `%USERPROFILE%\.mtac`.
5. **The L5-3 escape check was weak:** the target folder did not exist. Fixed: the folder is created first.
6. **Process lesson:** findings 3 and 4 had both been recorded in P01 (T06 oracle DACL, T09 MSIX) but were not carried into the P03 design. Future WPs should check the P01 residual-risk list explicitly.

## Recommendation
**The AI recommends that the owner decide G03 = PASS, carrying forward these G03 constraints.** Every mandatory row is PASS, PASS within scope, or PARTIAL with a named later gate.

- **C-1, product data root:** sandbox read isolation is proven only for the P03 slice layout (`.mtac\p03-trusted`). **No live run with the product's default roots** until both of these are done:
  - an owner-applied Deny(R) (or the ADR-007 option B identity) protects the product trusted roots;
  - a doctor/preflight check equivalent to the slice's, fail closed, exists in the product.

  The product default roots under `%LOCALAPPDATA%` are also MSIX-virtualized when started from a packaged shell; the root location must be decided then.
- **C-2, ACE durability:** whether the Deny(R) survives Codex upgrades or sandbox re-setup is untested. The live precondition re-checks the ACE before every run.
- **C-3, supervised synthetic only:** candidate code is not isolated at verification time (WP-09 C3). This holds until ADR-007 option B, SEC-11 and the QA-03 tamper tests (G07).
- **C-4, partial rows:**
  - AI-05 quota wording is not live-verified;
  - AI-04 live cancel is not exercised;
  - BAT-01/02 store-backed commands through the real wrapper are not run;
  - TRACE-01 has no run-start baseline re-check in the core, and the SSOT manifest is not bound.
- **C-5, capture hygiene:** exclude or refuse interpreter caches (`__pycache__`, `*.pyc`) in candidates. The sandbox PATH exposes an untrusted Python 3.10.
- **C-6, reviews:** all reviews are AI self-review or AI-team review. No independent human code or security review has taken place.
- **C-7, open decision:** MT-CP 1.1 (stream epoch) stays a proposal (P03_PLAN open item 3).

**Carried forward from G01/G02 (unchanged):**
- supervised synthetic work only; no unattended runs;
- no real or confidential code until Data Controls are off and the terms are re-reviewed (MAC-APP-007);
- human-reviewed acceptance tests;
- stop on the first provider 401;
- zips for owner-supervised testing only until G12;
- PATH-02 bundle at G12;
- CFG-03 multi-process untested;
- HG-08 for the state model.

**The decision is the owner's.** This packet does not pass the gate.

## If G03 passes: what P04 may and may not do
- **May:** start P04 (research/provenance, scoped memory; WBS) on a new phase branch from this candidate, with synthetic data.
- **Must:** respect C-1 to C-7 and get owner approval for each live batch.
- **May not:** run unattended, use real data, run live on the product's default roots before C-1 is met, merge to `main`, release or deploy.
