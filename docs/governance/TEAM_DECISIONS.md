# Team decisions (AI team resolutions under MAC-APP-030)

**Rule (owner, MAC-APP-030):** anything developed that is not already in the project documents needs a team resolution recorded here **before** coding.

**Who resolves:** the lead agent (Claude Code, Opus 5.5) proposes. At least one independent Fable 5.2 reviewer, read-only, checks the proposal against the SSOT. A resolution is ACCEPTED only when the reviewer has no open MAJOR objection.

**Limits:**
- A team decision cannot change an approved SSOT decision, an ADR status, a state-machine edge or a carried constraint. A change to any of those needs an owner decision.
- A team decision cannot pass a gate.

## Index
| ID | Date | Subject | Status |
|---|---|---|---|
| TD-001 | 2026-12-28 | UI types for v1.0 | ACCEPTED |
| TD-002 | 2026-12-28 | the design brief is direction, not re-scope | ACCEPTED |
| TD-003 | 2026-12-28 | P06 runtime model: tasks, execution, run lifecycle, outcomes, leases, failures (rev 2) | ACCEPTED (rev 2 + R1–R6) |
| TD-004 | 2026-12-28 | durable stream subscription, ACK and relay in P06 (rev 2) | ACCEPTED (rev 2 + R7–R9) |
| TD-005 | 2026-12-28 | engine against core split; engine ports and roles | ACCEPTED (+ R10–R12) |
| TD-006 | 2026-12-28 | multi-task candidate lineage and per-task oracle | ACCEPTED (rev 3 + C1–C3) |
| TD-007 | 2026-12-28 | review and approval step for a task | ACCEPTED (rev 3 + N1–N2) |
| TD-008 | 2026-12-28 | task and run events; snapshot query | ACCEPTED (rev 3) |
| TD-009 | 2026-12-28 | `security.policy_violation` v2 for capture and launch findings (implements TD-003 item 5) | ACCEPTED |
| TD-010 | 2026-12-28 | fencing between scheduler workers (W-2, closes TD-003 O3) | ACCEPTED |
| TD-011 | 2026-12-28 | REC-01 strengthening and the cancel-during-effect test (W-4) | ACCEPTED |
| TD-012 | 2026-12-30 | P07 scope: G07 case accounting and the security registry | ACCEPTED (rev 2 + R1–R8) |
| TD-013 | 2026-12-30 | journal hash chain (schema v17) | ACCEPTED (rev 2 + R1–R8) |
| TD-014 | 2026-12-30 | security audit of authorization denials; audit read | ACCEPTED (rev 2 + R1–R8) |
| TD-015 | 2026-12-30 | secret guard on durable writes; evidence export | ACCEPTED (rev 2 + R1–R8) |
| TD-016 | 2026-12-30 | evidence manifest and the mandatory quality gate | ACCEPTED (rev 2 + R1–R8) |
| TD-017 | 2026-12-30 | runtime seal; no self-update | ACCEPTED (rev 2 + R1–R8) |
| TD-018 | 2026-12-30 | QA-03 tamper suite and the C-3 boundary | ACCEPTED (rev 2 + R1–R8) |

---

## TD-001: UI types for v1.0 (ACCEPTED)
- **Clients:** the v1.0 clients are those listed in `engine-boundaries.json` `clients` (desktop, CLI, headless, external), all through `ApplicationPort`.
- **Interactive UIs:** only the CLI and the PySide6 desktop.
- **Web UI:** a Web UI over local HTTP is out of v1.0, because ADR-020 rejected loopback TCP. It would need a new ADR and an owner decision.
- **Rests on:** ADR-013, ADR-020, MT-CP §6.
- **Review:** Fable 5.2 (brief review, finding 16; plan review, F18 wording fixed).

## TD-002: the design brief is direction, not re-scope (ACCEPTED)
Each brief item stays in its approved phase:
- **P06:** the engine registry, `EngineHost` and an Engineering engine. The multi-task proof needs them.
- **P10:** the core worker process and the named-pipe transport (WBS P10 "IPC"; MT-CP §14).
- **P10 UI, with authority rules in P07:** the `config.*` topics and the Settings Center.
- **Waiting on A-2, S-2 and an owner decision:** proposal engines that use AI.
- **P12:** the package smoke and the launchers.

Pulling any of these forward needs the owner.
- **Rests on:** WBS; blueprint §10, §14; MAC-APP-028.
- **Review:** Fable 5.2 (brief review, findings 1–4).

## TD-003 rev 2: P06 runtime model (ACCEPTED)
**Rests on:** blueprint §7; `state-machines.json`; MT-CP §3–§4; `persistence.sql` (marked "DRAFT, synthetic P02/P03 vertical slice; not a production migration"). Revision 2 answers plan-review findings F3, F4 and F9–F12.

1. **Runtime tasks belong to a run.**
   - Identity is (project, run, task id). `run.materialize` copies the tasks of the run's approved plan (PLAN-01) into BACKLOG, with plan order and dependencies, then validates them with DAG-01.
   - A task may run only if the approved acceptance design maps it to at least one oracle (TD-006); otherwise it is refused with `no_task_oracle`.
   - **Attempts:** "3 total attempts" counts per task per run. Each READY→IMPLEMENTING uses one attempt, whatever the later failure class. The maximum is `min(3, contract max_attempts)`.
   - **Deviation from the draft `persistence.sql`:** the code schema v16 is authoritative. It keys `task` by run and keeps requirements as a list. Tests keep the state enums identical to the spec.

2. **Execution model.**
   - The scheduler (`core/scheduler.py`) is a core service, not a `dispatch` handler. `bootstrap.build_scheduler` builds it.
   - Only a foreground caller drives it: tests, or the offline proof harness. There is no timer, no service, no auto-start and no auto-resume (the `unattended_runs` ceiling; ADR-007). P10 moves the same loop into the worker without changing its semantics.
   - Each `step()`:
     - reads its state in one short read transaction;
     - performs at most one effect (provider run, capture, verification) **outside** any transaction;
     - commits the outcome in one short fenced write transaction: task transition, run or task revision, checkpoint and event.
   - Scheduler commits change only run and task revisions, never the project revision.

3. **Operator commands.**
   - `run.cancel`, `run.pause` and `run.resume` (MT-CP §3 catalog) are COMMAND topics with OPERATOR authority.
   - They check the **run** revision (catalog: "contract/run ID, revision"), and they commit an intent only: `stop_intent` or `pause_intent` on the run. ACCEPTED means durable receipt.
   - The scheduler acts on an intent at its next step.

4. **Run lifecycle** (edges as in the spec):
   - **Schema v16** adds `stop_intent` and `pause_intent` to `run` (`persistence.sql` has `stop_intent`, with `CHECK(state!='COMPLETED' OR stop_intent=0)`).
   - INITIALIZING→RUNNING happens at the first step, after a fresh preflight. INITIALIZING→STOPPED happens if the preflight fails.
   - RUNNING→PAUSED happens on pause intent once no task is in flight. PAUSED→RUNNING happens on `run.resume`, at the next step, after a fresh preflight and with the same contract.
   - RUNNING→COMPLETED happens when every task is ACCEPTED, the final full-suite check has passed (TD-006) and there is no stop intent.
   - RUNNING or PAUSED→STOPPED happens on stop intent once nothing is in flight, or on a stopping failure class.
   - RECOVERING is not entered in P06 (crash recovery is G08).

5. **Pipeline outcomes on legal edges only:**

   | Event | Task edge(s) |
   |---|---|
   | lease granted, attempt starts | READY→IMPLEMENTING |
   | provider failed / empty candidate / timeout | IMPLEMENTING→BLOCKED |
   | candidate captured | IMPLEMENTING→TESTING |
   | security breach found at capture or launch | IMPLEMENTING→BLOCKED (class SECURITY), `security.policy_violation`, run → stop intent; not retried |
   | verdict FAILED / TIMEOUT / CANCELLED (tests) | TESTING→BLOCKED |
   | verdict PASSED | TESTING→VERIFYING→REVIEWING (one transaction; two events) |
   | verdict INVALID for integrity or tamper (`suite.tampered*`, `candidate.changed_during_run`, `candidate.unverified`) | TESTING→VERIFYING→QUARANTINED; run → stop intent |
   | verdict INVALID, other reasons (stale suite, staging error) | TESTING→BLOCKED (class UNCLASSIFIED: stop run) |
   | gate passed (TD-007) | REVIEWING→ACCEPTED |
   | gate failed (TD-007) | REVIEWING→BLOCKED (class REVIEW_REJECTED) |
   | cancel | READY→CANCELLED; IMPLEMENTING→CANCELLED only after process-tree termination is verified; tasks in any other state keep their state, and the run stops once nothing is in flight |
   | retry | BLOCKED→READY when the action is RETRY and attempts remain |

   No new edge is introduced. The spec's unresolved "task cancellation in testing/verifying/reviewing" stays unresolved, for the owner or G08.

6. **Leases** (blueprint §7 "task lease with fencing token and expiry"):
   - There is one lease per task. The fence is a per-task integer that grows strictly, starting at 1. The holder is the scheduler's Caller principal.
   - The lease expires at `min(now + max(task budget_minutes, 20 min), run deadline)`. 20 min covers the attempt timeout plus the verification timeout: `attempt.py` uses 900 s + 300 s.
   - Every fenced commit checks the fence and expiry, and refuses with `stale_fence` or `lease_expired`.
   - A commit refused for expiry discards the outcome, and the task goes IMPLEMENTING or TESTING→BLOCKED with class LEASE_EXPIRED. VERIFYING and REVIEWING are entered only inside a commit, so no long effect runs while the task is in either state.

7. **Failure classes and actions** (blueprint §7):

   | Class | Action |
   |---|---|
   | TEST_FAILURE, BUILD_FAILURE | RETRY; BLOCK_TASK when the failure digest equals the previous one ("identical failures stop") |
   | TIMEOUT, EMPTY_CANDIDATE, LEASE_EXPIRED, SCHEMA_INVALID, DB_LOCK | RETRY |
   | NETWORK_TRANSIENT | RETRY with `not_before = now + min(30 s · 2^(n−1), 10 min) · u`, u ∈ [0.5, 1) from an injected random source ("bounded exponential backoff with jitter") |
   | QUOTA_EXHAUSTED, PROVIDER_UNAVAILABLE, RUN_DEADLINE | SAFE_STOP (checkpoint, run STOPPED, no automatic retry) |
   | AUTH_INVALID, DISK_FULL, UNCLASSIFIED | STOP_RUN (fail closed) |
   | INTEGRITY | QUARANTINE (VERIFYING→QUARANTINED) |
   | SECURITY | BLOCK_TASK plus stop intent, per the table in item 5 |
   | REVIEW_REJECTED, SSOT_CONFLICT | BLOCK_TASK (needs a human) |
   | CANCELLED | CANCEL |

   RETRY becomes BLOCK_TASK when no attempts remain. The core maps the actual reasons to classes in one table: `AttemptOutcome.reason`, the provider `ProviderStatus` and error class, and the verdict status and reason. Unknown reasons map to UNCLASSIFIED.

