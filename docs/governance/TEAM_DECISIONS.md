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

