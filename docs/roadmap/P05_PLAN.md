# P05 — Product and architecture: work packages

- **Phase:** P05, after G04 PASS (offline, synthetic) with R-1..R-6 (MAC-APP-020).
- **Branch:** `phase/P05-design`, from `0557dba`. G04 code candidate: `552e30a`.
- **Data:** synthetic only.
- **Exit gate G05:** "approved design/backlog" (ACCEPTANCE_CRITERIA); "G05 design accepted" (MASTER_BLUEPRINT §10).
  - **Suites** (TEST_PLAN_ALL_DIMENSIONS, G05 row: D15): BA-01, PLAN-01, TRACE-01.
  - **Threshold:** bidirectional trace, no orphans. Denominators are fixed before the run (§9: "mandatory requirement traceability 100 %", "unapproved business assumptions 0").
  - **RTM rows:**
    - INT-06 (BA-01 objectives and stakeholders);
    - INT-07 (PLAN-01 design and acceptance mapping);
    - INT-08 (TRACE-01 bidirectional and orphan check; G07 also);
    - MAC-005 (PLAN-01 approved scope).
  - **Carried in:** G03 C-4 TRACE-01 PARTIAL. The core does not re-check requirement baselines at run start, and the SSOT manifest is not bound in the contract.
- **Binding constraints:**
  - G01 (MAC-APP-008), G02 (MAC-APP-012), G03 (MAC-APP-017: C-2..C-7; C-1 met, MAC-APP-018), G04 (MAC-APP-020: R-1..R-6);
  - supervised synthetic work only; no unattended runs;
  - each live batch needs explicit owner approval; stop on the first provider 401;
  - human-reviewed acceptance tests (MAC-APP-006 D);
  - no merge to main, release or deployment.

This is a derived plan, not new scope. Contracts come from:
- blueprint §4.1 (engine table: Architecture "approved needs → design/ADR alternatives, cannot change baseline"; Planning "design/requirements → DAG task proposals, core validates scope and cycles");
- §6 (S07 alternatives, S08 BRD, S09 PRD, S10 baseline, S11 ADR/design, S15–S18 plan, WBS, backlog, acceptance design; HG-02, HG-03, HG-08);
- §7 (project and task states, the frozen run contract);
- ROLE_CONTRACTS (Planner/Architect: "approved requirements → ADR, DAG, acceptance proposal; no scope expansion");
- the v060 review data model: project → approved requirement versions/intent/design → task/DAG, with composite project keys and DAG cycles rejected.

## Engineering decisions (ordinary, delegated)
- **Design artifacts are typed records, not free documents.**
  - BRD objectives and stakeholders, PRD scope items and exclusions, ADRs (context, options, decision, consequences), design elements, backlog tasks and acceptance criteria are each typed, project-scoped and versioned, with a content hash.
  - The text of each record is authored by the owner or proposed by an engine. Rendering a Markdown document from the records is a view, never the source.
- **Engines propose; the core decides; the owner approves.**
  - Architecture and Planning output is a proposal, like research class F. It cannot change the requirement baseline, approve itself or add scope.
  - The core validates scope, references, cycles and trace completeness.
  - HG-02 (requirement baseline) and HG-03 (material architecture) approvals are owner actions, bound to the exact versions and hashes (as in P02 and P03).
- **Trace is a typed graph with fixed edge kinds.**
  - The chain is: brief span → intent item → requirement → BRD objective / PRD item → design element / ADR → task → acceptance criterion → test reference.
  - Every edge is project-scoped and names exact versions.
  - "Orphan" has a written definition per node kind. For example: an approved requirement with no acceptance criterion; a task with no approved requirement; an acceptance criterion with no requirement; an ADR that serves no requirement; a business objective with no stakeholder or measure.
  - Forward and backward closure are computed, not stored.
- **Scope rule (MAC-005, "no scope expansion").** A task or design element that traces to no approved requirement is refused. It is not silently kept. Exclusions in the PRD are binding: a task that traces to an excluded item is refused.
- **Storage:** SQLite schema migrations after v8, with append-only versions as in P04. Composite project foreign keys mean that no cross-project edge can exist.
- **No provider in the trusted path.** Drafting with a live model is optional and needs its own owner-approved batch (owner decision 2 below). Every G05 check is deterministic over the records.