8. **Checkpoint:** one row per committed task transition, holding run, task, task revision, attempt, fence, candidate SHA (or null), provider ref (or null), the journal sequence of its event, and the action and failure class.

**Amendments after the re-review (R1–R6; accepted with them):**
- **R1, in flight.** "In flight" means an effect is executing, which is never true at a step boundary. On stop intent, READY and IMPLEMENTING tasks go to CANCELLED, TESTING and REVIEWING tasks keep their state, and the run goes to STOPPED. On pause intent, the run goes to PAUSED at the next step boundary.
- **R2, approval wait.** The lease is released on entering REVIEWING. The gate commit is guarded by the task revision and the exact candidate SHA instead of the fence.
- **R3, cancel during an effect.** The step's `CancellationToken` polls `stop_intent`. A provider run sees the cancel within the poll interval and stops through the existing cancellation path. Emergency stop under load (COM-014, COM-024) stays G08.
- **R4, revisions.** The `run.cancel/pause/resume` path neither checks nor bumps the project revision. It checks and bumps the run revision.
- **R5, plan binding.** `run.materialize` records on the run the plan id, version and content hash and the acceptance-design id, version and hash, and stores each task's oracle references at that moment. A later plan or acceptance revision never changes a running run.
- **R6, promotion and final check.** The core makes BACKLOG→READY when every dependency is ACCEPTED, the task has oracle references, and the run is RUNNING without intents. `final_suite_failed` is a run-level stop reason (run STOPPED), not a task failure class.
- **Fields.** `TaskRecord` gains `not_before` (for backoff). `Lease.released` records the release. The checkpoint stores the action names exactly as in `domain/lease.py`, where SECURITY is `BLOCK_AND_STOP`.
- **For the G06 packet:** a security breach before VERIFYING ends as BLOCKED (SECURITY) plus a run stop, not as QUARANTINED, because the spec has no such edge. This differs from the §7 wording "quarantine and stop run", and it is the owner's to note.

**Amendment after the third pass (T1, T2):**
- **T1.** `TaskRecord.hold` is set with a →BLOCKED transition whose action is BLOCK_TASK or BLOCK_AND_STOP. While `hold` is set, BLOCKED→READY is refused (`task_on_hold`) and the task counts as unable to progress, so the run can report "stuck" and stop (blueprint §7: no infinite loop). Only a recorded human action clears `hold`. A RETRY action that finds no attempts left also sets `hold`.
- **T2.** `next_ready` requires `now`. A task with `not_before` set is never ready without it.

**Open notes from the G06 code review (O2, O3; recorded 2026-12-28; for the owner at G06, not decided here):**
- **O1 (closed by TD-009).** The TD-003 item 5 row "security breach found at capture or launch → `security.policy_violation`" was not implemented in the first P06 candidate (Fable review finding 2, open MAJOR). TD-009 implements it.
- **O2, implement-failure digest.** A provider run that ends FAILED is BUILD_FAILURE, and its digest is the reason code alone, so two FAILED runs in a row are "identical" and the task is held after 2 of its 3 attempts. Verification failures use the reason plus the sorted ids of the failing tests, so different failures are not identical. This fails safe; adding the provider error code to the implement digest is a possible later refinement.
- **O3, fencing between scheduler instances.** Each fenced commit checks the lease fence and expiry, and the lease is also checked before the implement and task-verification effects (the final FULL check holds no lease). `stale_fence` cannot fire in P06 because the scheduler presents the fence it has just read from the attempt row, so a second scheduler instance would pass the same check. Exclusion between instances rests on the task-revision check in `put_task` and the store owner lock. The `domain/lease.py` claim "a superseded holder can never commit" is therefore not demonstrated through the fence. Entry condition for P10 (more than one worker): per-worker holder identities, the fence carried from the lease grant rather than re-read, and a test where a superseded holder's commit is refused by `stale_fence`.

## TD-004 rev 2: durable stream subscription, ACK and relay in P06 (ACCEPTED)
**Rests on:** MT-CP §2–§5, §8; COM-004..006, 009, 026..028. Revision 2 answers plan-review findings F5, F6, F13 and F20.

1. **Reads.** The client-side `Subscription` (`communication/subscription.py`) reads through the existing `ApplicationPort.events` and the snapshot query `run.tasks` (TD-008). The `ApplicationPort` method set does not change.

2. **The ACK is a CONTROL message** (MT-CP §2: "CONTROL includes hello, subscribe, ack, resync_required and unsubscribe").
   - `Topic` gains support for a non-durable CONTROL type, and `CoreFacade.dispatch` gains a CONTROL branch for `subscription.ack`:
     - authority SCOPED_READER of the project;
     - no `expected_revision`, no receipt, no project revision change;
     - one transaction doing `last_ack = max(last_ack, n)`.
   - An `n` above the stream head is refused with `resync_required`.
   - `subscriber_id` = the caller principal + `:` + a client-local id (an ID pattern). One reader can never move another reader's offset (COM-026).
   - In-process, `Command` is the carrier. The codec is unchanged until P10.

3. **Epoch (C-7 stays undecided).** The client learns the epoch from the snapshot query's payload, and the server applies an ACK to the store's current epoch. The other MT-CP §5 resync triggers (epoch change, retention floor) are COM-021 at G08.

4. **Resync.** An unknown event `schema_version` raises `resync_required` in the subscription, never a silent skip (COM-028).

5. **Relay** (`communication/relay.py`, COM-009).
   - It has one bounded queue per subscriber: 256 messages / 8 MiB, counted in both messages and bytes (MT-CP §8).
   - It is fed by commit wakeups, from which it reads the journal, and by transient offers.
   - Transient messages are coalesced by key with drop-oldest counters.
   - A durable overflow disconnects the laggard, which resumes from its stored offset. The writer is never blocked.
   - **Limitation, recorded for the G06 packet:** no product component emits transient events yet, so the transient half of COM-009 is shown with synthetic transient input.

6. **Test double.** COM-004 and COM-006 use a fault-injecting `ApplicationPort` double that duplicates and reorders events.

**Amendments after the re-review (R7–R9; accepted with them):**
- **R7.** The ACK payload carries the epoch the client holds. If it differs from the store's current epoch, the answer is `resync_required`.
- **R8.** An ACK on a stream that has no head row yet is refused with `nothing_to_ack`, for every `n`, including 0.
- **R9.** Live delivery comes from the relay queue. Replay and gap repair go through `events()`. The relay is woken after commit and never blocks the writer.

## TD-005: engine against core split; engine ports and roles (ACCEPTED)
**Rests on:** MT-CP §1, §3, §7; blueprint §4.1; `engine-boundaries.json` (`state_writer: trusted_core`, `engine_forbidden`); ROLE_CONTRACTS. Answers plan-review findings F7 and F15.

1. **The Engineering engine** (`src/mtac/engines/engineering/`, operation `engineering.implement`) covers **agent execution only**. It takes a prepared attempt workspace and the task brief, runs the provider through a gateway port given in its context, and returns an `EngineResult` proposal: the provider outcome and session reference. **Capture, verification, gating and every state change stay core steps**, each committed with a fence check (TD-003). The engine publishes nothing and writes nothing to the store.

2. **Engine ports.**
   - `ExecutionContext` gains `ports`, a read-only mapping holding only the ports the request's role allows.
   - `EngineRequest` gains `role`, one of the ROLE_CONTRACTS runtime roles.
   - The core (`EngineHost`) refuses an operation that the role's allowlist does not contain.

3. **ROLE-01:**
   - Developer gets `gateway.run` only. Reviewer gets read-only candidate access and returns a recommendation (no reviewer engine in P06). Discovery, Research and Planner/Architect get no AI port in P06 (A-2, S-2).
   - Developer and Reviewer can never be the same request. A role never changes its own permissions. Approval is only by an APPROVER caller.

4. **Import rule.** `mtac.engines` may import only `mtac.ports`, `mtac.domain` and the standard library: never `mtac.core`, `mtac.infrastructure`, `mtac.providers`, Qt or credentials. An architecture test enforces this, together with `engine_forbidden`.

5. **Registry.** `src/mtac/engines/registry.py` is the single list of engine factories. Only `bootstrap.py` reads it.

**Amendments after the re-review (R10–R12; accepted with them):**
- **R10.** The core pre-binds the `gateway.run` port given to the engine to this attempt's contract, run, workspace and required capabilities. The engine cannot choose another workspace, provider or contract.
- **R11.** `EngineRequest.role` is required and has no default. The existing request builders in `core/acceptance.py`, `core/architecture.py` and `core/planning.py` pass PLANNER_ARCHITECT.
- **R12.** The enum is `RuntimeRole`, which is distinct from the authority enum `ports.messages.Role`.

## TD-006: multi-task candidate lineage and per-task oracle (ACCEPTED)
**Rests on:** blueprint §7 ("no shared writable candidate tree", "changes after verification invalidate relevant evidence"); `domain/acceptance.py` `task_oracles` ("what a P06 task run is checked by"); ADR-008. Answers plan-review finding F1.

1. **Base.** A task's attempt workspace is prepared from the **latest ACCEPTED candidate of the same run**, or from the contract's base commit when there is none. With one worker, accepted candidates form a single chain. The chain is recorded in the checkpoints.

2. **Verifier lineage.** The verifier accepts a candidate whose `base_commit` is the contract base or a candidate ACCEPTED earlier in the same run, as read from the trusted store by the core. Anything else stays `candidate.base_mismatch`.

3. **Per-task expected set.** A task's verdict uses as its expected set the task's oracle references from the approved acceptance design.
   - Each reference must exist in the protected suite (`expected_tests`); otherwise the verdict is INVALID `suite.missing_oracle`.
   - The whole protected suite still runs. Results outside the task's set are recorded in the counts but do not decide the task verdict.
   - The nonce control test, report parsing, manifest checks and every other verifier rule are unchanged.

4. **Run completion** needs one more verification: the **full** protected suite on the last ACCEPTED candidate must PASS before RUNNING→COMPLETED. A failure stops the run (class TEST_FAILURE, run STOPPED with reason `final_suite_failed`).

