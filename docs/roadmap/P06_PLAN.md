# P06 plan: autonomous core (DAG, task state, leases, retry, journal replay)

- **Authority:**
  - MAC-APP-028 authorizes starting P06 (DAG, state, leases, retry, outbox and replay) on a new phase branch.
  - MAC-APP-030 is the owner's overnight mandate: plan, build, verify and evaluate without asking, with team decisions recorded first.
- **Branch:** `phase/P06-workflow`, from the G05A candidate line.
- **Scope source:**
  - WBS P06: "DAG/state/leases, retry, outbox/replay".
  - Blueprint §10 P06: "DAG, state, bounded retry, transactional journal/replay, event stream/resource management". Its gate is "G06 multi-task proof + COM replay tests".
  - Blueprint §7 and §14; MT-CP §3–§5 and §8.
  - `specs/v060/state-machines.json` and `persistence.sql`; `docs/testing/TEST_PLAN_ALL_DIMENSIONS.md` (the G06 row).
- **G06 test IDs:**
  - DAG-01 (MAC-006);
  - REC-01 (MAC-009);
  - ROLE-01 (INT-09);
  - COM-004, 005, 006, 009, 026, 027 and 028 (AES-016/018). The test-plan oracle is "replay equals oracle under randomized interleavings";
  - the multi-task proof.
- **Out of scope** (later phases; nothing here pulls them forward):
  - IPC transport, the core worker process and the Qt bridge (P10);
  - `config.*` topics and the Settings Center (P10 UI; authority rules P07) and the security/QA collector (P07);
  - crash recovery, backup and the watchdog (P08);
  - publishing (P09);
  - performance (P11);
  - live provider runs: every live batch needs the owner's approval (MAC-APP-028).
- **Mode:** offline only. Fake or recorded providers only, synthetic data, supervised.

## Carried constraints that shape P06
- **A-1..A-8 (G05A):** Codex is the only coding agent. Claude is PROPOSAL only, and no P06 step uses Claude: A-2 (structured output UNKNOWN) and S-2 make the proposal engines a proposal source only.
- **C-1 and C-3 (G03):** no live run on the product's default roots; candidate code is not isolated at verification.
- **The `unattended_runs` ceiling and ADR-007:** the scheduler runs a bounded, owner-started run in the foreground. There is no background daemon.
- **Blueprint §7:** at most 3 attempts per task, an 8 h deadline, one worker, no automatic quota retry, no paid fallback, and no auto-resume.

## Work packages (revision 2, after the Fable 5.2 plan review)
Each WP lists its SSOT source and its tests. The design details the documents do not fix are team decisions TD-003..TD-008 in `docs/governance/TEAM_DECISIONS.md`, accepted before code.

| WP | Content | Source | Tests |
|---|---|---|---|
| WP-P06-00 | this plan; design brief rev 2; TD-001..TD-008 | MAC-APP-030 | Fable review |
| WP-P06-01 | **Task runtime domain:** `TaskState` and its edges, identical to the spec; `TaskRecord`; `transition_task` with expected revision; DAG validation; ready selection | §7; state machine `task`; DAG-01; TD-003 | DAG-01 unit and property tests |
| WP-P06-02 | **Lease and fencing domain**, and the **failure taxonomy** with the backoff rule | §7; MT-CP §4; TD-003 items 6–7 | unit tests; fence race tests |
| WP-P06-03 | **Persistence (schema v16):** runtime `task`, `task_dependency`, `attempt`, `lease`, `checkpoint`, `subscriber_offset`; `run.stop_intent` and `pause_intent`; StorePort methods in SQLite and in memory | §7; TD-003 item 1 | the v15→v16 migration test (the P06 share of MIG-01, RTM AES-006); SQLite = memory parity |
| WP-P06-04 | **Events, snapshot, CONTROL ACK:** register `task.state_changed`, `run.paused`, `run.resumed`, `approval.required`, `subscription.ack` (CONTROL) and `run.cancel/pause/resume`; the `run.tasks` query; a facade CONTROL branch; task and attempt scope on events | MT-CP §2–§4; TD-004, TD-008 | topic schema tests; COM-012 authority on new topics |
| WP-P06-05 | **Engine section:** `EngineRequest.role` and `ExecutionContext.ports`; the role allowlists (ROLE-01); `engines/registry.py`; the Engineering engine (agent execution only); `EngineHost` wiring | §4.1; MT-CP §7; TD-005 | ARCH engine import rule; ROLE-01; engine lifecycle |
| WP-P06-06 | **Verifier lineage and per-task oracle** (changes to G03-evidenced code) | TD-006; ADR-008 | dedicated tests; new mutation cases |
| WP-P06-07 | **Scheduler:** materialize, step, fenced commits, outcome table, failure actions, backoff, review/approval stop, gate step, operator intents, run lifecycle, final full-suite check, checkpoints (REC-01) | §7; TD-003, TD-006, TD-007 | scheduler tests with a fake engine, fake capture and a fake verifier; REC-01 |
| WP-P06-08 | **Subscription and relay:** cursor, dedup, gap repair, ACK, resync on unknown version; bounded relay | MT-CP §4–§5, §8; TD-004 | COM-004, 005, 006, 009, 026, 027 (randomized interleavings) and 028, with a fault-injecting port double |
| WP-P06-09 | **Multi-task proof:** a synthetic three-task DAG through the real composition (recorded-stream Codex double, Git candidates, protected oracle), with harness approvals labelled as such. One injected failure with a bounded retry, plus one quarantine run. An **offline dry run on Windows, not live** | blueprint §10 G06 | proof script; evidence file |
| WP-P06-10 | **G06 evidence:** FULL on the exact candidate; mutation checks (existing ones plus lease, taxonomy, scheduler and verifier sets); Fable code review; decision packet; kanban, handover and traceability updates | EVIDENCE_PROTOCOL | FULL output; packet |

## Order
WP-01, then 02, then 03, then 04, then 05, then 06, then 07. WP-08 follows WP-04 and can run alongside WP-05 to 07. Then WP-09, then WP-10.

## Notes from the plan review
- **AES-006 (RTM: P06/G06 and P11/G11):** P06 covers the schema migration test. ARCH-02 provider swap and compatibility stay at G11, as the test plan says.
- **Settings:** `config.*` and the Settings Center are P10 UI work, with authority rules in P07 (TD-002).
- **No owner plan approval step:** MAC-APP-030 replaces the "owner approves the P06 plan" card. The G06 decision stays with the owner.

## Definition of done (G06 candidate)
- All the listed G06 tests exist and pass in FULL on the exact candidate. Nothing skipped counts as a pass.
- The existing FULL suite still passes: product, lab and specs.
- The state enums are identical to `specs/v060/state-machines.json` and `persistence.sql`, checked by tests. Schema deviations from the draft `persistence.sql` are as listed in TD-003.
- The multi-task proof evidence is recorded with the command, exit code and counts.
- The Fable 5.2 review has no open MAJOR finding.
- The G06 decision is the owner's. The AI team prepares the packet only.
