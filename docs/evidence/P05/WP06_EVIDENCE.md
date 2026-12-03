# WP-P05-06 evidence — trace engine and orphan check

- **Branch:** `phase/P05-design`. The base is `fee64e6`; the commit is in the handover update.
- **Data:** synthetic only (the room-booking chain from WP-02 to WP-05).
- **Live use:** none. No Codex run, no model call and no network. The check is deterministic over stored records.
- **Requirements:**
  - INT-08 (bidirectional trace and orphan check);
  - the TRACE-01 check of gate G05: "bidirectional trace, no orphans";
  - §9: "mandatory requirement traceability 100 %" and "unapproved business assumptions 0";
  - the P05 plan's rule: "Trace is a typed graph with fixed edge kinds … 'Orphan' has a written definition per node kind … Forward and backward closure are computed, not stored."

## What was built
| Item | Where | Behaviour |
|---|---|---|
| Trace graph | `domain/trace.py` `build`, `Graph`, `Node`, `Edge` | **14 node kinds:** brief span, intent item, stakeholder, objective, constraint, assumption, requirement, scope item, exclusion, ADR, design element, task, acceptance criterion and test.<br>**14 fixed edge kinds,** all pointing downstream:<ul><li>span CITES intent;</li><li>intent GROUNDS requirement or BRD element;</li><li>stakeholder HOLDS_STAKE objective;</li><li>objective MOTIVATES scope item;</li><li>requirement SCOPES scope item;</li><li>requirement EXCLUDED_BY exclusion;</li><li>requirement DECIDES ADR;</li><li>ADR INFORMS element;</li><li>requirement REALIZES element;</li><li>element IMPLEMENTED_BY task;</li><li>requirement PLANS task;</li><li>task ACCEPTED_BY criterion;</li><li>requirement SPECIFIES criterion;</li><li>criterion CHECKED_BY test.</li></ul>Each edge names the record version that asserts it (for example `plan:plan-main@2`). Only ACCEPTED ADRs are nodes. Nodes and edges sort deterministically. |
| Closure | `Graph.forward`, `Graph.backward` | Computed on demand, never stored. `forward` is everything downstream of a node; `backward` is everything it derives from. For example, a brief span reaches the protected test, and the test traces back to the span, intent item, requirement, element, ADR and task. |
| Stale edges | `_stale` → `stale_edge` | A reference to a version that is no longer current:<ul><li>BRD or baseline → intent model;</li><li>PRD or baseline → BRD;</li><li>baseline → PRD;</li><li>baseline → each requirement version;</li><li>design, plan and acceptance design → baseline (seq **and** hash);</li><li>plan → design;</li><li>acceptance design → plan and → manifest;</li><li>element → an ADR that is SUPERSEDED or REJECTED;</li><li>oracle → a test file whose hash changed.</li></ul> |
| References and scope | `build` | <ul><li>`unknown_reference`: a cited node that does not exist. It is not reported when the whole target record is missing; that record is already `missing_record`.</li><li>`excluded_requirement`, reported before `outside_baseline`, for scope items, ADRs, elements, tasks and criteria.</li><li>`missing_record`, `cross_project`: a foreign record is reported and left out of the graph.</li></ul> |
| Orphan rule per node kind | `ORPHANS`, `orphans` | Written as data: each node kind lists the neighbour it must have.<ul><li>**Requirement**, only if baselined: `requirement_without_intent`, `_scope`, `_element`, `_task`, `_criterion`;</li><li>**Stakeholder:** `stakeholder_without_objective`;</li><li>**Objective:** `objective_without_stakeholder`, `objective_without_scope`;</li><li>**Scope item:** `scope_without_requirement`;</li><li>**Accepted ADR:** `adr_without_requirement`;</li><li>**Design element:** `element_without_requirement`, `element_without_task`;</li><li>**Task:** `task_without_requirement`, `task_without_criterion`;</li><li>**Criterion:** `criterion_without_requirement`, `criterion_without_test`;</li><li>**Assumption:** `undecided_assumption`. This is §9's "unapproved business assumptions 0".</li></ul>An excluded requirement is a node, linked to its exclusion, but never an orphan. |
| `trace.check` | `check` → `TraceReport` | The sorted findings, plus:<ul><li>**the fixed denominator:** the number of requirements in the active baseline;</li><li>**traced:** how many of those have no finding about them;</li><li>node counts per kind and the edge count.</li></ul>`ok` requires no findings, traced equal to total, and a total above 0. |
| Over the store | `core/trace.py` `trace_check` | Reads in one read transaction:<ul><li>the active baseline;</li><li>the intent snapshot it froze;</li><li>the current versions of the BRD and PRD it names, so a newer version shows as a stale edge;</li><li>the current requirements and ADRs;</li><li>the project's design, plan and acceptance design;</li><li>the ACCEPTANCE manifest.</li></ul>More than one design, plan or acceptance design is `ambiguous_record`: each is reported and none is guessed. No provider, clock or network takes part. |