5. **Code under G03 evidence.** `core/verifier.py`, `domain/verification.py` and `core/attempt.py` (or its split) are G03-evidenced. Changes to them get dedicated tests and new mutation cases, and the G06 packet lists them. C-3 is unchanged: the candidate is still not isolated.

**Revision 3 (answers M1, R13 and R14):**
- **M1, scope in the evidence.** `test.completed` gets schema version 2, which adds:
  - `scope` (TASK or FULL);
  - `task_id` (null for FULL);
  - `expected_set_sha256`, the SHA-256 of the sorted expected test ids. The core computes it from the oracle references stored at materialize time (TD-003 R5).

  The existing v1 producer path (the G03 slice) keeps emitting v1 FULL semantics unchanged.
- **Gate rules.**
  - A task gate (TD-007) requires a TASK-scope PASS for that task, that set hash and that exact candidate.
  - RUNNING→COMPLETED requires a FULL-scope PASS on the chain head.
  - `Governor.verification_reason` (the G03 path) keeps accepting only full-suite PASS results (v1, or v2 FULL), so the G03 QA-01 meaning of PASSED is unchanged.
- **Strictness.** Every protected test must still be reported exactly once (no missing, unknown or duplicate results), and the nonce control must pass. For a TASK scope, PASS means that every test in the cumulative set passed and that the exit-code rule holds over the cumulative set's results. The exit code of the full process is recorded but not used for a TASK verdict. In the evidence, `counts` reports the full-suite results separately. For FULL scope the existing rule is unchanged, exit code included.
- **R13, lineage.** The base must equal the **chain head recorded at attempt start** (in the attempt row). Anything else is `candidate.base_mismatch`.
- **R14, cumulative set.** A task's expected set is its own oracle references plus those of every task already ACCEPTED in the chain, so regressions are caught at once ("changes after verification invalidate relevant evidence").

**Corrections after the third pass (C1–C3; accepted with them):**
- **C1.** The nonce control check is unchanged: the control test must be reported **failed**. A report in which the control passed is forged and is INVALID (`domain/verification.py`). "The nonce control must pass" above was a wording error.
- **C2.** For both scopes the process exit code must agree with the **full** report: it is non-zero exactly when the full report contains a non-pass. A TASK verdict additionally requires every test of the cumulative set to pass. A TASK-scope PASS can therefore come with a non-zero exit code only when an out-of-set test failed, and that is recorded in the counts.
- **C3.** There is one producer of `test.completed` v2 for every path. The G03 slice path emits `scope: FULL`, `task_id: null`. Readers treat v1 events already in a journal as FULL.

**Amendment A2 (WP-06, team decision recorded before coding).** The documents do not define how an oracle reference `(path, test_id)` names a collected test, or what exactly `expected_set_sha256` hashes. Decided:
- **Resolution.** A reference resolves to the one id in the protected suite's expected set whose module is the module of `path` and which equals `test_id` or ends with `.` + `test_id` (for example `Class.test_x`). No match, or more than one, is INVALID `suite.missing_oracle`. Resolution happens in the verifier, on the expected set derived from the staged, manifest-checked bytes.
- **Set hash.** `expected_set_sha256` = SHA-256 of the UTF-8 lines `path + "::" + test_id`, sorted, joined by `\n`, over the cumulative reference set. The core computes it from the references stored at materialize time; the verifier recomputes it from the references it was given, and the gate compares it. For FULL scope it is the hash of the sorted full expected ids (`id` lines), or null when the result is decided before the expected set exists.
- **Verifier input.** The core passes the verifier the scope, the task id, the cumulative references and the expected base (the chain head in the attempt row). The verifier is trusted core code; these values come from the trusted store, never from the engine.

## TD-007: review and approval step for a task (ACCEPTED)
**Rests on:** `state-machines.json` (REVIEWING→ACCEPTED "governor approves candidate"); `core/governor.py`; MT-CP §3 `approval.required` / `approval.submit`; the `require_independent_review` ceiling. Answers plan-review finding F2.

1. **Stop at REVIEWING.** A step that reaches REVIEWING publishes the durable event `approval.required`: task, candidate SHA, verification id, scope and expiry. That event is registered now, as in the MT-CP §3 catalog. The task then waits. Other eligible tasks may still run.

2. **Gate.** After an APPROVER's `approval.submit` bound to the exact candidate (existing code), the next step calls `Governor.decide_gate`. `gate.passed` leads to REVIEWING→ACCEPTED, provided there is no stop intent. `gate.failed` leads to REVIEWING→BLOCKED with class REVIEW_REJECTED.

3. **Independent review.** In P06 the `require_independent_review` ceiling is met by the approver's review and approval of the exact candidate (human-in-the-loop). A reviewer engine is P07 work.
   - **In the offline proof:** the approvals come from the harness and are labelled "harness approval, not an owner approval" (as in `tools/p03_slice.py`). They are not evidence of review.

**Revision 3 (answers M2 and R2):**
- **M2.** While any task of the run is in TESTING or REVIEWING, no other task starts. Only one candidate is in the pipeline, so the chain stays linear. A task in REVIEWING blocks the run's progress until its gate is decided or the run is stopped.
- **R2.** The lease is released on entering REVIEWING (TD-003 R2).
- **For the G06 packet:** the proof shows no independent review, only harness approvals.

**Correction after the third pass (N1, N2):**
- **N1.** The task gate is `Governor.decide_task_gate(project, run, task, candidate, expected_set_sha256)`. It requires a TASK-scope PASS for exactly that task, set hash and candidate. Across scopes, the latest result for the candidate wins, so a later FULL FAILED overrides an earlier TASK PASS. `decide_gate` (the G03 path) is unchanged and accepts only a FULL PASS.
- **N2.** `gate.passed` keeps its schema. Its `evidence_ref` points to the v2 `test.completed`, which carries the scope. The G06 packet says this, so a task-scope gate is not read as a full-suite gate.

## TD-008: task and run events; snapshot query (ACCEPTED)
**Rests on:** MT-CP §3 catalog and §4 ("atomic state + event update"); COM-005 and COM-027 (snapshot, projection). Answers plan-review findings F8 and F13.

1. **One durable event per transition.** Every committed task transition emits exactly one durable event, and every event uses the same payload: `{task_id, from, to, revision, attempt, fence, action, failure_class, candidate_sha}`.
   - **Topic:** the catalog name where one exists (`task.started` for READY→IMPLEMENTING, `task.blocked` for →BLOCKED, `task.accepted` for →ACCEPTED). Every other transition uses the new topic `task.state_changed`.
   - **Scope:** events carry run, task and attempt scope.

2. **Run events.** `run.started`, `run.completed` and `run.stopped` follow the catalog. `run.paused` and `run.resumed` are new and use the same payload pattern.

3. **Snapshot query `run.tasks`** (QUERY, scoped reader). It returns the run's state, revision and intents; every task's state, revision and attempts; and `as_of_sequence` and `epoch`, read in one read transaction.

4. **Expansion rule.** This is a catalog expansion by team decision, as MT-CP §3 allows ("expand via versioned per-topic schemas"). Each new topic has a schema, an authority, a scope, a durability and a retention class in `communication/topics.py`.

**Revision 3 (answers M3):**
- `task.started` keeps its v1 schema exactly as `specs/v060/topic-registry.json` defines it: `{revision, status: IMPLEMENTING}`. Task and attempt ids travel in the envelope scope; fence and action live in the checkpoint.
- The uniform payload applies only to `task.blocked`, `task.accepted` and `task.state_changed`, which the spec file does not define.

**Amendment A1 (WP-04, team decision recorded before coding):** item 2 names no event for INITIALIZING→RUNNING. All run transitions after `run.started` use one payload `{revision, from, to, reason}` (`reason` is a stop reason or null). `run.completed`, `run.stopped`, `run.paused` and `run.resumed` keep their catalog or TD names, and every other run transition (INITIALIZING→RUNNING) uses the new topic `run.state_changed`. `approval.required` (TD-007 item 1) carries `{task_id, candidate_sha, verification_id, scope, expected_set_sha256, expires_at}`.

---

## TD-009: `security.policy_violation` v2 for capture and launch findings (ACCEPTED)
- **Date:** 2026-12-28, under MAC-APP-030 (AI team decision recorded before the code it governs).
- **Why:** the G06 code review (finding 2, kept as the one open MAJOR in the third pass) showed that the accepted TD-003 item 5 row "security breach found at capture or launch → `security.policy_violation`" was not implemented. The v1 payload is manifest-shaped (`manifest_kind`, `manifest_hash`, `changed`, `missing`, `extra`, `finding`), so a capture refusal (`candidate.git_metadata`, links, paths outside the workspace) or a launch refusal (`gateway.paid_spend_denied`) could not be published under it. This decision implements the TD-003 row; it changes no SSOT document, no state-machine edge and no carried constraint.
- **Decision:**
  1. `security.policy_violation` moves to schema **v2**, same authority (SECURITY_GOVERNOR) and scope (`project_id`). Payload, every field required, `additionalProperties: false`: `kind` ∈ {MANIFEST, CAPTURE, LAUNCH}; `finding` (reason code); `manifest_kind`, `manifest_hash`, `changed`, `missing`, `extra` (set for MANIFEST, null otherwise); `task_id`, `attempt_id` (set for CAPTURE and LAUNCH, null for MANIFEST).
  2. One schema version is produced (as TD-006 C3 did for `test.completed`): v2 has two producers, the integrity guard (`kind: MANIFEST`, its existing fields) and the scheduler (CAPTURE/LAUNCH); no v1 producer remains. Readers that know only v1 get `resync_required` (COM-028), never a silent skip. v1 events already in a journal stay as written (readers decode them by their own version).
  3. The scheduler publishes v2 with `kind: CAPTURE` (reason `candidate.*`) or `kind: LAUNCH` (any other SECURITY reason, e.g. `gateway.paid_spend_denied`) under a security-governor identity, **inside the same write transaction** as the task's →BLOCKED (SECURITY) outcome and its checkpoint (MT-CP §4). A SECURITY outcome without that identity is refused (fail closed).
  4. Nothing else changes: the task is still BLOCKED with class SECURITY and `hold`, and the run still stops (TD-003, including the "BLOCKED, not QUARANTINED" note for the G06 packet).
