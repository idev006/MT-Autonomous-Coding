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
  - `config.*` topics and the security/QA collector (P07);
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

## Work packages
Each WP lists its SSOT source and its tests. Any design detail the documents do not fix is settled by a team decision (TD-xxx in `docs/governance/TEAM_DECISIONS.md`) before code.

| WP | Content | Source | Tests |
|---|---|---|---|
| WP-P06-00 | this plan; the revised design brief; team decisions TD-001..TD-004 | MAC-APP-030 | Fable review |
| WP-P06-01 | **Task runtime domain:** `TaskState` and its edges, identical to `state-machines.json` (with a spec-identity test); the runtime `TaskRecord` (revision, attempts used, last failure); `transition_task` with expected revision and lease checks; **DAG validation** for cycles, missing and duplicate dependencies, and dependencies on cancelled or quarantined tasks; **ready selection**, deterministic by plan order | §7; state machine `task`; DAG-01 | DAG-01 unit and property tests |
| WP-P06-02 | **Lease and fencing domain:** a lease is (task, run, holder, fence, expires_at). The fence grows strictly per task. An expired or superseded fence is refused on every transition and capture. **Failure taxonomy:** typed failure classes mapped to actions: bounded retry, stop, safe stop or quarantine | §7 failure taxonomy; MT-CP §4 "validate fenced lease" | unit tests; fence race tests |
| WP-P06-03 | **Persistence (schema v16):** the tables `task`, `task_dependency`, `attempt`, `lease`, `checkpoint` and `subscriber_offset`, following `persistence.sql`; StorePort methods in SQLite and the in-memory store; one migration transaction | §7 tables; `persistence.sql` | migration test; store parity tests (SQLite = memory) |
| WP-P06-04 | **Scheduler (core):**<br>- `run.materialize` loads the approved plan's tasks into runtime tasks;<br>- `Scheduler.step` selects an eligible task (approval, budget, lease and security checks), takes a fenced lease, drives the attempt through an engine port, and commits each state change, event and checkpoint atomically;<br>- bounded retry follows the taxonomy (3 attempts; identical failures stop);<br>- run completion and stop;<br>- the `run.cancel`, `run.pause` and `run.resume` commands from the MT-CP catalog;<br>- the durable events `task.started`, `task.blocked`, `task.accepted`, `run.completed` and `run.stopped` | §7; MT-CP §3 catalog; REC-01 | scheduler tests with a fake engine; REC-01 checkpoint test |
| WP-P06-05 | **Engine registry and `EngineHost` wiring:** `src/mtac/engines/registry.py` is a single list of factories. The **Engineering engine** is an `EnginePort` that wraps `AttemptRunner`; the scheduler reaches it only through `EngineHost`. An architecture test enforces `engine_forbidden` | blueprint §4.1; MT-CP §7; `engine-boundaries.json` | ARCH engine-import test; engine lifecycle tests |
| WP-P06-06 | **Durable stream subscription and replay (in process):**<br>- `communication/subscription.py` holds a client-side projection with a cursor (stream, epoch, seq), dedup, gap detection and repair by replay, an ACK of the last contiguous sequence, and a bounded queue that disconnects a laggard;<br>- per-subscriber offsets are stored in `subscriber_offset`;<br>- a snapshot plus head is read in one transaction;<br>- an unknown event version causes a resync, never a silent skip.<br>The transport stays in-process (P10 adds the pipe) | MT-CP §4–§5, §8 | COM-004, 005, 006, 009, 026, 027 (randomized interleavings) and 028 |
| WP-P06-07 | **Roles (ROLE-01):** each runtime role (ROLE_CONTRACTS: Discovery, Research, Planner/Architect, Developer, Reviewer) maps to its allowed operations and ports. An engine request carries one role, and the core refuses any operation outside it; no role changes its own permissions | ROLE_CONTRACTS; INT-09 | ROLE-01 tests |
| WP-P06-08 | **Multi-task proof:** a synthetic three-task DAG (A, then B and C) runs through the scheduler, the Engineering engine, a recorded-stream Codex double, Git candidates and the protected oracle. It covers one injected failure with a bounded retry and one quarantine path. Offline, on scratch roots | blueprint §10 G06 | G06 proof script; evidence file |
| WP-P06-09 | **G06 evidence:** FULL on the exact candidate, the mutation checks (existing ones plus a new scheduler and lease mutation set), a Fable 5.2 code review, the decision packet, and kanban, handover and traceability updates | EVIDENCE_PROTOCOL | FULL output; packet |

## Order
WP-01, then 02, then 03, then 04, then 05, then 07, then 08, then 09. WP-06 depends only on WP-03 (offsets), so it can run in parallel with WP-04 and 05.

## Definition of done (G06 candidate)
- All the listed G06 tests exist and pass in FULL on the exact candidate. Nothing skipped counts as a pass.
- The existing FULL suite still passes: product, lab and specs.
- `specs/v060/state-machines.json` and `persistence.sql` agree with the code, checked by tests.
- The multi-task proof evidence is recorded with the command, exit code and counts.
- The Fable 5.2 review has no open MAJOR finding.
- The G06 decision is the owner's. The AI team prepares the packet only.