**Engineering decisions (delegated, shown for review):**
- **Requirement nodes are the baselined ones.** A requirement cited anywhere else is a scope finding. An excluded requirement is a node only so the exclusion edge exists.
- **Some defects cannot reach the trace check, because a record with them cannot be built.** The trace keeps the rule for each anyway, as a second line:
  - **an objective without a measure:** refused at construction (BA-01, WP-01);
  - **an objective naming an unknown stakeholder:** refused at construction;
  - **an ADR without alternatives:** fewer than two options is refused at construction (WP-03).

  The G05 corpus (WP-08) seeds these defects at the point where they are refused.
- **Exactly one design, plan and acceptance design per project for now.** P05 designs one synthetic project. Several designs per baseline would need a selection rule. That rule would come with the workflow (WP-07) if it is needed.

## Tests and results
- **New:** `tests/unit/test_trace.py`, **33 tests** (the 6 shared store tests run on both stores):
  - graph: the demo chain traces with no finding (1/1 traced, 24 edges, every edge kind but EXCLUDED_BY in use, each edge naming its record version); closure both ways; the check is deterministic whatever the record order; snapshot construction; `ok` needs a denominator;
  - records: each missing record; nothing recorded; each foreign record reported and left out (a foreign design or plan adds no node);
  - stale edges: each upstream version (intent model, BRD, PRD, requirement, including a requirement changed at the same version and one re-versioned with the same hash) and each downstream version (a later baseline, a forged seq or hash, a newer design or plan, a changed or extended manifest, a superseded or rejected ADR);
  - references and scope: each unknown reference; no unknown reference when the whole target record is missing; exclusion before outside-baseline for ADRs, elements, tasks and criteria; an excluded requirement is a node but never an orphan;
  - orphans: each rule per node kind, including a baselined requirement with no edge at all, an undecided assumption and a decided one;
  - over the store: the recorded chain traces; an empty project; more than one plan or acceptance design is ambiguous, not guessed; only the BRD the baseline names is read; a newer BRD version is stale; a reopened baseline has nothing to trace.
- **FULL** on the working tree (`docs/evidence/P05/WP06_FULL_OUTPUT.txt`, SHA-256 `f8d3e03a…`). Every suite exited 0; the known-gap check exited 1, as expected.

  | Suite | Run | Pass | Skip |
  |---|---|---|---|
  | Product | 800 | 799 | 1 |
  | Lab | 102 | 84 | 18 |
  | Specs | 24 | 24 | 0 |

- **Mutation check** (`docs/evidence/P05/WP06_MUTATION_OUTPUT.txt`, SHA-256 `619593c5…`). Scratch copy; test `test_trace`.
  - **Run 1: 72/81 killed.** The 9 survivors were real test gaps:
    - a foreign record kept in the graph;
    - requirement staleness checked by version only or by hash only;
    - a design's baseline checked by hash only;
    - requirement nodes added only through edges;
    - an unknown-reference finding when only the design is missing;
    - non-accepted ADRs as nodes;
    - a stale requirement still counted as traced;
    - the store reading any BRD instead of the one the baseline names.
  - Tests were added for each. **Run 2: 9/9 killed.**
  - Before run 1, a guard that could not be reached was removed: the closure re-reaching its start node, which cannot happen in an acyclic graph.
  - The mutants covered:
    - closure direction and order;
    - `ok`;
    - every record, stale-edge, scope and reference check;
    - every edge kind and the edge record label;
    - every orphan rule direction and kind filter;
    - the assumption rule;
    - the coverage count;
    - the snapshot checks;
    - the store loading (ambiguity, BRD selection, intent snapshot).

## What this does not do
- **No gate decision:** the G05 suite and corpus are WP-08, and the decision packet is WP-09.
- **No facade, CLI or Markdown view yet** (WP-07).
- **Reviews:** AI self-review only (C-6).