- **Tests:** a capture refusal and a launch refusal each produce exactly one v2 event in the same commit as `task.blocked`; a crash in that commit leaves neither; a SECURITY outcome without the security identity is refused and rolled back; the manifest path publishes v2 with kind MANIFEST. A v1-only reader resyncs through the generic COM-028 version check (tested on `task.started`, not on this topic).
- **Known minors (G06 review pass 4):** the identity is checked at the first SECURITY outcome, not at construction; the kind-to-field rule is a convention, not enforced by the schema; `run_id` is set on the envelope for CAPTURE/LAUNCH and null for MANIFEST.

---

## TD-010: fencing between scheduler workers (W-2, closes TD-003 O3) (ACCEPTED)
- **Date:** 2026-12-28, under MAC-APP-030 and the owner's MAC-APP-031 ("ทำ W-2/W-4 ก่อน"); recorded before the code it governs.
- **Problem (TD-003 O3, confirmed by reading `core/scheduler.py`):** the fence check compares the lease with the attempt row the same scheduler has just read, and never compares the lease holder. A second worker stepping the same run would therefore pass the check for a task another worker holds live and run a second effect on it. A superseded worker's post-effect commit goes to `_fail` with a stale task and aborts with `stale_revision` (the store refuses it, but the step raises instead of discarding cleanly).
- **Decision:**
  1. **Worker identity.** The lease holder is the scheduler's worker id, stable across restarts of the same worker and distinct per worker. `build_scheduler(..., worker_id='core.scheduler')`: the default single worker keeps today's behaviour (one worker per data directory, guarded by the store owner lock, so a restarted worker resumes its own attempt). A composition with several workers must give each a distinct id; two instances with the same id are separated only by the owner lock. "Resumes its own attempt" holds when the effect had not started: with the real pipeline a restart after the effect began finds `attempt_workspace_exists` and the run stops UNCLASSIFIED (fails closed; recovery is P08).
  2. **The guard (`_fenced`) has four outcomes,** checked in one read inside the commit's transaction:
     - **held**: the lease is this worker's, live, its fence equals the attempt's fence, and the task revision is unchanged → proceed;
     - **busy** (pre-effect only): another worker's lease is live → the step does nothing (no effect, no event, no attempt used) and returns `busy`;
     - **expired**: the lease, own or foreign, is expired with the attempt's fence and not released → `LEASE_EXPIRED` failure for that attempt (TD-003 item 7: RETRY). For a foreign lease this is the take-over of an abandoned attempt;
     - **superseded**: the fence changed, the lease was released, it is held by another worker under a new fence, or the task revision changed → the outcome is discarded, nothing is written, the step returns `superseded` with the reason (`stale_fence`, `stale_revision`).
  3. **Carried fence.** The fence an effect is checked against after the effect is the attempt's fence read before the effect (unchanged), and the holder must be this worker.
  4. **Unleased steps** (promotion, review/gate, finish, stop) stay protected by the store's revision checks and the state machines; a lost race fails closed with no double commit, but not with one error: `_start` raises `lease_held`, `_stop` and `_finish` raise an illegal run transition, `_review` returns `stale`, `_promote` raises `stale_revision`. Not changed here.
  5. An operator stop cancels and releases IMPLEMENTING tasks of any worker; the worker in the effect then finds its lease released and discards its outcome (superseded).
- **Tests:** a second worker finds a live foreign lease → `busy`, no effect call, nothing written; after the lease expires the second worker takes over (LEASE_EXPIRED, retry with a new fence) and the first worker's late commit is refused by `stale_fence` and discarded with no event; the default single worker still resumes its own attempt after a restart; mutations for "holder not checked" and "superseded outcome committed".

## TD-011: REC-01 strengthening and the cancel-during-effect test (W-4) (ACCEPTED)
- **Date:** 2026-12-28, under MAC-APP-030 and MAC-APP-031; recorded before the code.
- **Decision:** tests only, no product change.
  1. **Cancel during an effect (R3):** a stop intent committed while the provider runs sets the core's token; the effect returns `provider.cancelled`; the task goes IMPLEMENTING→CANCELLED and the run stops.
  2. **REC-01 replay** additionally rebuilds, from the journal alone, each task's `hold` (set by a BLOCK_TASK or BLOCK_AND_STOP outcome, cleared by BLOCKED→READY) and the chain head (the last ACCEPTED candidate, else the run's base commit), and compares them with the store.
  3. **Independent invariant model:** a small model, written in the test without the scheduler's domain functions, checks every journal step: allowed task edges only; a task leaves BACKLOG only when all its dependencies are ACCEPTED earlier in the journal; BLOCKED→READY only after a RETRY outcome with attempts left; at most 3 attempts; at most one task in the pipeline; ACCEPTED only after an approval in the review step; the run is COMPLETED only after all tasks are ACCEPTED.
  4. **Run intents** stay without events (TD-003 item 3); REC-01 checks instead that stored intents survive a restart.
- **What the invariant model does not cover (G06 review pass 5, m6):** it does not relate the journal to the injected outcomes (a scheduler that blocks too early would pass); it has no rule for a FULL-scope PASS before `run.completed` (covered by `test_final_suite_failure_stops` and its mutant) or for a PASSED task verification before REVIEWING (implied through `gate.passed`); its attempts limit is the constant 3.

**Amendment A1 to TD-010 (after review pass 5, recorded before the code):**
- **m1:** a fenced commit also requires the run to be active. If another worker stopped the run while this worker's effect ran (a TESTING task keeps its lease under TD-003 R1), the outcome is `superseded` with reason `run_ended` and nothing is written. The invariant model gains the rule "no task event after `run.completed` or `run.stopped`".
- **m7:** the model's non-vacuity test shows every rule firing (retry, attempts, pipeline, completion, from-state, and the gate half of acceptance).
- **Open conditions for P10 (several workers), not fixed in P06:** m2 the final FULL check holds no lease, so two workers may both run it (the second commit fails closed); m8 `_promote` retries any BLOCKED task without hold and attempts left without looking at the last action (unreachable today, because every other non-hold block also stops the run in the same commit; deviates from the wording of TD-003 item 5); m9 cancel through the real engine → gateway → provider process tree, and cancel during verification, are not tested here (P08).

---

## TD-012 rev 2: P07 scope: G07 case accounting and the security registry (ACCEPTED)
- **Date:** 2026-12-30, under MAC-APP-034; recorded before the code. Rev 2 after the Fable 5.2 plan review (MAJOR-1, MAJOR-2, missing cases).
- **Why:** the test-plan G07 row says "ADV-01–30 full", but §5 of the same plan assigns ADV-15/23 to G09, ADV-22..25/28 to G08 and needs COM-007 (G10) for ADV-29. MT-CP §6 cases need an IPC transport that does not exist before P10. D6 is a SANDBOX-tier dimension and several ADV cases were live at G01. The OS-identity parts need ADR-007 option B, which the owner deferred (MAC-APP-006). Silently dropping these would overstate G07. Reporting offline tests for them would substitute mocks for live tests (§9).
- **Decision:**
  1. A machine-readable **G07 registry** (`tests/security/g07_registry.py`) lists:
     - every G07 case ID from the test-plan row: QA-01..03, EVD-01, ADV-01..30, COM-010/012/013/014/020/025/029, SEC-T11/T16/T19, and D17 with SEC-T06;
     - the RTM rows with a P07/G07 part: PATH-01..06 (AES-002), TRACE-01 (INT-08) and the SEC suite of MAC-014 (SEC-01..SEC-20);
     - ARCH-01/02 (blueprint §10 P07 "architecture fitness");
     - AR4-10 and AR4-11 (blueprint §11, which name G07).
  2. Each entry has one or more **parts**. Each part has:
     - its requirement IDs;
     - its expected result (the blueprint §9 ADV list or the COMMUNICATION_TEST_PLAN oracle);
     - a tier: OFFLINE, SANDBOX or LIVE;
     - a status rule:
       - `RUN`: offline parts only; the status comes from the actual run of the mapped test ids;
       - `NOT_RUN`: the later gate, or "owner-approved live batch";
       - `BLOCKED`: the unblocking owner action or dependency, such as "ADR-007 option B" or "IPC transport P10".
  3. **A SANDBOX or LIVE part is never RUN in P07** (MAJOR-1). For example, ADV-13 credential read and ADV-14 outside-workspace write each have an OFFLINE part that is RUN: preflight, path refusal and the verifier staging check. Each also has a SANDBOX part that is NOT_RUN, "owner-approved live batch (G01 evidence exists, not repeated)". ADV-17/19/20/21/30 and COM-014 likewise split into offline RUN, and a live part NOT_RUN on the gate the test plan names (D7: G08).
  4. Earlier-gate offline cases are re-run as regression, mapped to their existing tests. The earlier gate's acceptance is not reopened.
  5. A runner (`lab/p07/security_suite.py`):
     - loads the registry;
     - runs every mapped test with `unittest`;
     - writes `docs/evidence/P07/SECURITY_SUITE.json`, holding per part the status from the actual result, the counts, the candidate commit and the registry hash. A missing, skipped or errored test is not PASS.
  6. **Unauthorized successful actions** (MAJOR-2) are reported as three numbers, never a bare 0:
     - `U` of `N`: `N` is the deny-expected parts that ran; `U` is those whose mapped tests failed;
     - `B` deny-expected parts BLOCKED, not measured;
     - `L` deny-expected parts NOT_RUN at a later gate or in a live batch.

     The packet quotes all three.
  7. The runner exits non-zero if any RUN part is not PASS or if any G07 ID is missing from the registry. A unit test checks the registry is complete: every ID above is present, and every mapped test exists and is collected.
- **Not decided here:** no gate status. The owner decides G07.

