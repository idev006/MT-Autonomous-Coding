# WP-P05-08 evidence — G05 corpus and suite

- **Branch:** `phase/P05-design`. The base is `6c85b2a`. Commits: `e6fa80a` (first corpus), `e085cfb` (first label review), `55ce83e` (rework after review 2), `16009a7` (review 3 recorded), `b593f15` (rework 2 after review 3), `4a10316` (review 4 recorded), and owner decision 1 (MAC-APP-022), which is in the handover update.
- **Data:** synthetic only. Two seeded projects: room booking (the WP-02 to WP-06 chain) and a small library.
- **Live use:** none. No Codex or Claude run, no model call through MTAC, and no network.
- **Requirements:**
  - the G05 row of TEST_PLAN_ALL_DIMENSIONS (D15, BA-01, PLAN-01, TRACE-01; "bidirectional trace, no orphans");
  - RTM INT-06, INT-07, INT-08, MAC-005 and MAC-002 (TRACE-01, frozen baseline);
  - the P05 plan row WP-P05-08;
  - blueprint §9 and §10 (fixed denominators, seeded defects, human-labelled cases).
- **Label review:** **`OWNER_EXCEPTION`** (P05 owner decision 1, MAC-APP-022). The labels and expected results were written by the AI and reviewed by AI only, four times (see `WP08_LABEL_REVIEW.md`; review 4 by Fable 5.2, blind: CORRECT 61, CONCERN 6, WRONG 0). The owner accepted these reviews in place of the human review MAC-APP-006 D requires, without fixing the six concerns of review 4. No person reviewed the labels; G05 carries this as a limitation.

## What was built
| Item | Where | Behaviour |
|---|---|---|
| Corpus | `tests/g05/corpus.json` (format `mtac-g05-corpus-1`, SHA-256 `258e1041…` as stored in Git, LF line ends) | <ul><li>**Bases:** two complete synthetic designs: intent model, requirements, interview, BRD, PRD, ADRs, design, plan, acceptance design and the protected acceptance test files.</li><li>**67 cases** with fixed denominators: BA-01 16, PLAN-01 23, TRACE-01 28. Five are pass cases; 62 seed one defect each.</li><li>**Filing rule** (stated in the harness and the sheet): BA-01 = the BRD's own rules; PLAN-01 = the approved scope (PRD) and the ADRs, design, plan and acceptance design built in it, their coverage, and owner-only approval; TRACE-01 = links between records, the frozen baseline (freeze readiness, freeze, reopen, staleness after a change, MAC-002), cross-project edges and the gates.</li><li>A case seeds its defect as edits to the base records, steps left out (`skip`), or steps added before HG-03 (`extra`): record, revise, approve (as the owner, or as an agent), transition (as the owner, or as an agent), reopen, `manifest` (re-register the protected test files), and, for a governed change through HG-08, `requirement` (a new statement), `decide` (move it along its states) and `freeze` (HG-02 again).</li><li>A case may run another base first, as the project `other` in the same store, complete through HG-03. Its records keep their ids, so a record can cite an id that exists only in the other project.</li><li>References between records are tokens the harness resolves from the store just before it sends a record, as a client would.</li><li>Each defect case has a label and the exact expected result: the refused step, the refusal code, every `details` pair, and the trace findings the defect adds (below). A pass case must reach APPROVED with a clean trace.</li><li>The review state is in the corpus: `OWNER_EXCEPTION`, with the decision, the reviewers (AI only) and the record `docs/ssot/APPROVAL_REGISTER.md MAC-APP-022`. The loader refuses an exception without a record; the report and the sheet print it, and the sheet prints the corpus SHA-256 as stored in Git.</li></ul> |
| Harness | `tests/g05/harness.py` | <ul><li>Runs each case through the real core (the WP-07a and WP-07b facade topics) on a fresh SQLite state.</li><li>Every case runs the same named steps: intake, BRD, PRD, freeze, HG-02, ADRs, design, plan, acceptance, extra steps, HG-03, then a `design.trace` query. The run stops at the first refused step.</li><li>**The trace check is observed on every case.** For a stopped case, a clean reference run of the same base, with nothing seeded, stops before the same step. The trace findings the defect adds are the difference. For a step the case added, the reference stops before HG-03. Without this, only record blockers would be seen, because they stop most defects before HG-03.</li><li>**Loader:** refuses a corpus whose format, review state, bases, denominators, ids, suites, labels, other project, edits, extra steps or expectations are unsound.</li><li>**Invariants on every case:** no internal failure; a refused step changes nothing; the other project is set up without a refusal and does not change; the clean reference is not refused; a stopped case never reaches APPROVED; an APPROVED design has a clean trace.</li><li>**Thresholds:** every case matches its label and no invariant is broken. This implies detection 100 % and clean passes 100 %; both are reported.</li><li>`--review-sheet` prints one section per case: the label, every seeded change **with its value**, and the expected result.</li></ul> |
| Parser fix | `domain/intent.py`, `business.py`, `product.py`, `architecture.py` (ADR and design), `plan.py`, `acceptance.py` | Each canonical-form parser passes the record's own refusal through unchanged, instead of replacing it with `malformed_*`. |
| Refusal subject | `core/facade.py` `_refusal` | A refusal without findings now carries the field it is about as one `details` pair, (subject, reason), when the rule named a field. The subject is a field name, never a value, and must match the same pattern as finding subjects. Before, a blank measure and a blank target gave identical replies. |

