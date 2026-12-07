# WP-P05-08 evidence — G05 corpus and suite

- **Branch:** `phase/P05-design`. The base is `6c85b2a`; the commit is in the handover update.
- **Data:** synthetic only. Two seeded projects: room booking (the WP-02 to WP-06 chain) and a small library.
- **Live use:** none. No Codex or Claude run, no model call and no network.
- **Requirements:**
  - the G05 row of TEST_PLAN_ALL_DIMENSIONS (D15, BA-01, PLAN-01, TRACE-01; "bidirectional trace, no orphans");
  - the P05 plan row WP-P05-08;
  - blueprint §9 and §10 (fixed denominators, seeded defects, human-labelled cases).
- **Label review:** **PENDING.** The labels and expected results were written by the AI. Their review is P05 owner decision 1 (MAC-APP-006 D), not yet taken. Until it is, this run is not G05 evidence on its own, and the report says so.

## What was built
| Item | Where | Behaviour |
|---|---|---|
| Corpus | `tests/g05/corpus.json` (format `mtac-g05-corpus-1`, SHA-256 `70307f1b…`) | <ul><li>**Bases:** two complete synthetic designs: intent model, requirements, interview, BRD, PRD, ADRs, design, plan, acceptance design and the protected acceptance test files.</li><li>**47 cases** with fixed denominators: BA-01 12, PLAN-01 16, TRACE-01 19. Two are pass cases (`pass-booking`, `pass-library`); 45 seed one defect each.</li><li>A case seeds its defect as edits to the base records, steps left out (`skip`) or steps added before HG-03 (`extra`).</li><li>References between records are tokens the harness resolves from the store just before it sends a record, as a client would: the intent hash, the current version of a record, the active baseline, the manifest and a test file's hash.</li><li>Each case has a label (what must happen) and the exact expected result: the refused step, the refusal code and every finding; or, for a pass case, APPROVED with a clean trace.</li><li>The review state is in the corpus: `PENDING`, decision "P05 owner decision 1 (MAC-APP-006 D): not yet taken", reviewer "none yet".</li></ul> |
| Harness | `tests/g05/harness.py` | <ul><li>Runs each case through the real core: the WP-07a and WP-07b facade topics, on a fresh SQLite state per case.</li><li>Every case runs the same named steps: intake, BRD, PRD, freeze, HG-02, ADRs, design, plan, acceptance, extra steps, HG-03, then a `design.trace` query. The run stops at the first refused step.</li><li>**Loader:** refuses a corpus whose format, review state, bases, denominators, ids, suites, labels, edits, extra steps or expectations are unsound.</li><li>**Invariants on every case:** no internal failure; a refused step changes nothing (project revision and event stream); a stopped case never reaches APPROVED; an APPROVED design has a clean trace.</li><li>**Thresholds:** every case matches its label and no invariant is broken. This implies detection 100 % and clean passes 100 %; both are reported.</li><li>`python -m tests.g05.harness` prints the report and exits 0 only when the thresholds hold. `--review-sheet` prints the label review sheet.</li></ul> |
| Parser fix | `domain/intent.py`, `business.py`, `product.py`, `architecture.py` (ADR and design), `plan.py`, `acceptance.py` | Each canonical-form parser now passes the record's own refusal through unchanged. Before, a `DomainError` from the record (for example `alternatives_required` or `scope_required`) was caught as a `ValueError` and replaced by `malformed_*`, so the corpus could not see which rule refused. Two existing tests were updated to the specific reason. |

**The plan's defect list and where each is seeded:**

| Plan defect | Case(s) | Result |
|---|---|---|
| orphan requirement | `plan-orphan-requirement`, `trace-requirement-without-criterion`, `plan-requirement-not-designed` | `requirement_not_planned`, `requirement_without_criterion`, `requirement_not_designed` |
| orphan task | `plan-orphan-task`, `trace-task-without-criterion` | refused when recorded (`invalid_trace`); `task_without_criterion` |
| invented feature | `plan-invented-feature`, `plan-design-invented-feature` | `outside_baseline` |
| task on an exclusion | `plan-task-on-exclusion` | `excluded_requirement` |
| cycle | `plan-dependency-cycle`, `plan-wbs-cycle` | `dependency_cycle`, `wbs_cycle` |
| stale edge | `trace-stale-adr-superseded`, `trace-stale-design-revised` | HG-03 refused with `stale_edge` |
| unapproved assumption | `ba-unapproved-assumption`, `ba-hypothesis-unconfirmed` | `undecided_assumption`, `unconfirmed_hypothesis` |
| objective without measure or stakeholder | `ba-objective-without-measure`, `-target`, `-stakeholder`, `-unknown-stakeholder` | refused when recorded |
| ADR without alternatives | `plan-adr-without-alternatives` | `alternatives_required` |
| cross-project edge | `plan-cross-project`, `trace-acceptance-cross-project` | `cross_project` |

The rest cover BRD, PRD, design, acceptance, freeze and HG-03 rules (the review sheet lists all 47).

