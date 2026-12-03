# WP-P05-04 evidence — plan: WBS, task DAG, backlog and the Planning engine boundary

- **Branch:** `phase/P05-design`. The base is `211b38e`; the commit is in the handover update.
- **Data:** synthetic only (the room-booking design chain from WP-02 and WP-03).
- **Live use:** none. No Codex run, no model call and no network. The Planning engine in the tests is a deterministic stand-in. Owner decision 2 (live drafting) was not needed and stays open.
- **Requirements:**
  - MAC-005 and INT-07; the PLAN-01 check of gate G05;
  - blueprint §6 S16/S17 (WBS, task DAG, backlog);
  - §4.1, the Planning engine "design/requirements → DAG task proposals; core validates scope and cycles";
  - ROLE_CONTRACTS Planner ("no scope expansion").

## What was built
| Item | Where | Behaviour |
|---|---|---|
| Plan record | `domain/plan.py` `Plan`, `WorkPackage`, `Task`, `ReadyCriteria`, `Estimate` | A typed, project-scoped, versioned record bound to the active HG-02 freeze (seq **and** content hash) and to one design (id, version, content hash).<ul><li>**WBS:** work packages with an optional parent.</li><li>**Tasks:** each belongs to a work package and names the baselined requirements and design elements it serves, and the tasks it depends on.</li><li>**Ready criteria** on every task: scope, test strategy, expected behaviour, authorized actions and a budget in minutes.</li><li>**Estimate** as a bound (low and high minutes), not a score. A budget below the upper bound is refused (`budget_below_estimate`), as is a task that depends on itself (`self_dependency`).</li></ul>The content hash covers every field and does not depend on order. |
| DAG | `dependency_cycles`, `topological_order` | Cycles are found with Tarjan's strongly connected components. The order is by dependency level, then by id, so it is deterministic. |
| Plan check (PLAN-01) | `blockers`, `scope_findings` | **Bindings:** `no_active_baseline`, `cross_project`, `baseline_changed`, `design_changed`, `design_not_approved`, `prd_changed`.<br>**Scope:** `excluded_requirement` (a PRD exclusion), `outside_baseline`, `unknown_element`, `element_not_serving` (the element does not serve the task's requirement).<br>**Structure:** `unknown_work_package`, `unknown_parent`, `wbs_cycle`, `empty_work_package`, `unknown_dependency`, `dependency_cycle`.<br>**Coverage, both ways:** `requirement_not_planned` (every baselined requirement has a task) and `element_not_planned` (every design element has a task). |
| Lifecycle | `revise`, `approve`, `approved` | **Approval is the owner's only,** from DRAFT, refused while blocked, and bound to the version and content hash. `approved` stops counting when the content changes, the design changes or loses its HG-03 approval, or the baseline is reopened. **Revise** (owner or agent, never SYSTEM) makes a new DRAFT version and drops any approval. |
| Backlog | `eligible_tasks` | Computed, not stored: which tasks could start now, with the reason for each that cannot — `plan_not_approved`, `already_done`, `requirement_not_approved`, `waiting_on_dependency`. Nothing here runs a task; executing the DAG is P06. |
| Planning engine boundary | `core/planning.py` | An ordinary `EnginePort` with one operation, `planning.propose` (schema 1).<ul><li>**The request** carries only the HG-03-approved design's elements and the baselined requirements at their exact versions. It is refused with no baseline, or a design that is not approved, of another project or bound to another freeze.</li><li>**`admit`** turns the result into DRAFT plans; the core sets the project, the baseline and design references and the state. It also requires the PRD to be the one the baseline froze.</li><li>**Refusals**, each per proposal: `not_a_plan_proposal`; `claims_authority` (status, approval, version, revision, state, or a baseline or design choice); `unexpected_field`, `cross_project`, `malformed_proposal`; **scope:** `excluded_requirement` (reported before `outside_baseline`), `outside_baseline`, `unknown_element`; **cycles:** `unknown_dependency`, `dependency_cycle`; `engine_failed`.</li></ul> |
| Storage | `sqlite_store.py` schema **v13**; `memory_store.py`; `ports/store.py` | `plan_version`: one row per revision, append-only (write-once triggers), with ordered revisions (trigger and store). A CHECK keeps an approval only on an APPROVED row. Bodies are canonical records, rebuilt on read with the hash and the project compared. Methods `plans`, `put_plan` and the trusted-setup `register_plan`, in both stores. |

**Engineering decisions (delegated, shown for review):**
- **The estimate is a bound in minutes,** and the budget must cover its upper bound. A model's point estimate or confidence score is not evidence (§5).
- **The backlog is computed, not stored.** A stored "ready" flag could go stale when a requirement or dependency changes.
- **Admission refuses scope and cycle faults outright** (§4.1 says the core validates them), but leaves coverage and WBS-shape findings as blockers on the DRAFT, to be fixed by revision before the owner approves.
- **The oracle-ready part of the ready criteria** (each task tied to an acceptance criterion) joins with the acceptance design in WP-P05-05.
- A self-loop condition in the cycle search was unreachable, since construction refuses self-dependencies, and was removed (the mutation check showed it).

## Tests and results
- **New:** `tests/unit/test_plan.py`, **28 tests** (26 methods; the 2 shared storage tests run on both stores):
  - construction: a well-formed plan and its refusals; canonical round trip;
  - DAG: level and id order; cycles found and refused, including one reached only through a task's second dependency;
  - blockers: none on the demo plan; bindings; the scope rule; the element trace; structure; coverage both ways;
  - lifecycle: owner approval bound to version and content, which stops counting on a content change or a baseline reopen; approval refusals; revise;
  - backlog: eligibility and each of its reasons, including an expired requirement approval;
  - engine boundary: the request carries only the approved design and baselined needs; admission as DRAFT; each refusal; engine failure; preconditions;
  - storage on both stores: round trip with the latest revision winning, and refusals;
  - SQLite only: append-only, ordered rows; altered or moved bodies detected; survives a restart.
- **FULL** on the working tree (`docs/evidence/P05/WP04_FULL_OUTPUT.txt`, SHA-256 `4ab41f71…`). Every suite exited 0; the known-gap check exited 1, as expected.

  | Suite | Run | Pass | Skip |
  |---|---|---|---|
  | Product | 739 | 738 | 1 |
  | Lab | 102 | 84 | 18 |
  | Specs | 24 | 24 | 0 |

- **Mutation check** (`docs/evidence/P05/WP04_MUTATION_OUTPUT.txt`, SHA-256 `46586ed3…`). Scratch copy; test `test_plan`. A mutant that never ends counts as killed by the harness timeout.
  - **Run 1: 84/89 killed.** The 5 survivors:
    - a cycle reached only through a task's second dependency;
    - the order of tasks on the same level;
    - two `planning_request` checks hidden by earlier checks (another project's design; an approved design on another freeze);
    - the unreachable self-loop condition, which was removed.
  - Tests were added for the first four. **Run 2: 5/5 killed.**

## What this does not do
- **No facade or CLI yet:** commands to propose, revise and approve a plan, and running the engine through the facade, come in WP-P05-07.
- **No execution:** the DAG and backlog are not run; that is P06.
- **No live engine:** needs owner decision 2 and its own batch approval.
- **The full trace graph and orphan report** is WP-P05-06.
- **Reviews:** AI self-review only (C-6).