**The plan's defect list and where each is seeded:**

| Plan defect | Case(s) |
|---|---|
| orphan requirement | `plan-orphan-requirement`, `plan-requirement-not-designed`, `trace-requirement-without-criterion` |
| orphan task | `plan-orphan-task`, `trace-task-without-criterion` |
| invented feature | `plan-invented-feature`, `plan-design-invented-feature` |
| task on an exclusion | `plan-task-on-exclusion` (also `plan-adr-on-excluded-requirement`, `trace-criterion-on-excluded-requirement`) |
| cycle | `plan-dependency-cycle`, `plan-wbs-cycle` |
| stale edge | `trace-stale-adr-superseded`, `trace-stale-design-revised`, `trace-plan-revised-after-acceptance`, `trace-manifest-changed-after-approval`, `trace-test-file-changed`, `trace-reopen-after-approval`, `trace-stale-baseline-after-change` (the MAC-002 change loop: reopen, revise a requirement, re-freeze; positive: `pass-library-baseline-change`) |
| unapproved assumption | `ba-unapproved-assumption`, `ba-rejected-assumption`, `ba-hypothesis-unconfirmed` (positive: `pass-booking-decided`) |
| objective without measure or stakeholder | `ba-objective-without-measure`, `-target`, `-stakeholder`, `-unknown-stakeholder` |
| ADR without alternatives | `plan-adr-without-alternatives` |
| cross-project edge | `trace-cross-project-requirement`, `trace-cross-project-element`, `trace-cross-project-test` (records cite ids that exist only in another project, which is fully set up); `trace-cross-project-claim` (a record claiming another project) |

The review sheet lists all 67.

**Engineering decisions (delegated, shown for review):**
- **Exact expectations, including the trace.** A defect case matches only if the step, code, every `details` pair and the trace findings it adds are exactly as recorded.
- **Clean reference instead of full trace lists.** The full trace of a stopped project also reports everything that is simply not recorded yet. Comparing with the clean base at the same point keeps only what the defect causes.
- **The refusal subject in `details`.** This is additive to the MT-CP error `{code, retryable, safe_message}`; the protocol document was not changed. It is the same field used for blocked findings since the WP-07a follow-up. No value is ever echoed: a subject that is not a field-name pattern is dropped.
- **How expectations were set.** Each case was run, and the observed result was checked against what its label says before it was written down. Mismatches were investigated in the code, not copied. In the rework, the first seed of `ba-rejected-assumption` reached APPROVED. The rule (`business.py` `blockers`) applies only to a confirmed hypothesis whose items the owner rejected, not to an explicit brief statement, so the seed was wrong, not the rule. It was re-seeded on an inferred item.
- **Trusted setup in the harness.** The ACCEPTANCE manifest, also when a case replaces it, is registered directly in the store, as the trusted manifest authority would. Approval and decision refs are the synthetic `TEST-G05`, which records no owner decision.
- **The generator is not committed.** `corpus.json` is the reviewed artifact; it was built by a scratch script.

## Tests and results
- **Suite** (`docs/evidence/P05/WP08_SUITE_OUTPUT.txt`, SHA-256 `79401581…`), command `.venv/Scripts/python.exe -m tests.g05.harness`, exit 0:

  | Measure | Result |
  |---|---|
  | BA-01 matched | 16/16 |
  | PLAN-01 matched | 23/23 |
  | TRACE-01 matched | 28/28 |
  | Defects stopped before APPROVED | 62/62 |
  | Pass cases APPROVED with a clean trace | 5/5 |
  | Trace coverage of pass cases (baselined requirements) | 8/8 |
  | Invariant violations | 0 |

  Thresholds: PASS. Label review: owner exception (MAC-APP-022), printed by the report.
