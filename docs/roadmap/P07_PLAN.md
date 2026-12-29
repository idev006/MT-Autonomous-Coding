# P07 plan: QA, evidence and security (G07 "trusted QA")

- **Authority:**
  - MAC-APP-032 (G06 PASS) allows P07 to start; MAC-APP-033 ("Start P07") starts it.
  - MAC-APP-034 is the owner's overnight mandate for P07: plan, build, verify and evaluate without asking, with team decisions recorded first.
- **Branch:** `phase/P07-qa-security`, cut from `phase/P06-workflow` at `3741074` (code identical to the G06 candidate `a18b807`).
- **Scope source:**
  - WBS P07: "protected test oracle, evidence, security".
  - Blueprint §10 P07: "full protected verifier, architecture fitness and adversarial/IPC authorization tests"; gate "G07 trusted QA".
  - Blueprint §4.6 (tests), §8 (security, trust and evidence: SEC-08/11/16/19, evidence manifest fields), §9 ("unauthorized successful actions 0", "candidate-bound evidence integrity 100%").
  - `docs/testing/TEST_PLAN_ALL_DIMENSIONS.md` G07 row: D6, D14, D17; QA-02/03, EVD-01, ADV-01–30 full, COM-010/012/013/025/029, SEC-T11, SEC-T16/T19; threshold "unauthorized successful actions 0".
  - RTM rows with a P07/G07 part: AES-002, AES-005, AES-017, INT-08, MAC-011, MAC-012, MAC-013, MAC-014, SEC-08, SEC-11, SEC-16, SEC-19.
  - MT-CP §6 (IPC trust boundary: redact before journal and UI, rate limits, no trust in `source`); `docs/security/THREAT_MODEL.md`.
- **Out of scope** (nothing here pulls them forward):
  - IPC transport, worker process and Qt bridge (P10). The transport parts of COM-020/029 and AES-017 are recorded for P10/G11 (W-3).
  - Recovery, backup, watchdog and endurance (P08): ADV-22/24/25/28 and the endurance part of ADV-30.
  - Publishing (P09): ADV-15/23.
  - UI close (P10): ADV-29.
  - Supply chain SBOM (D17, SEC-T06): G12 per the test plan; P07 adds only what TD-017 needs.
  - Live provider runs: every live batch needs the owner's approval.
- **Mode:** offline only. Fake or recorded providers, synthetic data, supervised.

## What P07 cannot close without the owner
- **OS identity (ADR-007 option B).** The candidate's tests run under the same Windows account as MTAC (G03 C-3). Three things stay **BLOCKED** until the owner runs option B (creating a separate account is the owner's action; MAC-APP-006 deferred it):
  - a candidate forging a nonce-correct report;
  - OS ACL denial, as opposed to detection, of writes to the store, the venv or the collector;
  - COM-012 identity from the OS.
- P07 adds **detection** for the tamper paths it can observe (TD-013 journal chain, TD-017 runtime seal) and records each blocked part, with its reason, in the G07 registry (TD-012). C-3 stays open.

## Work packages
Each WP lists its SSOT source and its tests. Design details the documents do not fix are team decisions TD-012..TD-018 in `docs/governance/TEAM_DECISIONS.md`, accepted before code.

| WP | Content | Source | Tests |
|---|---|---|---|
| WP-P07-00 | this plan; TD-012..TD-018 | MAC-APP-033/034 | Fable review |
| WP-P07-01 | **Journal hash chain** (schema v17): `prev_hash` and `entry_hash` per stream and epoch; v16→v17 migration; `verify_chain` | §8 SEC-08, SEC-19; TD-013 | chain unit tests; migration test; tamper (edit, delete, reorder, insert) detection |
| WP-P07-02 | **Security audit** (schema v17): append-only, chained `security_audit` table; every authorization denial at the facade boundary (command, query, replay, publish, CONTROL) recorded without payload; per-principal bound with a suppressed counter; `audit.read` query for OPERATOR only | §8 SEC-19; COM-013; MT-CP §6; TD-014 | SEC-T19 role tests; COM-013 cross-project query, subscribe and replay; flood bound |
| WP-P07-03 | **Secret guard on durable writes**: every durable payload, receipt result and command payload scanned before persistence; a hit is refused (`payload.secret`) and audited without the value. **Evidence export** (`mtac evidence export`): allowlisted topics only, scanned before write | §8 SEC-16; COM-025; MT-CP §6; TD-015 | COM-025 planted secrets and canaries in each write path; SEC-T16 export tests; artifact scan |
| WP-P07-04 | **Evidence manifest** (EVD-01): `EvidenceManifest` with the §8 fields, built by the core from one read transaction; `evidence.recorded` event; findings on any binding mismatch | §8; EVIDENCE_PROTOCOL; MAC-013; TD-016 | EVD-01 binding tests (each field mismatched in turn) |
| WP-P07-05 | **Mandatory quality gate** (QA-02): the governor composes approval, verification, security clear, journal chain intact and evidence manifest; new failure reasons | §4.6, §9; MAC-011; TD-016 | QA-02 tests per reason; existing gate tests unchanged |
| WP-P07-06 | **Runtime seal** (SEC-T11): `mtac runtime seal`; check before staging and after the collector in the verifier, and at run start when the config requires it; no self-update path in product code | §8 SEC-11; §4.7; TD-017 | SEC-T11 tests; architecture fitness test |
| WP-P07-07 | **Tamper suite** (QA-03 G07 part): candidate test code edits the collector copy, a sealed file and the store; junction in staging; forged report recorded as BLOCKED | §4.6; ADV-10/11/12/16; AR4-10; TD-018 | QA-03 tests |
| WP-P07-08 | **COM cases**: COM-010 saturation with security and task events; COM-012 extended (`source` claim, gate via dispatch, audit row); COM-029 facade-level flood (malformed commands rejected before the handler, cancel still accepted, audit bounded) | COMMUNICATION_TEST_PLAN; TD-012 | COM tests |
| WP-P07-09 | **G07 registry and security suite**: every G07 case ID mapped to its tests, or recorded NOT_RUN or BLOCKED with the gate or the owner action that unblocks it; a runner executes the mapped tests and writes the evidence report, including "unauthorized successful actions" | TEST_PLAN G07 row; §9; TD-012 | registry completeness test (no unmapped G07 ID); runner output |
| WP-P07-10 | **G07 evidence**: FULL on the exact candidate; security suite run; P07 mutation check; Fable code review; decision packet; kanban, handover and traceability | EVIDENCE_PROTOCOL | outputs; packet |

## Order
WP-01, then 02 (they share schema v17), then 03, then 04 and 05, then 06, then 07 and 08, then 09, then 10.

## Definition of done (G07 candidate)
- Every G07 case ID is in the registry with PASS from an actual test run on the candidate, or NOT_RUN or BLOCKED with a stated reason and the gate or owner action that unblocks it. Nothing skipped counts as a pass.
- "Unauthorized successful actions" is 0 in the security suite run.
- The existing FULL suite still passes: product, lab and specs.
- The schema migration v16→v17 is tested on a v16 database.
- The Fable 5.2 review has no open MAJOR finding.
- The G07 decision is the owner's. The AI team prepares the packet only.