**Engineering decisions (delegated, shown for review):**
- **Exact expectations.** A case matches only if the refused step, the code and the full finding list are exactly as labelled. A defect that is stopped for another reason is a mismatch.
- **How the expectations were set.** Each case was run, and each observed refusal was checked against what its label says before it was written down. Two cases needed attention:
  - `trace-requirement-without-criterion`: removing the criterion of `r-return` leaves its task without a criterion, so the edit moves the task to the remaining criterion. That criterion then accepts a task that does not serve its requirement, a second finding (`task_not_serving`). The label says so.
  - `trace-stale-adr-superseded`: superseding the ADR after approval also leaves the design, plan and acceptance unapproved, so HG-03 lists those with the stale edge.
- **Two cases added after the first mutation run:** `trace-prd-without-scope` (`scope_required`) and `trace-criterion-without-oracle` (`oracle_required`). They are real G05 defects, and they test the PRD and acceptance parser fix. TRACE-01 went from 17 to 19. The denominators are fixed before the owner's review, not after.
- **Trusted setup in the harness.** The ACCEPTANCE manifest is registered directly in the store, as the trusted manifest authority would. Approval refs are the synthetic `TEST-G05`, which records no owner decision.
- **The generator is not committed.** `corpus.json` is the reviewed artifact. It was built by a scratch script; review and future changes apply to the JSON itself.

## Tests and results
- **Suite** (`docs/evidence/P05/WP08_SUITE_OUTPUT.txt`, SHA-256 `4264d77d…`), command `.venv/Scripts/python.exe -m tests.g05.harness`, exit 0:

  | Measure | Result |
  |---|---|
  | BA-01 matched | 12/12 |
  | PLAN-01 matched | 16/16 |
  | TRACE-01 matched | 19/19 |
  | Defects stopped before APPROVED | 45/45 |
  | Pass cases APPROVED with a clean trace | 2/2 |
  | Trace coverage of pass cases (baselined requirements) | 3/3 |
  | Invariant violations | 0 |

  Thresholds: PASS. Label review: PENDING.
- **Label review sheet:** `docs/evidence/P05/WP08_LABEL_REVIEW_SHEET.md` (SHA-256 `11c05cdd…`). One row per case: label, what was seeded and the expected result.
- **New:** `tests/unit/test_g05_corpus.py`, **25 tests**:
  - the corpus meets every threshold; each suite is at its denominator; detection and coverage; every defect stops before approval; the plan's defects are present; the review state is recorded; report and review sheet;
  - the loader refuses an unsound format, review, base, denominator, id, suite, label, skip, extra step, expectation or edit;
  - edits by path and by element id, the base left unchanged, unknown ids, steps and tokens refused;
  - the harness is not vacuous: a wrong code, step or finding list, a defect labelled as a pass, a pass that is not approved, one wrong label failing the suite, a suite without a pass or a defect, a refused step that changes state, an internal failure, and an APPROVED state after a stop or with findings are each detected.
- **FULL** on the working tree (`docs/evidence/P05/WP08_FULL_OUTPUT.txt`, SHA-256 `bb3dfa13…`). Every suite exited 0; the known-gap check exited 1, as expected.

  | Suite | Run | Pass | Skip |
  |---|---|---|---|
  | Product | 926 | 925 | 1 |
  | Lab | 102 | 84 | 18 |
  | Specs | 24 | 24 | 0 |

- **Mutation check** (`docs/evidence/P05/WP08_MUTATION_OUTPUT.txt`, SHA-256 `384caa10…`). Scratch copy; tests `test_g05_corpus` (plus `test_design_workflow` and `test_intake_workflow` for the parsers); warnings are errors.
  - **Run 1: 27/30 killed.** The survivors:
    - **2 real gaps:** the PRD and acceptance parsers' pass-through. No case had a PRD or acceptance design refused by the record itself. The two cases above were added.
    - **1 check that repeated another:** `detected == len(defects)` in the thresholds. It follows from every row matching plus the invariants. It was removed, and so was `clean == len(passes)`, which follows in the same way. Both counts are still reported.
  - **Run 2: 3/3 killed.** This covered the two parser mutants and the remaining `not broken` threshold.
  - The mutants covered: each parser's pass-through; each loader check; edits by id and the copy of the base; unknown steps and tokens; each invariant; the exact match of step, code and findings; the pass-case conditions; and each threshold term.

## Label review by the AI (owner request, 2026-12-07)
- The owner answered decision 1 with "คุณดำเนินการตรวจสอบ" ("you carry out the review"). The record is `docs/evidence/P05/WP08_LABEL_REVIEW.md`.
- **Result:** 39 labels were correct; 8 were reworded so that each explains every expected finding and claims no more than the case shows. No expected result changed, and the suite still matches 47/47.
- **The review state stays PENDING.** The reviewer is the model that wrote the labels, so it is not the human review of MAC-APP-006 D. Accepting it in its place is an owner exception (as in MAC-APP-019), and has not been granted.
- The suite output, review sheet and FULL output above were regenerated after the rewording.

## What this does not do
- **No G05 decision.** The label review is pending (owner decision 1), and the decision packet is WP-09.
- **The corpus is synthetic and small.** Two projects, 47 cases. It shows that each listed defect is stopped, not that every real-world defect would be.
- **Approval refs in the corpus are synthetic.** `TEST-G05` records no owner decision.
- **Reviews:** AI self-review only (C-6).