## Work packages
| WP | Requirement / test IDs | Depends on | Scope | Status |
|---|---|---|---|---|
| WP-P05-00 TRACE-01 carry-in (G03 C-4) | MAC-002 TRACE-01, INT-08 | G04 | the core re-checks the requirement baseline at run start (`check_baseline` is called before any attempt; stale → typed refusal `contract.stale_baseline`); the SSOT manifest kind is bound in the frozen contract and checked like the policy and acceptance manifests | **DONE** (`docs/evidence/P05/WP00_EVIDENCE.md`: schema v9 append-only requirement record in both stores; preflight checks the SSOT manifest and the stored baseline; 35 tests; FULL exit 0, product 598/597/1; mutation 19/19 after 2 real gaps fixed) |
| WP-P05-01 business analysis (BRD) domain | INT-06; BA-01 | WP-00 | objectives (each with a measurable success criterion), stakeholders (role, interest, influence), constraints and assumptions. Each traces to intent items (DIM-05 objectives, DIM-06 stakeholders) and brief spans. A business assumption needs an owner decision before baseline (target 0 unapproved). Owner approval binds to the version hash | **DONE** (`docs/evidence/P05/WP01_EVIDENCE.md`: typed BRD record with BA-01 blockers, owner confirm/decide/approve bound to version and content hash; intent model content hash; schema v10 append-only `brd_version` in both stores; 27 tests; FULL exit 0, product 625/624/1; mutation 49/49. Storing the intent model and binding `intent_hash` move to WP-02) |
| WP-P05-02 product design (PRD) and baseline | INT-06, INT-07; S09/S10, HG-02 | WP-01 | PRD scope items and binding exclusions, derived from approved requirements and BRD objectives. A baseline record freezes the requirement, BRD and PRD versions; HG-02 approval moves the project DISCOVERY → DESIGN; a change reopens through HG-08 | **DONE** (`docs/evidence/P05/WP02_EVIDENCE.md`: typed PRD with trace blockers both ways and owner approval; HG-02 freeze, HG-08 reopen and the HG-02 transition report; intent model snapshots; schema v11 in both stores; the preflight binds `intent_hash` and requirements to the active baseline; 53 tests; FULL exit 0, product 678/677/1; mutation 81/85, then 7/7 after 4 real gaps were fixed) |
| WP-P05-03 architecture and ADR records | INT-07; S07/S11, HG-03 | WP-02 | ADRs with context, at least two options with trade-offs (decision matrix), decision, consequences and status PROPOSED → ACCEPTED/REJECTED/SUPERSEDED (owner). Design elements (components, ports, data) each trace to the requirements they serve. The Architecture engine port returns proposals only and cannot change the baseline | **DONE** (`docs/evidence/P05/WP03_EVIDENCE.md`: ADRs with at least two options, a complete categorical decision matrix and owner-only accept/reject/supersede; designs of COMPONENT/PORT/DATA elements bound to the active HG-02 freeze with HG-03 owner approval; `architecture.propose` admission refuses authority claims, scope outside the baseline and non-design proposals; schema v12 in both stores; 33 tests; FULL exit 0, product 711/710/1; mutation 90/92, then 3/3 after 2 real gaps were fixed) |
| WP-P05-04 plan: WBS, task DAG and backlog | MAC-005, INT-07; PLAN-01; S16/S17 | WP-03 | task proposals from design elements and requirements: dependencies, ready criteria, estimate as a bound, not a score. The core validates scope (every task traces to an approved requirement, none to an exclusion), cycles, project keys and readiness. Execution of the DAG is P06 | DONE: `domain/plan.py`, `core/planning.py`, schema v13; 28 tests; FULL product 739/738/1; mutation 84/89, then 5/5. Evidence `docs/evidence/P05/WP04_EVIDENCE.md` |
| WP-P05-05 acceptance design | INT-07; PLAN-01; S18, MAC-APP-006 D | WP-04 | each approved requirement maps to acceptance criteria. Each criterion maps to a test reference in a protected acceptance manifest (P03 IntegrityGuard). Criteria authored or proposed are reviewed by the owner before use as an oracle | DONE: `domain/acceptance.py`, `core/acceptance.py`, schema v14; given/when/then criteria hash-bound to the protected ACCEPTANCE manifest, coverage both ways, owner-only review, `ready_tasks` adds the oracle; 28 tests; FULL product 767/766/1; mutation 100/103, then 3/3. Evidence `docs/evidence/P05/WP05_EVIDENCE.md` |
| WP-P05-06 trace engine and orphan check | INT-08; TRACE-01 | WP-01–05 | typed trace graph over WP-01–05 records; forward and backward closure; orphan report per node kind; stale-version detection (an edge to a superseded version is stale); a deterministic `trace.check` used by the gate | DONE: `domain/trace.py`, `core/trace.py`; 14 node and 14 edge kinds, closure both ways, stale edges, orphan rule per kind, fixed coverage denominator; 33 tests; FULL product 800/799/1; mutation 72/81, then 9/9. Evidence `docs/evidence/P05/WP06_EVIDENCE.md` |
| WP-P05-07a design workflow, facade and CLI | INT-06–08, MAC-005; HG-02/HG-03 | WP-01–06 | the workflow service (record, approve, phase rule), `design.record`/`design.approve`/`project.transition` commands and `design.trace`/`design.view` queries on the existing facade; project state DISCOVERY → DESIGN (HG-02) → APPROVED (HG-03, clean trace and all approved now), HG-08 back; CLI on the same facade; Markdown views of BRD/PRD/ADR/design/backlog | DONE: `core/design_workflow.py`, `core/design_views.py`, 5 topics plus 2 events; 50 tests; FULL product 850/849/1; mutation 55/65, then 8/8. Follow-up: blocked refusals list every finding in `error.details` (55 tests; FULL product 855/854/1; mutation 26/26). Evidence `docs/evidence/P05/WP07_EVIDENCE.md` |
| WP-P05-07b intake through the facade | INT-06, INT-07; HG-02, HG-08 | WP-07a | commands for the intent model, requirements and interview questions and answers (stored, so baseline readiness is computed from records); the HG-02 baseline freeze and the HG-08 baseline reopen through the facade; CLI and views for them. Split from WP-07 (delegated engineering decision): interview answers are not stored anywhere yet | DONE: `core/intake_workflow.py`, `core/intake_views.py`, interview storage (schema v15), 7 commands, 2 queries and 2 events (56 topics); 46 tests; FULL product 901/900/1; mutation 75/79, then 4/4. Evidence `docs/evidence/P05/WP07B_EVIDENCE.md` |
| WP-P05-08 G05 corpus and suite | G05 row | WP-00–07 | seeded synthetic project(s) with fixed denominators: complete designs that pass, and seeded defects (orphan requirement, orphan task, invented feature, task on an exclusion, cycle, stale edge, unapproved assumption, objective without measure or stakeholder, ADR without alternatives, cross-project edge). Label review per MAC-APP-006 D (owner decision 1) | DONE, label review accepted as an owner exception (P05 owner decision 1, MAC-APP-022; AI reviews only, review 4 concerns open): `tests/g05/corpus.json` (2 synthetic projects, 67 cases: BA-01 16, PLAN-01 23, TRACE-01 28; reworked after AI reviews 2 and 3, with the MAC-002 change loop reopen, revise, re-freeze) and `tests/g05/harness.py` on the real core; all 67 match, 62/62 defects stopped, 5/5 passes APPROVED with trace 8/8, 0 invariant violations; the trace findings each defect adds are compared against a clean reference; cross-project edges against a fully set-up other project; plain refusals name their field; filing rule stated; 33 tests; FULL product 934/933/1; mutation 27/30, 3/3, 16/17, 2/2, 7/7. Evidence `docs/evidence/P05/WP08_EVIDENCE.md` |
| WP-P05-09 G05 decision packet | G05 | WP-00–08 | row-by-row packet; FULL, mutation and suite outputs; one design accepted by the owner on a synthetic project ("G05 design accepted"); receipt on decision | **DONE: G05 = PASS (synthetic) with S-1..S-5** (MAC-APP-024; design accepted MAC-APP-023; receipt `docs/handover/G05_RECEIPT.md`). Packet `docs/handover/G05_DECISION_PACKET.md`; candidate `3d3a08e`, FULL product 943/942/1; G05 suite 67/67; the offered design `docs/evidence/P05/G05_DESIGN.md` (room booking, traced to the P03 oracle, 9/9 tests cited); 9 tests; mutation 7/7. Evidence `docs/evidence/P05/WP09_EVIDENCE.md` |