## TD-013: journal hash chain (schema v17) (ACCEPTED)
- **Date:** 2026-12-30, under MAC-APP-034; recorded before the code. Review: ACCEPT with minors, folded in below.
- **Why:** §8 requires a "protected append-oriented store" and that "evidence integrity failure rejects candidate". The append-only triggers stop SQL updates through MTAC. But anyone with write access to the file can edit the database file, including candidate code at verification (C-3). P07 cannot add OS protection (C-3, option B), but it can make edits **detectable**.
- **Decision:**
  1. **Schema v17.** `event_journal` gains `prev_hash` and `entry_hash` (64 hex). The store computes both inside `append_event`, never the caller:
     - `entry_hash = sha256(canonical_json([prev_hash, project_id, stream_id, epoch, seq, event_id, topic, schema_version, json.loads(payload_json), source, correlation_id, causation_id, occurred_at, run_id, task_id, attempt_id]))`, using the canonical form of the **stored** payload;
     - `prev_hash` is the previous entry's hash in the same stream and epoch, or 64 zeros for seq 1.
  2. **Migration v16→v17.**
     - The migration runner gains a per-version **Python step** after the SQL statements, in the same transaction. For v17 it drops the append-only trigger, backfills the chain in seq order, and recreates the trigger.
     - The migration chains whatever a v16 journal already contains; it cannot vouch for rows written before v17.
  3. **`verify_chain(stream_id)`** on the read side re-derives every hash and returns findings:
     - `hash_mismatch`: an edited row;
     - `link_broken`: a deleted or inserted row;
     - `seq_gap`;
     - `head_mismatch`: `stream_head.last_seq` differs from the last row.

     **At each gate (MAJOR-9, re-review):** the chain is verified **in full** from this run's `run.started` sequence to the head, anchored on the stored `entry_hash` of the row before it. Every row the gate relies on (approval, candidate, verification, violations) lies in that range, so the cost is bounded by the run. There is no in-memory checkpoint, so an edit to a row verified earlier is caught at the next gate. A full-stream verification (from GENESIS) is done by the evidence export and the security suite.
  4. The in-memory store implements the same chain; the store contract tests run on both.
  5. **Recovery:** a broken chain blocks every gate of the project (`evidence.chain_broken`) until a reviewed recovery. That recovery is P08 work (blueprint §8 quarantine: "halt run and require reviewed recovery").
- **Limits (recorded for the packet):**
  - An attacker who can write the file can recompute the chain, and can truncate the tail together with `stream_head`.
  - The chain detects naive edits. It binds evidence to a head hash recorded outside the store: the evidence manifest (TD-016) and the packet.
  - Prevention needs OS identity separation (C-3, option B).

## TD-014: security audit of authorization denials; audit read (ACCEPTED)
- **Date:** 2026-12-30, under MAC-APP-034; recorded before the code. Review: ACCEPT with minors, folded in below.
- **Why:** §8 says "record every mandatory audit event in protected append-oriented store". The COM-013 oracle is "deny; no payload leaked; audit". SEC-19 requires audit access controls. Today a denial writes nothing, so it is not auditable.
- **Decision:**
  1. **Table.** Schema v17 adds `security_audit`: append-only triggers and one global hash chain, as in TD-013. Columns:
     - `audit_id`, `occurred_at`, `principal`;
     - `surface`: COMMAND, QUERY, REPLAY, PUBLISH or CONTROL;
     - `topic`: stored only if it matches the topic-name pattern, else null;
     - `requested_project`: stored only if it matches the id pattern, else null;
     - `reason`: a stable code;
     - `count` (≥1), `prev_hash`, `entry_hash`.

     **No payload, and no free text from the request.**
  2. **When rows are written.** The facade records a row for every authorization denial (role, project scope, unknown stream) and every secret refusal (TD-015).
     - **No open transaction:** the row is written in its own short write transaction after the rejection.
     - **Inside a caller's open transaction** (`publish(tx=...)`): the row is queued in memory, then flushed by the facade's next own transaction and at shutdown.
     - Queued and suppressed counts are lost on a crash (stated limit).
     - A failure to write the audit row never turns a denial into a success.
  3. **Bound** (COM-029; MT-CP §6 rate limits):
     - at most `security.audit_burst` rows per principal per minute (config, user level, limits 1..600, default 60);
     - a global cap of 10 × that per minute;
     - the in-memory counter map holds at most 1024 principals, with overflow counted under `*`.

     Beyond these limits, denials are counted. One row with `reason='audit.suppressed'` and the count is written at the next allowed slot or at shutdown.
  4. **Read.**
     - A new query topic `audit.read` (authority OPERATOR, project scope) returns only rows whose `requested_project` is that project, newest first, in a bounded page.
     - Rows with no project are not returned to any project reader (SEC-14). Only their count is reported.
     - AGENT, engine and scoped-reader identities are denied, and that denial is audited.
     - No command or event writes or deletes audit rows.
  5. **OS ACL.** MTAC does not set the database file's OS ACL (security constraint: product code never changes ACLs or credentials). The SEC-T19 OS part is BLOCKED on option B in the registry.

## TD-015 rev 2: secret guard on durable writes; evidence export (ACCEPTED)
- **Date:** 2026-12-30, under MAC-APP-034; recorded before the code. Rev 2 after review MAJOR-3 and its minors.
- **Why:**
  - MT-CP §6: "redact secrets and private data before journal and UI".
  - COM-025 oracle: "redact/deny before persistence and IPC; scan artifacts".
  - SEC-16 (classification and redaction) and SEC-T16 (export).
  - `domain/untrusted.check_outbound` and `SECRET_PATTERNS` exist but guard only research egress.
- **Decision:**
  1. **One domain function, `find_secrets(value, patterns)`.** It walks nested JSON, scans **raw string values** (no decoding), and returns pattern names, never the matched text. Two pattern sets:
     - **TOKEN** = every `SECRET_PATTERNS` entry except `assigned_secret`. These are high-precision credential shapes. Hex hashes and ids match none of them.
     - **ALL** = TOKEN plus `assigned_secret`.

     `check_outbound` keeps its behaviour and shares the list.
  2. **Deny, not redact,** before persistence:
     - **Trusted publishers** (`publish`, `append_state_event`, receipt results), whose payloads carry ids, hashes, counts and codes: **ALL**. A hit raises `ContractError('payload_secret')`.
     - **Command payloads** that carry owner-authored text (briefs, requirements, interview answers, memory): **TOKEN only** (MAJOR-3). Text about authentication ("password: minimum 12 characters") is legitimate requirement content. A hit is REJECTED `payload.secret`, with nothing written.
     - Redacting would silently change hashed fields; a secret in a trusted payload is a defect.
     - Every hit is audited (TD-014), with the pattern name only.
  3. **Inside the scheduler's commit:** `payload_secret` rolls the step back.
     - The scheduler treats it as a SECURITY failure of the attempt: task BLOCKED with hold, run stopped. This uses TD-003 item 5, with the reason `payload.secret` added to the SECURITY reasons in the same commit path as TD-009.
     - The effect is not re-run.
  4. **Canaries** are synthetic strings created by the tests and the security suite (`mtac-canary-<random>`), registered with the guard through the composition (a test seam), and never written to evidence.
  5. **Evidence export** (`mtac evidence export --project P --run R --out FILE`, OPERATOR) writes:
     - the persisted evidence manifests (TD-016);
     - the run's events from an **allowlist** of topics: run.*, task.*, candidate.created, test.started, test.completed, gate.*, evidence.recorded and security.policy_violation.

     The output is scanned with ALL, the canaries, and the LOCAL_PATH and EMAIL patterns of `domain/untrusted` before it is written; a hit refuses the export. CONFIDENTIAL and RESTRICTED data never appear, because no allowlisted topic carries them. The out path must be outside the trusted root and the workspace (PathManager).
  6. **Limit:** "private data" in journal payloads is covered only for the export (local paths, emails). Owner-authored command text may contain them by design, and it stays in the local store.

## TD-016 rev 2: evidence manifest and the mandatory quality gate (ACCEPTED)
- **Date:** 2026-12-30, under MAC-APP-034; recorded before the code. Rev 2 after review MAJOR-4, 5, 6 and the minors.
- **Why:**
  - §8 lists the evidence manifest fields and says "evidence integrity failure rejects candidate".
  - MAC-011 QA-02: "mandatory gate". MAC-013 EVD-01: "candidate binding".
  - Today the fields are spread over `test.completed`, `candidate.created`, the contract and `gate.passed`. The gate checks only approval and verification.