- **Label review sheet:** `docs/evidence/P05/WP08_LABEL_REVIEW_SHEET.md` (SHA-256 `d2b50568…`).
- **New:** `tests/unit/test_g05_corpus.py`, **33 tests**:
  - the corpus meets every threshold; each suite is at its denominator; detection and coverage; every defect stops before approval; the plan's defects are present; the review state (the owner exception and its record; a PENDING corpus is still reported as not G05 evidence on its own); report and review sheet (every seeded value shown);
  - the loader refuses an unsound format, review (including an exception without its record), base, denominator, id, suite, label, other project, skip, extra step, expectation (including the trace) or edit;
  - edits by path and by element id; unknown ids, steps and tokens; `retarget`;
  - the harness is not vacuous: a wrong code, step, finding list or trace expectation; a defect labelled as a pass; a pass that is not approved; one wrong label failing the suite; a suite without a pass or a defect; a refused step that changes state; an internal failure; APPROVED after a stop or with findings; a refused clean reference; a refused or changed other project are each detected; the clean reference stops before the same step; `--review-sheet` works through a real pipe (a Windows pipe defaults to cp1252, and the sheet has Thai text; this crashed once during the rework and was fixed);
  - the change loop freezes a new baseline (freeze, reopen, freeze; the revised statement is approved; the hashes differ), and its stale case adds exactly the three stale edges; an agent's transition is denied, while the same transition by the owner reaches APPROVED.
- `test_design_workflow.py`: the refusal-reply test now covers the subject pair, a refusal with no field, and a subject that is not a field name.
- **FULL** on the working tree after owner decision 1 (`docs/evidence/P05/WP08_FULL_OUTPUT.txt`, SHA-256 `d868e2d0…`). Every suite exited 0; the known-gap check exited 1, as expected.
  - **A first run on the same tree failed two timing tests and was not kept as evidence:** lab `test_job_sampler` `test_sampler_sees_cpu_memory_members` (0.391 not greater than 0.5) and product `test_config` `test_concurrent_writers_lose_no_update` (15 != 20: the writer threads hit their 60-second join timeout). That run took about twice the usual time (lab 183 s, product 572 s, against 82 s and 291 s in the re-run), so the machine was under load. Neither test nor its code was changed in this work. The re-run, with nothing changed, passed.

  | Suite | Run | Pass | Skip |
  |---|---|---|---|
  | Product | 934 | 933 | 1 |
  | Lab | 102 | 84 | 18 |
  | Specs | 24 | 24 | 0 |

- **Mutation check** (`docs/evidence/P05/WP08_MUTATION_OUTPUT.txt`, SHA-256 `26d2ef28…`). Scratch copy; warnings are errors.
  - **Run 1: 27/30 killed** (the first corpus). There were 2 real gaps: the PRD and acceptance parser pass-through, and two cases were added. There was 1 repeated check, `detected == len(defects)`, which was removed together with `clean == len(passes)`.
  - **Run 2: 3/3 killed.**
  - **Run 3 (the rework): 16/17 killed.** The one mutant left did not apply: its pattern (the trace comparison in `matches`) was written wrongly. It is in run 4. It covered the refusal subject and its pattern check, the trace comparison, the clean reference (its stop, its step choice, its difference and its refusal check), the other project (setup, refusal check, change check and id tags), `retarget`, the manifest and agent extra steps, and the loader's new checks.
  - **Run 4: 2/2 killed:** the trace comparison mutant with its pattern corrected, and the UTF-8 output fix.
  - **Run 5 (rework 2): 7/7 killed:** the new extra steps (the requirement statement, the requirement step itself, the decided state, the requirement revision, the freeze step), the agent transition, and the loader's list of extra steps. The scratch copy was taken before the last two label rewordings (labels only; no expectation changed).

## What this does not do
- **No G05 decision.** The decision packet is WP-09.
- **No human label review.** The owner accepted the AI reviews as an exception (MAC-APP-022). The six concerns of review 4 are open: two label wordings (`trace-freeze-not-ready`, `plan-adr-on-excluded-requirement`, and the unexplained `criterion_without_requirement` of `trace-criterion-on-excluded-requirement`), three filings, and `plan-agent-approves`, which shows the transport role check rather than the owner-only rule. Its ranked gaps are open too (baseline immutability without a reopen, freeze preconditions, forged bindings and the rest in `WP08_LABEL_REVIEW.md`).
- **The corpus is synthetic and small.** Two projects and 61 cases show that each listed defect is stopped, not that every real-world defect would be.
- **Not covered:**
  - two recorded intent snapshots (`intent_model_changed` looks unreachable through the workflow, which looks the model up by the BRD's hash);
  - `ambiguous_record`;
  - the trace's `task_without_requirement` rule with an active baseline (an orphan task is refused when the plan is recorded; the rule is seen only after a reopen);
  - before the HG-02 freeze there is no active baseline and the trace starts from it, so "trace adds: none" on those cases says nothing;
  - most cross-project cases reuse ids rather than the other project's real versions (one uses its real file hash);
  - the invariants compare the project revision and the event sequence only, and the clean reference does not leave out a case's skipped steps.
- **Approval refs in the corpus are synthetic.** `TEST-G05` records no owner decision.
- **Reviews:** AI only (C-6). See `WP08_LABEL_REVIEW.md`.
