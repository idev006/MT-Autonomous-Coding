# WP-P05-05 evidence — acceptance design and the acceptance engine boundary

- **Branch:** `phase/P05-design`. The base is `e2f941f`; the commit is in the handover update.
- **Data:** synthetic only (the room-booking chain from WP-02 to WP-04 and the synthetic protected acceptance manifest from the P03 fixtures).
- **Live use:** none. No Codex run, no model call and no network. The acceptance engine in the tests is a deterministic stand-in. Owner decision 2 (live drafting) was not needed and stays open.
- **Requirements:**
  - INT-07 (design and acceptance mapping); the PLAN-01 check of gate G05;
  - blueprint §6 S18 (acceptance design);
  - MAC-APP-006 D (human-reviewed acceptance tests);
  - ROLE_CONTRACTS Planner/Architect ("approved requirements → ADR, DAG, acceptance proposal; no scope expansion");
  - the P03 protected ACCEPTANCE manifest (SEC-07, ADV-11), which the IntegrityGuard checks.

## What was built
| Item | Where | Behaviour |
|---|---|---|
| Acceptance design record | `domain/acceptance.py` `AcceptanceDesign`, `Criterion`, `OracleRef` | A typed, project-scoped, versioned record bound to:<ul><li>the active HG-02 freeze (seq **and** content hash);</li><li>one approved plan (id, version, content hash);</li><li>one approved ACCEPTANCE manifest (its hash).</li></ul>**Each criterion** states given, when and then for one requirement. It names the plan tasks it accepts (at least one) and cites one or more **oracle references**. An oracle reference is a file path relative to the manifest, a test id inside that file, and the file's SHA-256. The content hash covers every field, including each oracle's file hash, and does not depend on order. |
| Acceptance check | `blockers` | **Bindings:** `no_active_baseline`, `cross_project`, `baseline_changed`, `plan_changed`, `no_acceptance_manifest` (none, another kind, or another project), `manifest_changed`, `plan_not_approved`.<br>**Scope:** `excluded_requirement` (a PRD exclusion), `outside_baseline`.<br>**References:** `unknown_task`, `task_not_serving` (the task does not cite the criterion's requirement), `unknown_test_file` (not in the protected manifest), `test_file_changed` (the hash differs from the manifest).<br>**Coverage, both ways:** `requirement_without_criterion` (each baselined requirement has a criterion) and `task_without_criterion` (each plan task is accepted by a criterion). |
| Owner review (MAC-APP-006 D) | `approve`, `approved`, `revise` | **Only the owner approves the criteria** for use as an oracle. This works the same whether the owner wrote them or an engine proposed them. Approval is allowed only from DRAFT, is refused while blocked, and is bound to the version and content hash. `approved` stops counting when:<ul><li>the content changes;</li><li>the protected manifest changes;</li><li>the baseline is reopened;</li><li>the plan stops being approved.</li></ul>**Revise** (owner or agent, never SYSTEM) makes a new DRAFT version and drops the review. |
| Oracle per task and readiness | `task_oracles`, `ready_tasks` | `task_oracles` maps each task to the sorted oracle references that will check it (for the P06 run contract). `ready_tasks` is the plan's computed BACKLOG → READY eligibility. It adds `acceptance_not_approved` to every task until the owner has reviewed the acceptance design. This completes the "oracle-ready" part of the ready criteria that WP-04 deferred. |
| Acceptance engine boundary | `core/acceptance.py` | An ordinary `EnginePort` with one operation, `acceptance.propose` (schema 1).<ul><li>**The request** carries only:<ul><li>the approved plan's tasks;</li><li>the baselined requirements at their exact versions;</li><li>the **paths** of the protected test files.</li></ul>It is refused when there is no baseline, when the plan is not approved, is of another project or is bound to another freeze, or when there is no acceptance manifest for the project.</li><li>**`admit`** turns the result into DRAFT acceptance designs. The core sets the project, the baseline, plan and manifest references and the state. An oracle is proposed as [path, test id] only, and **the core binds the file hash from the approved manifest**, so an engine cannot cite a test outside the protected suite or pin a hash of its own.</li><li>**Refusals**, each per proposal:<ul><li>`not_an_acceptance_proposal`;</li><li>`claims_authority`: status, approval, version, revision, state, or a baseline, plan or manifest choice;</li><li>`unexpected_field`, `cross_project`, `malformed_proposal` (including an oracle carrying its own hash);</li><li>`unknown_test_file`;</li><li>`excluded_requirement` (reported before `outside_baseline`), `outside_baseline`;</li><li>`unknown_task`;</li><li>`engine_failed`.</li></ul></li><li>Coverage gaps are not refused. They stay as blockers on the DRAFT.</li></ul> |
| Storage | `sqlite_store.py` schema **v14**; `memory_store.py`; `ports/store.py` | `acceptance_version`: one row per revision, append-only (write-once triggers), with ordered revisions (trigger and store). A CHECK keeps an approval only on an APPROVED row. Bodies are canonical records. On read they are rebuilt, and the hash and the project are compared. Methods `acceptance_designs`, `put_acceptance` and the trusted-setup `register_acceptance`, in both stores. |

**Engineering decisions (delegated, shown for review):**
- **Oracles are bound by file hash, not only by name.** A change to a protected test file invalidates the acceptance design until it is revised and reviewed again. This adds to the IntegrityGuard check at run time; it does not replace it.
- **One review act covers the whole acceptance design,** not each criterion. The owner reviews the version that will be used. A criterion-by-criterion flag would add no behaviour, because any change makes a new version that needs review again.
- **Every plan task needs a criterion.** Otherwise a task could reach READY with no oracle to judge it.
- **Admission does not store anything.** Recording admitted designs is the caller's step in the design workflow (WP-07).

## Tests and results
- **New:** `tests/unit/test_acceptance.py`, **28 tests** (the 2 shared storage tests run on both stores):
  - construction: a well-formed design with order independence; 31 refusal cases; canonical round trip and malformed bodies;
  - blockers: none on the demo design; each binding; the scope rule (an exclusion is never also reported as outside the baseline); task and oracle references; coverage both ways;
  - owner review: binding to version and content; review stops counting on a content change, a forged approval, a changed manifest file or a baseline reopen; refusals; revise;
  - `task_oracles` merging the oracles of every criterion that accepts a task; `ready_tasks` with and without the owner's review;
  - engine boundary:
    - the request carries only the plan, the baselined needs and the test paths;
    - each of 10 precondition refusals;
    - admission as DRAFT with the manifest hash bound by the core;
    - admission against a baseline at seq 3 and a plan at version 2;
    - each of 21 refusal cases;
    - coverage gaps kept as DRAFT blockers;
    - engine failure;
    - admission preconditions;
  - storage on both stores: round trip with the latest revision winning, refusals and isolation;
  - SQLite only: append-only, ordered rows and the approval CHECK; altered or moved bodies detected; survives a restart.
- **FULL** on the working tree (`docs/evidence/P05/WP05_FULL_OUTPUT.txt`, SHA-256 `f2418f8d…`). Every suite exited 0; the known-gap check exited 1, as expected.

  | Suite | Run | Pass | Skip |
  |---|---|---|---|
  | Product | 767 | 766 | 1 |
  | Lab | 102 | 84 | 18 |
  | Specs | 24 | 24 | 0 |

- **Mutation check** (`docs/evidence/P05/WP05_MUTATION_OUTPUT.txt`, SHA-256 `bbfe36e6…`). Scratch copy; test `test_acceptance`.
  - **Run 1: 100/103 killed.** The 3 survivors were real test gaps:
    - `task_oracles` overwriting instead of merging (the two test criteria shared an oracle);
    - admission writing baseline seq 1 and plan version 1 (every test chain was at seq 1 and version 1).
  - Tests were added for each. **Run 2: 3/3 killed.**
  - The mutants covered:
    - every construction check and the canonical fields;
    - every blocker, owner review, revise and readiness rule;
    - every request precondition and admission refusal, and the core binding of oracle hashes;
    - the SQLite hash and project checks, order checks, order trigger, write-once trigger and latest-revision query;
    - the MemoryStore order and project filters.

## What this does not do
- **This is not the owner's review.** The fixtures use the synthetic reference `TEST-ACC`, which records no owner decision. Owner decision 1 (who reviews the G05 corpus labels and acceptance criteria, MAC-APP-006 D) comes with WP-08.
- **No facade or CLI yet:** commands to propose, revise and approve come in WP-P05-07.
- **No test is run here:** the oracle is named and hash-bound. Running it stays with the trusted verifier (P03) and task execution (P06).
- **No live engine:** a live engine needs owner decision 2 and its own batch approval.
- **The full trace graph and orphan report** is WP-P05-06.
- **Reviews:** AI self-review only (C-6).