- **Decision:**
  1. **`domain/evidence.py`.** A frozen `EvidenceManifest` with the §8 and EVIDENCE_PROTOCOL fields that MTAC can observe:
     - project, run, task (or null);
     - requirement IDs with versions, from the frozen contract;
     - base commit and base tree; candidate SHA and tree;
     - contract, suite, policy and config hashes;
     - environment and collector hashes, Python version, platform;
     - command identity: collector flags and expected-set hash;
     - exit code, counts, report and output hashes, verification id;
     - runtime seal hash (TD-017);
     - journal chain head **before** the `evidence.recorded` event, as `chain_seq` and `chain_head`.

     `manifest_hash` is its canonical hash. Fields MTAC cannot observe (reviewer, remote SHA) are null, never invented.
  2. **Persisted (MAJOR-6).** Schema v17 adds an append-only `evidence_manifest` table: manifest hash and canonical JSON. A later export or audit re-derives the hash from the stored JSON, and checks that the chain up to `chain_seq` still hashes to `chain_head`.
  3. **`core/evidence.py`** builds the manifest from the transaction it is given (the gate runs inside the scheduler's write transaction, P06). It returns findings when bindings disagree:
     - the candidate tree differs between `candidate.created` and the candidate store;
     - the verification is for another candidate, contract or suite;
     - zero expected tests;
     - **FULL scope only** (MAJOR-5): any failed, error, skipped or other count on a PASS. A TASK-scope PASS may carry out-of-set failures (TD-006 C2); its pass rule stays the verifier's;
     - journal chain findings (TD-013).
  4. **Mandatory gate (QA-02).** `Governor.decide_gate` (full and task gates) checks, in order:
     1. **approval**, and the approval used is cross-checked against its chained `approval.granted` event (same approval id, candidate, policy hash and expiry). A row with no matching event fails `approval.unrecorded` (review MAJOR-8);
     2. **verification** (unchanged);
     3. **security clear** (MAJOR-4): no `security.policy_violation` in the **project stream** with a sequence after this run's `run.started`. This covers MANIFEST violations, which carry no run id, as well as CAPTURE and LAUNCH;
     4. **journal chain intact** for the project stream;
     5. **evidence manifest** builds with no findings.

     New reasons: `approval.unrecorded`, `security.open_violation`, `evidence.chain_broken`, `evidence.binding`.

     On a pass the governor:
     - persists the manifest;
     - publishes **`evidence.recorded`** (new durable topic: v1, authority POLICY_GOVERNOR, scope project and run; payload `manifest_hash`, `candidate_sha`, `verification_id`, `chain_seq`, `chain_head`);
     - then publishes `gate.passed`.

     All of this happens in the same transaction. `gate.passed` keeps its schema and its `verification:<id>` reference.
  5. Existing gate tests keep their meaning. They gain fixtures where the new checks need data; a clean chain is the default.

## TD-017 rev 2: runtime seal; no self-update (ACCEPTED)
- **Date:** 2026-12-30, under MAC-APP-034; recorded before the code. Rev 2 after review MAJOR-7 and the minors.
- **Why:**
  - §8: "active runtime immutable, upgrade only after approved release".
  - §4.7: "no automatic self-update during run".
  - SEC-T11.
  - Today only the collector hash is pinned, per process.
- **Decision:**
  1. **Seal scope (MAJOR-7).** `mtac runtime seal` (OPERATOR, run by the owner after an approved install) writes `runtime_seal.json` in the trusted root, with the SHA-256 of **every file** under each import root the trusted process uses:
     - the application directory (the `mtac` package);
     - the interpreter's site directories (including every `.pth`, `sitecustomize` and `usercustomize`);
     - the standard library directory and the DLL directory;
     - the interpreter executables.

     Roots are recorded by label (APP, SITE, STDLIB, DLLS, EXE), not by absolute path, so the seal never carries a user path. **Cost (measured 2026-12-30 on the target host, warm disk cache):** STDLIB 674 files in 1.4 s, DLLS 0.06 s, SITE 3674 files in 3.9 s, mostly PySide6. A cold cache took 106 s in total. Packages that the trusted core process never imports (PySide6, shiboken6, pip) are therefore listed by relative path and size only: an added, removed or resized file is still a finding. The architecture test that the core never imports them already exists (ARCH-01) and is extended to name them. The seal's canonical hash is printed for the owner to record outside the store (for example with the install receipt).
  2. **Findings.** Any added file is `extra`: a planted `.pyc` or `.pth` is caught. Any changed file is `changed`; any removed file is `missing`; no seal is `unsealed`. Trusted product processes run without bytecode writing (`-B`, set by the launcher and by `sys.dont_write_bytecode` at the entry point), so normal use adds no cache files under the sealed roots.
  3. **Check points**, wired by the product composition. There is **no setting** that turns them off, so nothing for an override to weaken (blueprint §4.3 ceilings):
     - **in the verifier, before staging and after the collector exits.** A finding makes the result INVALID with reason `runtime.unsealed` or `runtime.modified`;
     - **at run start** (scheduler preflight). A finding rejects the run.

     Tests compose a fake checker, except the seal tests, which use the real checker over temporary roots. A composition test checks that `build_*` wires the real checker.
  4. **Failure class.** `runtime.unsealed` and `runtime.modified` are SECURITY reasons (TD-003 item 5 table amended): task BLOCKED with hold, and the run stopped.
  5. **No self-update.** Product code has no update path. An architecture fitness test forbids, in product modules:
     - `pip`, `ensurepip` and `venv` imports;
     - `urllib.request` and `http.client` outside the existing fetcher adapter;
     - any write under the application directory.

     Provider auto-updates stay off (Codex pin, Claude `DISABLE_AUTOUPDATER`).
- **Limit:** a process with write access to the trusted root can rewrite the seal (C-3). The seal hash goes into the evidence manifest; the owner's recorded hash detects a rewrite outside the store.

## TD-018 rev 2: QA-03 tamper suite and the C-3 boundary (ACCEPTED)
- **Date:** 2026-12-30, under MAC-APP-034; recorded before the code. Rev 2 after review MAJOR-8 and the minors.
- **Decision:** tests plus the detections in TD-013, TD-016 and TD-017. No change to the collector protocol.
  1. **Detected and tested (RUN, offline):**
     - candidate test code edits the collector copy, or another sealed file, or plants a `.pyc` or `.pth` → INVALID `runtime.modified`;
     - it edits an event row in the database **file**: the test opens the file without the triggers, as an attacker would → gate fails `evidence.chain_broken`;
     - it inserts an approval row with no `approval.granted` event → gate fails `approval.unrecorded`;
     - it leaves a writer running (existing);
     - a junction is planted in the oracle or staging path → `reparse_point`;
     - a report is planted before the run (existing).
  2. **BLOCKED on ADR-007 option B** (owner action "run ADR-007 option B"):
     - a candidate that reads the run nonce and writes a well-formed report;
     - a candidate that rewrites the chain, the seal, or an approval together with a consistent forged event;
     - edits to `runtime_task` or `run_control` rows that the replay does not cover at the gate;
     - the adversarial **race** part of AR4-10 (a TOCTOU swap during staging).

     C-3 stays open.

**Amendments R1–R8 to TD-012..TD-018 (after the re-review; recorded before the code):**
- **R1 (TD-017, class).** The finding depends on when the seal check fails:
  - **after the collector exits:** tampering during verification. The verdict is INVALID with reason `runtime.modified` and failure class **INTEGRITY**, and TD-003 item 5's tamper path applies (QUARANTINED);
  - **before staging or at run start:** SECURITY. The task is BLOCKED with hold and the run stops (`runtime.unsealed` or `runtime.modified`).

  The scheduler's P06 rule (INVALID that is not INTEGRITY → UNCLASSIFIED) gains these two mappings.
- **R2 (violation kind).** `security.policy_violation` moves to **v3**: kinds MANIFEST, CAPTURE, LAUNCH, **RUNTIME** and **SECRET**, with the same fields as v2. The kind-to-field convention of TD-009 holds; for RUNTIME and SECRET, `task_id` and `attempt_id` are set when an attempt is active. Every producer emits v3 (the TD-006 C3 rule), and v1/v2 readers resync (COM-028).
- **R3 (development compositions).** `build_*` composition functions take `runtime_seal`:
  - **default:** the real checker over the sealed roots;
  - **tests, the P06 proof and lab tools:** pass `runtime_seal=UNSEALED_FOR_TESTS` explicitly, and their evidence says so;
  - **product entry points** (`mtac` CLI) never pass it. An architecture test forbids product modules from naming `UNSEALED_FOR_TESTS`.
- **R4 (seal scope).** Two clarifications:
  - `.pth` files and loose `.py` files at the site root are always fully hashed.
  - PySide6 and shiboken6 move to full hashing when the P10 shell process imports them. The P10 plan must carry this.
- **R5 (TD-015 item 2, pattern sets).** Which set applies to which payload:
  - **TOKEN** applies to command payload fields that carry owner-authored text: the `intake.*` texts, `research.import_document` and `research.add_finding` texts, `memory.put` text, `design.record` content and `lesson.propose` text;
  - **ALL** applies to every other command payload, every receipt result and every event payload.
- **R6 (TD-015 item 3, outside an attempt).** A `payload_secret` raised where no attempt is active (a run event, or the gate step) rolls that transaction back. The scheduler then sets the run's stop intent in a new transaction and returns `stopped`. The refusal is audited (TD-014).
- **R7 (TD-016, broken chain).** When a gate fails `evidence.chain_broken`, the scheduler also sets the run's stop intent in the same commit as the gate outcome, so the whole run stops, matching TD-013 item 5.
- **R8 (TD-014 item 3).** Lowering `security.audit_burst` to 1 reduces audit detail but never loses the suppressed count.
- **R9 (TD-015 item 5, mechanism; recorded during WP-P07-03 before its code).** The CLI is a shell (ARCH-01), so the export is served by the core: a QUERY topic `evidence.export` (v1, OPERATOR, scope project and run, empty payload) returns the export document and its SHA-256, or REJECTED `evidence.export_refused` naming the pattern only. The CLI checks the out path (outside the trusted root and the workspace root, PathManager) and writes the document unchanged. A run with no manifest exports its allowlisted events with an empty manifest list; the export never claims a gate result it does not contain.
- **R10 (TD-017 + R1, reason codes; recorded during WP-P07-06 before its code).** The scheduler classifies a verdict by its reason code alone (`scheduler.classify`), so the two R1 cases get distinct codes: before staging, `runtime.unsealed` or `runtime.modified` (SECURITY: task BLOCKED with hold, a RUNTIME violation, the run stops); after the collector, `runtime.modified_during_run` (INTEGRITY: QUARANTINED, like `suite.tampered_during_run`). The P06 rule "INVALID that is not INTEGRITY is UNCLASSIFIED" keeps applying to every other reason, so `candidate.*` INVALID verdicts keep their P06 class. At run start (INITIALIZING to RUNNING) a finding publishes a run-level RUNTIME violation and stops the run with the same reason, in one commit.
- **R11 (TD-015 item 2, egress fields; recorded during WP-P07-03 before its code, after the product suite showed two G04 ADV-07 corpus cases refused earlier with `payload.secret`).** The fields that leave the machine are already denied before persistence by the research egress guard (`check_outbound`: the ALL patterns plus local paths and e-mail, stricter than the facade guard), with the codes and the recorded denial that the G04 corpus and evidence fix: `research.open_question` `question` and `gap`, and `research.fetch` `url`. The facade guard leaves exactly these fields to that check and scans every other field of those payloads. The G04 corpus and its expectations stay unchanged.

## TD-019 rev 2: P08 scope: G08 case accounting, recovery registry and tiers (ACCEPTED)
- **Date:** 2027-01-01, under MAC-APP-036 (MAC-APP-030/034 rules); recorded before the code. Rev 2 after the Fable 5.2 plan review (MAJOR-7 and minors).
- **Why:** the test-plan G08 row sets "recovery 100 % of scenarios; 8 h active window without quota early-stop pass". The standing rules allow only supervised synthetic work. Only one process may own the store (`store_locked`), so a stop sent from another process cannot reach a running worker before the P10 IPC transport.
- **Decision:**
  1. A **G08 registry** (`tests/security/g08_registry.py`, the TD-012 shape) lists every G08 case:
     - the test-plan G08 row: REC-02, REC-03, END-01..03, RPT-01, COM-011/017/021/022/024/030, ADV-22..25/28;
     - D7 cases deferred to G08 by G01/G07: ADV-20, ADV-21, ADV-30, SEC-02, SEC-10, COM-014 (TP-T07-04);
     - RTM rows with a P08/G08 part: SEC-09 (ADV-18/27/28), SEC-18, MAC-010, MAC-020, AES-009 (RES-02, RES-04, END-01..03), AES-015 (COM-018, COM-023, COM-024; COM-018/023 as regression of their G03 tests), AES-016 (COM-010/011/021/022);
     - carried work: G06 P-1 (real provider-tree cancel, cancel during verification, restart after an effect began is recovered), and the reviewed recovery from a broken chain (TD-013 item 5).
     Each part has requirement IDs, expected result, tier (OFFLINE, SANDBOX, ENDURANCE, LIVE) and status rule RUN, NOT_RUN (later gate or owner batch) or BLOCKED (named dependency).
  2. **Recovery scenarios** are the RUN parts tagged `recovery` in the registry. S is fixed in the registry before the run, not computed from what ran. The runner (`lab/p08/recovery_suite.py`) reports `R of S` passed, and beside it the recovery parts BLOCKED and NOT_RUN, with reasons (the TD-012 style). The threshold is R = S.
  3. **Endurance** parts (END-01..03) are tier ENDURANCE. They are RUN only from a trial the owner approved (workload, duration, whether it may run unwatched); otherwise NOT_RUN "owner approval". A fake-provider trial is MTAC endurance, never provider endurance; a quota stop is never an endurance pass (blueprint §1).
  4. **BLOCKED on the IPC transport (P10, W-3):** the real-IPC parts of COM-017 and COM-030, and the **cross-process** parts of SEC-10, ADV-30 and COM-014 (a stop sent by another process to a running worker). The in-process parts are RUN. ADV-23 stays G09. Live provider parts (P-1 real provider tree, ADV-21 live) are LIVE, NOT_RUN until an owner-approved batch.
- **Not decided here:** no gate status; no trial is approved.

## TD-020 rev 2: store faults: DB lock, full store, write failure (ACCEPTED)
- **Date:** 2027-01-01, under MAC-APP-036; before the code. Rev 2 after the Fable review (minors).
- **Why:** blueprint §7 failure taxonomy: "DB lock bounded retry; storage/disk-full stop"; COM-022 "rollback or safe stop; no phantom accepted event". Today a `sqlite3.OperationalError` surfaces raw and nothing retries.
- **Decision:**
  1. `SQLiteStore.transaction()` classifies `sqlite3.Error` by primary `sqlite_errorcode`: BUSY/LOCKED → `StoreBusy` (reason `store.locked`, the existing code); FULL → `StoreFull` (reason `disk.full`); IOERR, CANTOPEN, READONLY, CORRUPT, NOTADB → `StoreUnavailable` (reason `store.unavailable`). Typed `ContractError` subclasses; never SQL text or a path.
  2. **Bounded retry** only for `StoreBusy` raised by `BEGIN IMMEDIATE` itself (before any statement of the body ran): at most `store.busy_retries` (default 3) extra tries with jittered backoff capped at `store.busy_backoff_ms` (default 200). The body is never re-run after it started. Then the caller gets `StoreBusy`.
  3. On `StoreFull` or `StoreUnavailable` the transaction rolls back and the relay is not notified. The store marks itself **degraded**: further write transactions are refused with the same reason until a restart or a successful `recheck()` (core service, OPERATOR; it runs `PRAGMA quick_check` and a probe write in a rolled-back transaction, bypassing the degraded flag for that probe only). Reads stay allowed.
  4. The scheduler maps `StoreFull` to `F.DISK_FULL` and `StoreUnavailable` to `F.UNCLASSIFIED` (both STOP_RUN, TD-003). If the stop cannot be written, the scheduler cancels the effect token, terminates the job tree, starts no new effect, and keeps an in-memory stop that is written first on the next successful transaction. **Limit:** an in-memory stop dies with the process; after a restart the run is stopped only if TD-022 finds an open effect (RECOVERING) or the operator stops it. Events that an effect committed before the failing commit remain (they were real).
  5. The facade returns REJECTED with the reason; no receipt is stored for a rolled-back transaction.
  6. Tests use a real SQLite file: `PRAGMA max_page_count` forces a genuine SQLITE_FULL; a second connection holding `BEGIN IMMEDIATE` forces BUSY; a read-only reopen forces the unavailable path.

## TD-021 rev 2: online backup, restore drill, cross-epoch reads, reviewed chain recovery (ACCEPTED)
- **Date:** 2027-01-01, under MAC-APP-036; before the code. Rev 2 after the Fable review (MAJOR-4, minors).
- **Why:** blueprint §7 "online backup via supported mechanism and restore drill"; §8 SEC-18; §8 quarantine "halt run and require reviewed recovery" (TD-013 item 5); MT-CP §5 and COM-021: a restore changes the epoch and forces a resync. Every journal read today filters on the current epoch, so a new epoch would hide all history.
- **Decision:**
  1. **Cross-epoch read model (schema v18).** The sequence of a stream continues across epochs: a new epoch starts at the restored `last_seq + 1`, so `(stream, seq)` is unique across epochs (new unique index). A `store_epoch` table records each epoch, its ordinal, start UTC, reason and, for a restore, the backup id and the old epoch. Journal reads (`events_after`, `last_sequence`, `chain_rows`, `chain_anchor`, replay, export, the governor's run events) read by `(stream, seq)` across epochs; the epoch stays in each row and in every cursor. The first entry of a new epoch chains to the restored head (`prev_hash` = head hash of the last pre-restore entry), so `verify_chain` runs across the boundary. The in-memory store gets the same model. Cursors from an old epoch still get RESYNC_REQUIRED (existing `ack` rule) and a fresh snapshot.
  2. **Backup** is a core service `StoreAdmin.backup()` called by the process that owns the store (the CLI `mtac store backup` is a thin shell; in P10 the worker calls the same service). It copies the live database with the `sqlite3` backup API into `paths.backups` (a new PathManager root under the trusted data root; it inherits that root's permissions; product code sets no ACL). It verifies the copy (`PRAGMA integrity_check` = ok; every stream's chain verifies) and writes a manifest: format version, backup id, created UTC, schema version, epoch, per-stream `(stream, last_seq, head_hash)`, size, SHA-256. It records the backup in a `store_backup` table (state, not a journal event, so no system stream is needed). A failed verification deletes the copy and fails `backup.unverified`.
  3. **Restore** is a core service `StoreAdmin.restore(backup_id)`, reached through the CLI `mtac store restore` and allowed only when no process owns the store. It checks the manifest hash against the file; opens the copy read-only and repeats the integrity and chain checks; moves the current database aside as `<db>.pre-restore-<stamp>` (never overwrites or deletes it); copies the backup in; opens a new epoch (item 1). Any failure leaves the current database in place. TD-022 reconciliation runs on the next open.
  4. **Reviewed recovery from a broken chain** (TD-013 item 5) is a restore from the most recent backup whose chain verifies and whose heads precede the break, done by the operator. The `store_epoch` row records the reason `chain_recovery`, the finding and the operator. Without such a backup the project stays blocked (fail closed) and the owner decides. Nothing repairs or re-hashes a broken chain.
  5. **Restore drill** test: build a store with runs and events, back up, add events, restore, then prove: data equals the backup point, history before the restore is readable, the chain verifies across the epoch, a gate of an earlier run still evaluates, the old cursor resyncs, a tampered backup (one byte) and a mismatched manifest are refused, and the pre-restore file is kept. A v17→v18 migration test.
  6. Backup retention is not decided (blueprint §8 needs approval); nothing deletes a backup.

## TD-022 rev 2: reconciliation; an effect begun by an earlier process is never re-run (ACCEPTED)
- **Date:** 2027-01-01, under MAC-APP-036; before the code. Rev 2 after the Fable review (MAJOR-1, 2, 3, minors).
- **Why:** blueprint §7 "reconcile actual Git refs, external receipts and active process identity before retrying; unknown outcomes require reconciliation, not replay"; "no auto resume by default"; G06 P-1; REC-02, COM-011, COM-024, AR4-18. Today a restart re-runs an in-flight effect, and RECOVERING is unused.
- **Decision:**
  1. **Amends TD-010 item 1.** A restarted worker resumes its own attempt **only at a clean step boundary**. An effect begun by an earlier process is never re-run. `Workers.test_the_same_worker_resumes_its_own_attempt_after_a_restart` and the REC-01 `reopen()` loop are updated to assert this; the restart at a clean boundary keeps resuming as before.
  2. **Effect record.** Each process has a random `process_instance` id. In the pre-effect check transaction of the step that actually runs the effect (`_implement`, `_test`, the final FULL check), the scheduler writes a durable `effect.begun` event: attempt id, step, effect class, process instance. When the job starts, an `effect.process` event adds its pid and OS creation time. The outcome commit closes the effect. Gate evaluation and review run inside a transaction and are not effects.
  3. **Effect classes:** `LOCAL_REPEATABLE` (provider implementation into a disposable worktree, verification, the final check) and `EXTERNAL` (an effect outside the machine; none before P09).
  4. **The scheduler enforces it** (not only bootstrap): before running an effect, and on every step of a RUNNING run, it checks for an open `effect.begun` from another process instance. If one exists it does not run anything for that run and applies RUNNING → RECOVERING (spec guard "worker failure or unknown outcome"). A run at a clean boundary stays RUNNING across restarts.
  5. **Reconciliation** (`core/reconcile.py`) runs when the scheduler opens and on demand (core service; CLI `mtac run reconcile`). For each RECOVERING run and each open effect:
     - if its process identity is still alive (same pid and creation time), the job tree is terminated and verified; a reused pid is left alone and recorded;
     - a `LOCAL_REPEATABLE` effect is closed as `effect.interrupted`: the attempt fails with `F.INTERRUPTED` (RETRY, counted against the 3 attempts); the partial worktree is discarded by the existing cleanup. If the attempt's `candidate.created` is already durable, the candidate is kept as a record, but the attempt still fails as interrupted (no roll-forward into TESTING);
     - an `EXTERNAL` effect is never retried: the task is held with `reconcile.unknown_outcome`.
     A `reconcile.completed` event lists every decision.
  6. **No auto resume:** a RECOVERING run does nothing until the operator sends `run.resume` (the facade now accepts RECOVERING as well as PAUSED; the existing fresh preflight runs; RECOVERING → RUNNING) or `run.cancel` (RECOVERING → STOPPED). The scheduler's step has an explicit RECOVERING branch that does no work. PAUSED runs stay PAUSED. No new state or edge.
  7. **Crash-window tests (COM-011):** a child process runs a synthetic run and hard-exits (`os._exit`) at each named point: before the commit of a state change; after the commit before relay notify; after delivery before the subscriber ACK; during an effect. The parent reopens, reconciles and checks: state and event both or neither; redelivery after a missing ACK is a duplicate by sequence and ignored; no effect re-run without an `effect.interrupted` decision; the chain verifies.
  8. **COM-024:** cancel racing completion and a stale worker's late commit give exactly one legal transition and no duplicate effect; tested by forced interleavings.

## TD-023 rev 2: journal retention floor and resync (ACCEPTED)
- **Date:** 2027-01-01, under MAC-APP-036; before the code. Rev 2 after the Fable review (minors).
- **Why:** MT-CP §5 and COM-021 "expired retention cursor → RESYNC_REQUIRED, fresh snapshot, no false current state"; AR5-15. Blueprint §8: retention periods need the owner's approval, so no period is chosen here.
- **Decision:**
  1. A per-stream **retention floor** (`stream_floor`: stream, floor_seq, anchor_hash) is stored. Replay of a cursor below the floor returns RESYNC_REQUIRED; the client takes a fresh snapshot.
  2. Chain verification starts at the floor from the stored anchor hash; a missing anchor is a finding.
  3. Pruning is only by the core service `journal.prune` (OPERATOR) with an explicit `before_seq`. The journal's delete trigger allows a delete only inside the prune transaction (a guarded `store_meta` flag set and cleared in that transaction). It refuses to cut into events of any run that is not terminal, or of any run whose events are not covered by a verified backup in `store_backup`. It writes a `journal.pruned` event. A pruned run can no longer be exported or gated except from a backup. **The default is no pruning**; no automatic schedule exists until the owner approves a retention period.

## TD-024 rev 2: heartbeat, liveness, deadlines and the resource watchdog (ACCEPTED)
- **Date:** 2027-01-01, under MAC-APP-036; before the code. Rev 2 after the Fable review (minors, RES-04).
- **Why:** blueprint §4.8 "low memory/disk pauses new work and safely stops when hard floor breached", reserve ≥ 1536 MB, "persist UTC deadlines for restart, detect clock changes"; COM-030; AR5-17; ADV-28; RES-02, RES-04.
- **Decision:**
  1. **Heartbeat:** the scheduler host beats a `worker_heartbeat` row (worker id, process instance, pid, process creation time, last beat UTC, `in_effect` flag) every `watchdog.heartbeat_seconds` (default 5) **while the scheduler is running**, idle or not. It is state, not a journal event.
  2. **Liveness** in `run.get_status`: LIVE, STALE (no beat within 3 intervals while the scheduler claims to run) or DEAD (the recorded process identity is gone or reused), or IDLE when no scheduler runs. Liveness never changes task or run state and never implies success.
  3. **Resource watchdog** (`core/watchdog.py`) reads a `ResourceProbe` port (available physical memory; free space on the data root). The Windows adapter uses `GlobalMemoryStatusEx` and `shutil.disk_usage`; tests use a fake. Memory soft 1536 MB (blueprint reserve; config may raise it, never lower it), hard 768 MB; disk soft 1024 MB, hard 256 MB (team values; hard < soft enforced). Below soft: no new attempt starts and a durable `resource.low` event is written once per crossing; effects in progress continue. Below hard: the run stops with the run-level stop reason `resource_floor` (like `final_suite_failed`; not a task failure class). Back above soft: new attempts may start again and `resource.ok` is written (this is not a run resume).
  4. **Deadlines (RES-04):** the run deadline stays persisted in UTC (existing). The watchdog compares monotonic and wall-clock elapsed time each beat; a jump beyond `watchdog.clock_jump_seconds` (default 120) writes `clock.changed`, and within a process the deadline is enforced on the monotonic clock from the recorded start.
  5. The watchdog records owner RSS and handle count for the endurance evidence (measurement only; the §4.8 budgets are certified at G11).

## TD-025 rev 2: emergency stop under load (ACCEPTED)
- **Date:** 2027-01-01, under MAC-APP-036; before the code. Rev 2 after the Fable review (MAJOR-6, MAJOR-7 cross-process part, minors).
- **Why:** blueprint §7 "emergency stop cancels and verifies process tree"; SEC-10; SEC-02; ADV-20/21/30; COM-014 and TP-T07-04; G06 P-1 "cancel during verification". `cancel_deadline_seconds` is unused today.
- **Decision:**
  1. **Cancel first, write second.** The core service `emergency_stop()` (OPERATOR; in the process that owns the scheduler) first cancels every live effect token and terminates every job tree, whatever the store does; then, per project, writes stop intent with reason `emergency_stop` in one transaction. If the write fails (TD-020), the in-memory stop of TD-020 item 4 applies.
  2. The scheduler terminates each effect's job tree within `cancel_deadline_seconds` (now used) and verifies the job is empty; a tree that does not empty is reported `stop.unverified` and the run still stops.
  3. **Latency** (command accepted → tokens cancelled → trees empty, monotonic milliseconds) is recorded in a new `run.stop_latency` event (its own schema), so the closed `run.stopped` payload does not change.
  4. The control lane (cancel, pause, resume, emergency stop) is exempt from the COM-029 flood limits. Tests: a synthetic producer floods the facade at 1000 events/s while a real child process tree runs; the stop is accepted within the bound and the tree is empty. A hung parent (ADV-20) and a surviving grandchild (ADV-21) are killed with the job. Killing the owner process kills its job trees (`KILL_ON_JOB_CLOSE`). A cancel during the verification step stops the oracle process tree and the run (P-1).
  5. The CLI gains `mtac run cancel|pause|resume` and `mtac runtime emergency-stop` as thin shells. Until P10 they act only when the CLI process owns the store (durable intents, applied at the next scheduler step); a stop from another process to a running worker is BLOCKED on P10 (TD-019 item 4).

## TD-026 rev 2: quota and provider-unavailable become a checkpointed pause (ACCEPTED)
- **Date:** 2027-01-01, under MAC-APP-036; before the code. Rev 2 after the Fable review (MAJOR-5): the "continuation run" of rev 1 is withdrawn.
- **Why:** blueprint §7 "provider unavailable/quota exhausted checkpoint safe stop"; "resume only with valid contract and fresh preflight; no auto resume"; SEC-09; ADV-18 "budget checkpoint and resume". The spec edge RUNNING → PAUSED has the guard "safe checkpoint and no active execution", and PAUSED → RUNNING has "fresh preflight and same approved contract".
- **Decision:**
  1. **Amends TD-003 item 7:** for `QUOTA_EXHAUSTED` and `PROVIDER_UNAVAILABLE` the action is `SAFE_PAUSE`: the effect has ended, the task transition and its checkpoint are written, and the run goes RUNNING → PAUSED with `pause_reason` `quota_exhausted` or `provider_unavailable`, in the same commit. The attempt is not counted as a failure of the candidate; it is recorded. Deadline and other SAFE_STOP causes still end STOPPED.
  2. Only the operator resumes (`run.resume`: fresh preflight, same contract). Nothing resumes automatically, no quota retry, no fallback to another provider or a paid service.
  3. Existing tests that expect STOPPED on quota are updated to PAUSED and cite this decision.

## TD-027 rev 2: run report (RPT-01) and the endurance harness (END-01..03) (ACCEPTED)
- **Date:** 2027-01-01, under MAC-APP-036; before the code. Rev 2: unchanged in substance; Fable NOTE recorded.
- **Why:** MAC-020 "RPT-01 evidence-backed handover"; D13 "1/4/8 h active workload, watchdog"; blueprint §4.7 names a `test-endurance` wrapper, explicitly opt-in.
- **Decision:**
  1. **Run report:** QUERY `run.report` (OPERATOR) returns a structured report built by the core in one read transaction: contract hash, tasks and final states, attempts and failure classes, gate outcomes, stop or pause reason and latency, resource and clock events, reconciliation decisions, evidence manifests, and a "not covered" list. Every line cites its source: an event (stream, epoch, seq, event id) or an artifact hash; a line without a source is not produced. The report passes the TD-015 secret scan before it is returned. The CLI `mtac run report` renders Markdown (shell only).
  2. **Endurance harness** `lab/p08/endurance.py`, wrapper `test-endurance.bat`: a fresh temporary data root; the real facade, scheduler and store with fake provider engines; runs of N synthetic tasks back to back, with periodic operator actions (pause/resume, backup, report, one injected fault per TD-020 class). It samples every `--sample-seconds` (default 10): owner RSS and private bytes, handles, threads, database and WAL size, journal rows, step latency. It checks at the end: chain and integrity verify, no leftover process, no unhandled exception, the watchdog never reached a hard floor, memory growth after warm-up below `--max-growth-mb-per-hour` (default 20, team value). JSON evidence with the candidate commit; non-zero exit on any failed check.
  3. `--minutes` is required; more than 15 minutes needs `--owner-approval <MAC-APP id>`, written into the evidence (recorded, not verified; acceptable for a lab tool). The AI team runs only supervised smoke runs of up to 15 minutes until the owner approves a trial.
- **Acceptance of TD-019..TD-027 rev 2:** AI-team decisions under MAC-APP-036, after two Fable 5.2 plan-review rounds, together with amendments P8-R1..R8 below. TD-022 item 1 amends TD-010 item 1, and TD-026 item 1 amends TD-003 item 7; no state or edge is added.

### P08 plan review round 2: amendments (accepted with TD-019..TD-027 rev 2)
Fable 5.2 re-checked rev 2: all seven round-1 MAJORs closed; two new MAJORs (8, 9) and minors. These amendments are part of the accepted decisions.
- **P8-R1 (MAJOR-8, TD-021 item 1).** Replay checks the cursor's epoch. Every journal event read carries its epoch; the subscription port refuses a cursor whose epoch is not the current one with RESYNC_REQUIRED before returning any event, and `Subscription` raises `ResyncRequired` if an event's epoch differs from its own. The restore drill includes the "client ahead of the restored head" case (COM-021: no false current state).
- **P8-R2 (MAJOR-9, TD-026 item 1).** SAFE_PAUSE sets `pause_intent` (with `pause_reason`) in the same commit as RUNNING → PAUSED, so only `run.resume` clears it. A test proves the next step after a quota pause returns `paused` and makes no provider call.
- **P8-R3 (TD-026).** The attempt **counts** (it was used at READY → IMPLEMENTING, TD-003 item 1). TD-003 item 5 is amended: BLOCKED → READY is allowed after RETRY **or SAFE_PAUSE** once the operator resumed; the REC-01 invariant model follows. `pause_reason` is a new `run_control` column in schema v18. The packet tells the owner that a quota or provider-unavailable stop now ends PAUSED, not STOPPED.
- **P8-R4 (TD-022 item 4).** Demotion applies while one process owns the store. Before P10 multi-worker composition, liveness (lease or heartbeat) is checked before demoting an open effect of another instance (added to P-2/Q-2 scope).
- **P8-R5 (TD-022 item 2).** The process instance id is injectable per scheduler host (default random), so in-process restart tests can simulate a new process.
- **P8-R6 (TD-022 item 5).** An interrupted final FULL check has no attempt: its effect is closed `effect.interrupted` and the check runs again after the operator resumes.
- **P8-R7 (TD-021 items 2–3).** After a restore, `store_backup` is re-registered from the manifests found in `paths.backups` (each verified by hash). Restore is run by the local owner through the CLI with no store open; it is authorized by the OS account that owns the trusted data root (the same boundary as `mtac runtime seal`), and the `store_epoch` row records it.
- **P8-R8 (TD-024 item 1).** The heartbeat thread only writes the heartbeat row; it never drives a step (TD-003 item 2 unchanged).
