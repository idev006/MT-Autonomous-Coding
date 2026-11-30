# P02 derived state model: project and requirement lifecycles

- **Status:** DERIVED, implemented for P02 on synthetic data. It is not an SSOT change.
- **Why it exists:** `specs/v060/state-machines.json` lists `project` and `requirement` under `unresolved`. WP-P02-05 needs both to build the discovery domain.
- **Sources:** the edges below are derived only from:
  - master blueprint §5 (requirement states, owner confirmation, conflicts);
  - §6 (human gates HG-01..08; "bind approval to identity, scope, version/hash ... revoke on material changes"; "no self-approval");
  - §7 (project states DISCOVERY/DESIGN/APPROVED/DEVELOPMENT/RELEASED; "invalid transition rejected");
  - the v060 `global_guard` ("deny undeclared transitions; expected revision ...; no agent authority").
- **Authority:** an ordinary engineering decision under the owner's delegation. Promoting this model into the approved spec (`specs/v060`) is an SSOT change and needs owner approval at HG-08. Until then the code (`mtac.domain.project`, `mtac.domain.requirement`) is the implementation, and this file is its explanation.

## Project (`mtac.domain.project.PROJECT_EDGES`)

Every edge requires a `GateApproval` from the OWNER, for the same project, naming the edge's gate. It also requires the expected revision. Anything not listed is rejected with `undeclared_transition`.

| From | To | Gate | Extra guard |
|---|---|---|---|
| DISCOVERY | DESIGN | HG-02 requirement baseline | `baseline_readiness().ready`: no open Q0/Q1, Q1 answered, no unresolved conflict, all live requirements APPROVED |
| DESIGN | APPROVED | HG-03 material architecture | — |
| APPROVED | DEVELOPMENT | HG-05 run policy | — (run preflight belongs to later phases) |
| DEVELOPMENT | RELEASED | HG-07 merge/release | — |
| DESIGN → DISCOVERY; APPROVED → DESIGN; DEVELOPMENT → DESIGN; RELEASED → DISCOVERY | | HG-08 change request | the change re-enters an earlier stage, with no blind waterfall (§6) |

## Requirement (`mtac.domain.requirement.EDGES`)

- **Origin states:** CAPTURED (explicit), INFERRED or ASSUMED. The origin follows the weakest linked intent item, and at least one intent item is required for traceability.
- **Open states:** the origin states, plus RESEARCH_REQUIRED and DECISION_REQUIRED. From an open state a requirement may move to RESEARCH_REQUIRED, DECISION_REQUIRED, CONFIRMED, CONFLICTED, DEFERRED or REJECTED.
- **CONFIRMED** may move to APPROVED, CONFLICTED, DEFERRED, REJECTED or DECISION_REQUIRED.
- **APPROVED** may move to CONFLICTED, SUPERSEDED or DEFERRED.
- **CONFLICTED** may move to DECISION_REQUIRED, REJECTED or SUPERSEDED. A conflicted requirement cannot be revised until the conflict is decided.
- **DEFERRED** may move to CAPTURED or REJECTED.
- **REJECTED and SUPERSEDED** are terminal.
- **Who may act:**
  - OWNER only, with a decision ref: moves to CONFIRMED, APPROVED, DEFERRED, REJECTED or SUPERSEDED, and any move out of CONFLICTED or DEFERRED.
  - SYSTEM (the trusted detector) or OWNER, never an AGENT: marking CONFLICTED.
  - An agent may flag RESEARCH_REQUIRED or DECISION_REQUIRED.
- **Approval binding:**
  - An approval holds the approver, project, requirement, version and content hash, plus an optional expiry.
  - It exists only while the requirement is APPROVED.
  - `implementation_eligible` re-checks the version, hash and expiry.
  - `revise` (a material change) creates a new version in CAPTURED, with confirmation and approval revoked.

## Not decided here
- Approval and publication lifecycles (v060 `unresolved`).
- Persistence of these states: `persistence.sql` is a draft and has no requirement-state column. Storage is a later work package.
- The real approval register integration. Decision refs are validated for format only.
