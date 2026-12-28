# G06 code review by a Fable 5.2 sub-agent (P06, branch `phase/P06-workflow`)

**Kind:** AI review of AI work, read-only. It is not an independent human review. The reviewer cited code and specs; in pass 1, "reproduced" means it ran a scratch script on the test rig; passes 2 and 3 ran nothing (a FULL suite was running).
**Every finding was checked by the implementing agent before acting on it.** No finding was accepted on the reviewer's word alone. The implementing agent's claim (not the reviewer's) is that each code fix has a test that fails without it or a mutation in `tests/mutation_check_p06.py`; the mutation output is in `docs/evidence/P06/MUTATION_P06.txt` (the first run on `af5d160` was invalid: the scratch copy left out `specs/`, so every mutant and the control failed with the same 2 errors; the harness now runs an unmutated baseline first and refuses to give verdicts if it fails). The docstring fix (14) has neither.

## Pass 1 — on `1f79f9a` (WP-07..09)
Verdict: "not fit for a G06 decision packet yet"; no blocker; every defect fails closed. 6 major, 9 minor.

| # | Sev | Finding (short) | Handling | Where |
|---|---|---|---|---|
| 1 | major | gateway refusals unprefixed, so table keys `gateway.*` never match; FAILED always BUILD_FAILURE; no real NETWORK_TRANSIENT source | fixed: `pipeline.gateway_reason`; cancel-before-start → `provider.cancelled`; capture faults not `candidate.*` → `vcs.*` (UNCLASSIFIED). FAILED→BUILD_FAILURE and no transient source are packet limitations | `core/pipeline.py`; `test_pipeline.ReasonMapping` |
| 2 | major | `security.policy_violation` never published; infra errors labelled SECURITY | classification fixed in `67de58f` (INVALID non-integrity → UNCLASSIFIED; VCS faults → UNCLASSIFIED). The event half stayed an **open MAJOR** through pass 3 (the v1 topic is manifest-shaped). Closed after pass 3 by **TD-009** (recorded first, `7876a1b`) and its implementation (`80de86a`): v2 topic, published in the task's BLOCKED commit | `core/scheduler.py` `_fail`; `Lifecycle.test_security_findings_publish_policy_violation_in_the_same_commit`, `test_a_crash_in_a_security_commit_leaves_neither_event` |
| 3 | major | failure digest counts-only: different failures look identical | fixed: reason + sorted failing test ids from the trusted report (nonce control excluded). Implement digests stay reason-only: TD-003 O2 | `pipeline.verdict_digest`; `test_pipeline` |
| 4 | major | gate decision committed outside the task-outcome transaction | fixed: `facade.publish(tx=)`, `governor.decide_gate(tx=)`; stop intent checked inside the same transaction first | `scheduler._review`; `Rec01.test_a_crash_in_the_gate_commit_leaves_no_gate_event`, `Lifecycle.test_intent_landing_inside_the_review_step_prevents_the_gate` |
| 5 | major | REC-01 is a self-consistency check of task state only; "restart" tests nothing | strengthened: replay rebuilds run state and per-task state, revision, attempts, candidate; randomized clock advances, crashes inside commits, real database close/reopen. Oracle is still the durable store (no independent model): packet note | `tests/unit/test_scheduler.py` Rec01 |
| 6 | major | relay disconnect silent; stored ACK write-only; relay unwired | disconnect now signalled with a safe cursor (last sequence handed out); COM-026 resumes from the server-stored offset; laggard replays via the journal. Relay wiring and a client-readable offset are P10: packet limitation | `communication/relay.py`; `test_subscription` |
| 7 | minor | fence check vacuous (one holder) | packet note + P10 entry condition: TD-003 O3 | |
| 8 | minor | cancel edges (engine cancel; final-check reason) | engine cancel claim now needs the core's token (N3); final-check reason stays `final_suite_failed` for any non-PASS: packet note | |
| 9 | minor | run intents change the run revision with no event | packet note (TD-003 item 3 allows intent-only) | |
| 10 | minor | INITIALIZING run with stop intent opened first | fixed: stop intent and deadline checked before opening. The INITIALIZING→STOPPED edge exists in `specs/v060/state-machines.json`, but its spec guard is "preflight fails"; P06 extends that guard to a stop intent and a passed deadline (packet note) | `Lifecycle.test_cancel_before_open_stops_without_running` |
| 11 | minor | effects run under an expired lease | fixed: lease checked before the implement and the task-verify effect; post-effect fenced commit tested. Residual: an outcome discarded after the effect still leaves `candidate.created` and the Git ref (packet note) | `test_no_effect_under_an_expired_lease`, `test_a_lease_lost_during_an_effect_discards_the_outcome` |
| 12 | minor | `gateway.run` port not single-use | packet note | |
| 13 | minor | relay transient size unchecked; oversize evicts | fixed: size validated; unfittable transient evicts nothing; durables-full drops the transient without eviction | `test_transient_size_is_validated` |
| 14 | minor | subscription docstring over-claims | fixed | |
| 15 | minor | test gaps (R3 cancel during effect; COM-027 oracle) | packet note | |

## Pass 2 — on `67de58f` (fixes)
Verdict: four code majors fixed; no fix introduces an unsafe path. Finding 2 may be carried to the owner only as an open MAJOR; 3 and 7 are acceptable as notes (TD-003 O2, O3). New minors:

| # | Finding | Handling |
|---|---|---|
| N1 | mutant "gate decided after a stop intent" would survive (cancel test never reaches `_review`) | test added that commits the intent inside the review step |
| N2 | post-effect fence checks had no killing test; mutation text hit the new pre-check | test added for a lease lost during the implement and during the verify effect; mutations split into pre- and post-effect |
| N3 | engine `engineering.cancelled` claim decided a terminal CANCELLED | scheduler accepts a cancel only when the core's token is cancelled (`engine.cancel_claim_unconfirmed` → UNCLASSIFIED) |
| N4 | disconnect cursor could skip queued-not-taken events; weak test | cursor is now the last sequence handed out; test replays from it through the journal and reconnects |
| N5 | proof evidence predates the fixes, has no commit SHA | proof re-run on the final candidate `c15b301`; the evidence records `mtac_commit` and `code_tree_clean: true` |
| 11/13 partial | verify ran without lease pre-check; transient eviction when durables fill the queue | both fixed (see above) |

## Pass 3 — on `89bc59e`
Verdict: N1–N4, 11 and 13 fixed; no new unsafe path. **One MAJOR still open: finding 2** ("the definition-of-done line 'no open MAJOR' is not met"). New minors:

| # | Finding | Handling |
|---|---|---|
| b1 | committed proof evidence still the old one | regenerated on `c15b301` (see N5) |
| b2 | proof identity capture ignored Git's exit code; `tree_clean` named too broadly | refuses on a Git failure; field renamed `code_tree_clean` (src, tests, lab) (`af5d160`) |
| b3 | the legitimate cancel path (token cancelled during the effect → CANCELLED) has no test (R3 gap, finding 15) | packet note |

Corrections to the drafts were applied: O3 wording (lease checked before implement and task-verify effects only; `stale_fence` unreachable because the scheduler presents the fence it just read), row 10 guard wording, row 11 residual.

## After pass 3: finding 2 closed by TD-009
The AI team recorded **TD-009** (`7876a1b`) before coding: `security.policy_violation` moves to schema v2 (`kind` MANIFEST / CAPTURE / LAUNCH), one schema version (producers: the integrity guard for MANIFEST, the scheduler for CAPTURE/LAUNCH), published by the scheduler under the security-governor identity inside the same write transaction as the task's →BLOCKED (SECURITY) outcome. Implemented in `80de86a`. (TD-009 item 2 corrected after pass 4: v2 has two producers, the integrity guard for MANIFEST and the scheduler for CAPTURE/LAUNCH; one schema version, no v1 producer left.)

## Pass 4 — on `af5d160` (read-only, nothing run)
Verdict: **finding 2 CLOSED** by trace (conditional on FULL and the mutation run on `af5d160`, both now recorded). **No MAJOR open** against the P06 definition of done. TD-009 is an AI-team decision under MAC-APP-030 that changes a topic schema, not an owner decision. New minors (packet notes):

| # | Finding |
|---|---|
| p1 | the security identity is checked only at the first SECURITY outcome, not at construction (bootstrap always supplies it; latent) |
| p2 | the kind-to-field rule (manifest fields for MANIFEST, task fields for CAPTURE/LAUNCH) is a convention, not enforced by the schema; a `finding` over 128 characters aborts the commit (fails closed) |
| p3 | no stated rule for v1 events already in a journal (no in-repo reader breaks) |
| p4 | `run_id` set on the envelope for CAPTURE/LAUNCH, null for MANIFEST; task and attempt ids in the payload, unlike task events |
| p5 | "a v1-only reader resyncs" is covered only by the generic COM-028 test, not for this topic |


## After pass 4: mutation check
The valid mutation run (baseline passing) found one survivor, "task oracle not cumulative": no test could tell a cumulative task oracle from a per-task one, because the test rig gives every task the same reference. `c15b301` adds `Lifecycle.test_task_oracle_is_cumulative_over_accepted_tasks` (distinct references per task); `src/` is unchanged. Final run on `c15b301`: 19/19 killed, control survives (`MUTATION_P06.txt`). This test was not seen by the reviewer.

## After the owner's MAC-APP-031 ("ทำ W-2/W-4 ก่อน")
The owner held G06 open and asked for W-2 (fencing between scheduler workers) and W-4 (cancel-during-effect test, stronger REC-01) first. The AI team recorded TD-010 and TD-011 (`48462f2`) before the code (`092dffc`).

## Pass 5 — on `092dffc` (read-only, nothing run)
Verdict: **W-2 closed, W-4 closed; no blocker, no major.** Nine minors:

| # | Finding | Handling |
|---|---|---|
| m1 | a TESTING task (which keeps its lease when the run stops, TD-003 R1) could commit after another worker stopped the run | fixed in `a18b807` (TD-010 A1): a fenced commit requires an active run → `superseded`/`run_ended`; test `Workers.test_a_stop_by_another_worker_during_verification_discards_the_outcome`; model rule `after_run_end`; mutant added |
| m2 | the final FULL check holds no lease; two workers may both run it (the second commit fails closed) | open P10 condition (TD-010 A1) |
| m3 | lost races on unleased steps fail closed with different errors, not one `stale_revision` | TD-010 item 4 text corrected |
| m4 | two instances with the same worker id are separated only by the store owner lock | stated in TD-010 item 1 |
| m5 | "same worker resumes its attempt" holds only before the effect started; with the real pipeline the run then stops UNCLASSIFIED (fails closed) | caveat added to TD-010 item 1 (recovery is P08) |
| m6 | the model is an invariant checker, not an expected-outcome model; no rule for FULL-scope PASS before completion | TD-011 item 3 renamed "invariant model", gaps listed |
| m7 | the non-vacuity test covered 3 of 8 rules | fixed in `a18b807`: `Rec01.test_every_model_rule_fires` (hand-made journals) plus the gate half |
| m8 | `_promote` retries any BLOCKED task without hold, regardless of the last action (unreachable today) | open P10 condition (TD-010 A1) |
| m9 | cancel through the real engine/gateway/provider tree, and cancel during verification, not tested | open (P08) |

## Pass 6 — on `a18b807` (read-only, nothing run)
Verdict: **m1 and m7 fixed; the `run_ended` check cannot affect a single-worker path** (only `_implement` and `_test` use the guard, and a single worker's run cannot change state during an effect); texts accurate; **no MAJOR remains** against the P06 definition of done. Cosmetic: the "does not cover" paragraph omits run-state edge rules; the `_fenced` docstring does not mention `run_ended`.