**Order:** WP-00 → 01 → 02 → 03 → 04 → 05 → 06 → 07a → 07b → 08 → 09. WP-06 may start its graph model after WP-02 and grow with each record kind. Each WP ends with tests, a FULL run, a mutation check of its guards and an evidence file, as in P03 and P04.

## Owner decisions (asked when reached, not now)
1. **Review of the G05 corpus labels and acceptance criteria (WP-05/08, MAC-APP-006 D).** The owner reviews personally (as MAC-APP-013 ก), names a reviewer, or decides on an exception (as MAC-APP-019).
2. **Live model drafting, if any (WP-03/04/07).** Optional. Drafting BRD, PRD, ADR or task proposals with live Codex needs its own batch approval. All gate checks stay deterministic. Without it, P05 records are authored by the owner or the AI in the session as synthetic fixtures.
3. **The design the owner accepts for G05 (WP-09).** Proposal: the synthetic booking project from the P03 slice, carried from brief to backlog and acceptance, so the trace reaches the existing protected oracle.

## Not in P05
Executing the DAG, leases and retries (P06); the independent QA collector and full ADV suite (G07); live research egress and AI-assisted research (G04 R-1, R-2: decisions 2 and 4 of P04); publication (P09); the Qt shell (P10); the Claude CLI provider (P05A after G05, `CR-001_CLAUDE_CLI_PROVIDER.md`, MAC-APP-021). P05 stays provider-neutral: engines reach a provider only through `EnginePort`.
