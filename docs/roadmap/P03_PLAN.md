# P03 — Secure walking skeleton: work packages

- **Phase:** P03, after G02 PASS (MAC-APP-012).
- **Branch:** `phase/P03-walking-skeleton`, from `2433c65`.
- **Data:** synthetic only.
- **Exit gate G03:** one real, bounded, synthetic brief→candidate task, verified by a protected oracle in a headless vertical slice.
  - **Suites** (TEST_PLAN_ALL_DIMENSIONS, G03 row):
    - ARCH-01/02; AI-01–07; EXEC-01; GIT-01;
    - COM-001–003, COM-012, COM-018, COM-019, COM-023;
    - BAT-01/02; QA-01;
    - SEC-07 (ADV-10/11); SEC-12 (ADV-04/16);
    - TRACE-01 frozen baseline (MAC-002).
  - **RTM rows:** AES-001, 004, 005, 008, 010, 012, 013, 015; MAC-002, 007, 016; SEC-07, SEC-12.
- **Binding constraints:**
  - G01 (MAC-APP-008) and G02 (MAC-APP-012);
  - supervised synthetic work only;
  - no unattended runs;
  - each live Codex batch needs explicit owner approval;
  - MTAC stops on the first provider 401;
  - acceptance tests must be **human-reviewed** (MAC-APP-006 D);
  - no merge to main, release or deployment.

This is a derived plan, not new scope. Contracts come from blueprint §4.1, §4.4, §7, §8 and §14, MT-CP v1.0 and `specs/v060`. Lab code is not promoted; it is re-designed and re-tested.

## Engineering decisions (ordinary, delegated)
- **Synchronous ports with an explicit cancellation token.** The blueprint's `async` signatures are marked illustrative. A synchronous facade keeps the headless CLI and the tests simple. The P10 Qt shell talks over IPC, so it never blocks on these calls. Revisit if a port needs concurrency inside one process.
- **No new runtime dependency.** MT-CP validation is hand-written and strict. `jsonschema` (dev profile only) is used in tests to cross-check against `specs/v060`.
- **Pure ports.** `mtac.ports` follows the same purity rules as the domain: no clock, filesystem or environment. Time and identity are passed in.

## Work packages
| WP | Requirement / test IDs | Depends on | Scope | Status |
|---|---|---|---|---|
| WP-P03-01 ports and contracts | AES-001/004/010; ARCH-02, COM-018 (part), AI-03 (part) | G02 | `mtac.ports`: command/query/result/event types, error classes, caller identity; `EnginePort` and its optional capability ports, `EngineDescriptor`, `ExecutionContext`, cancellation token, service and execution state machines; `ProviderPort`, descriptor, capability states (UNKNOWN is not SUPPORTED), request/event/result, usage status | **DONE** (docs/evidence/P03/WP01_EVIDENCE.md; status row was stale, corrected 2026-12-02) |
| WP-P03-02 MT-CP codec | AES-012/013; COM-002, COM-003 | WP-01 | length-prefixed UTF-8 JSON frames: duplicate keys, NaN, depth, oversize and partial frames rejected before the handler; version negotiation with no downgrade; topic registry, unknown topics fail closed | **DONE** (docs/evidence/P03/WP02_EVIDENCE.md) |
| WP-P03-03 core facade and dispatch | AES-001/013/015; COM-001, COM-012, COM-019, COM-023; SEC-12 (ADV-04/16) | WP-01, WP-02 | `ApplicationPort` facade; allowlisted topic handlers; authorization at the identity boundary; idempotency receipts with a payload digest; expected revision; only the governor may emit `gate.passed`; approvals bound to candidate/policy hash and expiry; engine registry with topological init, reverse shutdown and bounded timeouts | **DONE** (docs/evidence/P03/WP03_EVIDENCE.md) |
| WP-P03-04 trusted journal | AES-013/015 | WP-03 | SQLite WAL with `synchronous=FULL`, single writer; atomic state + event + receipt; ordered durable events with sequence and epoch; snapshot plus replay | **DONE** (docs/evidence/P03/WP04_EVIDENCE.md) |
| WP-P03-05 frozen run contract and protected SSOT | MAC-002 TRACE-01; SEC-07 (ADV-10/11) | WP-03, WP-04 | canonical frozen run contract and its hash; protected policy and acceptance manifests; edits by an agent to policy or tests are denied and detected | **DONE** (docs/evidence/P03/WP05_EVIDENCE.md) |
| WP-P03-06 headless CLI and wrappers | AES-008; BAT-01/02 | WP-03 | `mtac` CLI on the same facade; batch wrappers call the CLI only | **DONE** (docs/evidence/P03/WP06_EVIDENCE.md) |
| WP-P03-07 provider gateway | AES-010; AI-01–07 | WP-01 | fake provider (offline AI-01–06), Codex CLI `exec` adapter; stop on the first 401; no paid fallback; unknown usage stays UNKNOWN. **AI-07 live needs owner approval per batch** | **OFFLINE DONE** (docs/evidence/P03/WP07_EVIDENCE.md); AI-07 live NOT_RUN, awaiting owner-approved batch |
| WP-P03-08 Git candidate and execution boundary | MAC-007 EXEC-01; MAC-016 GIT-01 | WP-03 | separate clone per attempt (not a shared worktree), candidate branch, exact SHA/tree; Job Object process tree, environment allowlist, ADR-007 supervised isolation | **DONE** (docs/evidence/P03/WP08_EVIDENCE.md) |
| WP-P03-09 protected verification | AES-005 QA-01; SEC-07 | WP-05, WP-08 | frozen suite hash; the oracle and collector are outside the candidate's write reach; observed exit, counts and hashes are captured; a stdout claim is never accepted | **DONE** (docs/evidence/P03/WP09_EVIDENCE.md); AI-team reviewed and fixed; candidate code at verification time is not isolated (supervised synthetic only until ADR-007 option B, G07) |
| WP-P03-10 vertical slice and G03 packet | G03 | WP-01–09 | one real bounded synthetic brief→candidate→protected test via Codex (**live, owner-approved batch**); G03 decision packet | **DONE; G03 PASS with C-1..C-7 (MAC-APP-017)**: live L5-4 AI-07 PASS with owner Deny(R) (MAC-APP-016), live L6-1 PASSED 9/9 + owner approval + gate.passed (docs/evidence/P03/live/); packet docs/handover/G03_DECISION_PACKET.md, code candidate `71772d6` |

## Open items for the owner (decided when reached, not now)
1. **Human-reviewed acceptance tests (MAC-APP-006 D).** The WP-10 protected oracle must be reviewed by a person before the live run. At G02 the owner delegated content review to AI. G03 needs either a human reviewer or an explicit owner decision on how this constraint is met.
2. **Live Codex batches:** AI-07 and the WP-10 vertical slice. Each batch gets its own approval request, stating the number of runs and the scope.
3. **MT-CP version.** MT-CP v1.0 is the normative candidate; `specs/v060/envelope.schema.json` is a *proposed* 1.1. WP-02 implements 1.0 as approved and keeps the 1.1 draft as a compatibility test only, unless the owner approves 1.1.
