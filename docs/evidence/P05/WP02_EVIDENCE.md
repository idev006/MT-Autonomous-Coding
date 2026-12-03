# WP-P05-02 evidence — product definition (PRD) and the HG-02 requirement baseline

- **Branch:** `phase/P05-design`. The base is `c5fe60b`; the commit is in the handover update.
- **Data:** synthetic only (a room-booking brief).
- **Live use:** none. No Codex run, no model call and no network.
- **Requirements:**
  - INT-06 and INT-07 (PRD scope and exclusions);
  - blueprint §6 S09 "PRD, scope/exclusions" and S10 "baseline, approval";
  - HG-02 (DISCOVERY → DESIGN) and HG-08 (reopen through change control);
  - TRACE-01 (a run contract stays inside the approved baseline).

## What was built
| Item | Where | Behaviour |
|---|---|---|
| PRD record | `domain/product.py` | A typed, project-scoped, versioned record. It names the exact BRD version it was derived from (`DocRef`: id, version, content hash).<ul><li>**Scope items** serve at least one BRD objective and realize at least one requirement.</li><li>**Exclusions** carry a rationale. They may name requirements, which they then keep out of scope.</li></ul>Element ids are unique across the PRD. The content hash covers the BRD reference and every element, and does not depend on element order. |
| PRD check | `blockers(prd, brd, model, requirements, now)` | Returns `()` when the PRD may be approved; otherwise one (subject, reason) per problem:<ul><li>`cross_project`;</li><li>`brd_changed`: the BRD is not the exact id, version and hash named;</li><li>`brd_not_approved`: the BRD no longer holds for the model;</li><li>`unknown_objective`, `unknown_requirement`;</li><li>`requirement_not_approved`: not implementation-eligible now;</li><li>`excluded_in_scope`: a requirement is both in scope and excluded;</li><li>`objective_not_served`: every BRD objective needs a scope item;</li><li>`requirement_not_placed`: every live requirement is in scope or excluded. Deferred, rejected and superseded requirements are not live.</li></ul> |
| PRD lifecycle | `revise`, `approve`, `approved` | <ul><li>**Revise:** owner or agent, never SYSTEM. It makes a new DRAFT version and drops the approval. Unknown fields and unchanged content are refused.</li><li>**Approve:** owner only, from DRAFT, refused while any blocker remains. The approval binds the version and content hash.</li><li>**`approved()`:** true only while the approval binds the current content and there are still no blockers against the BRD, model and requirements given.</li><li>Every step checks the expected revision.</li></ul> |
| HG-02 baseline | `domain/baseline.py` `freeze` | The owner's freeze binds, by hash:<ul><li>the intent model;</li><li>the BRD and PRD versions (`DocRef`);</li><li>every requirement the PRD scopes, at its current version and content hash.</li></ul>It is refused when:<ul><li>the actor is not the owner;</li><li>the interview readiness report is not ready (its first reason is given);</li><li>the BRD or PRD is not approved right now;</li><li>the records belong to different projects;</li><li>a baseline is already active.</li></ul> |
| HG-08 reopen | `reopen`, `active` | Owner only, and only while a baseline is active. A reopen is appended to the history. After it the project has no active baseline until a new freeze. |
| HG-02 transition | `transition_report(history, project_id)` | Builds the report the existing `project.transition` takes at HG-02. It is ready only while this project has an active freeze, so DISCOVERY → DESIGN needs the freeze. |
| Contract check | `contract_findings(contract, baseline)` | Returns `()` when the contract is inside the active baseline. Otherwise:<ul><li>`no_active_baseline`, `cross_project`;</li><li>`intent_changed`: the contract's `intent_hash` is not the baseline's;</li><li>`outside_baseline`: a contract requirement is not one the baseline names at the same version and hash.</li></ul> |
| Intent model snapshot | `domain/intent.py` `model_canonical`, `model_from_canonical` | The full model as plain data: each source's text, provenance, time and binary hash, and every item. Rebuilding it gives the same content hash. Malformed data is refused. |
| Storage | `sqlite_store.py` schema **v11**; `memory_store.py`; `ports/store.py` | <ul><li>`intent_snapshot`: write-once and content-addressed. On read the model is rebuilt and its hash and project are compared with the key (`intent_hash_mismatch`).</li><li>`prd_version`: like `brd_version`. Append-only, ordered revisions, approval only on APPROVED rows, hash and project re-checked on read (`prd_hash_mismatch`).</li><li>`requirement_baseline`: an ordered, append-only history of FREEZE and REOPEN entries. Sequence numbers increase by one (trigger and store). A FREEZE must name a stored intent snapshot (foreign key). The body's kind and sequence must match the row. On read every entry is rebuilt and its hash, project and sequence are compared (`baseline_hash_mismatch`).</li><li>Both stores check that a freeze names this project's stored intent snapshot and the current BRD and PRD versions exactly (`check_baseline_refs`). A reopen must end the active baseline.</li><li>Methods: `intent_model`, `put_intent_model`, `product_definitions`, `put_product_definition`, `baselines`, `active_baseline`, `append_baseline`. Trusted setup: `register_intent_model`, `register_product_definition`, `register_baseline`.</li></ul> |
| Run-start preflight | `core/facade.py` `_preflight` | After the requirement re-check from WP-00, the contract must lie within the active baseline:<ul><li>with no active baseline the run is refused with `contract.no_baseline`;</li><li>any other finding is refused with `contract.outside_baseline`.</li></ul>A refusal records nothing. This binds `contract.intent_hash`, which WP-01 moved here. |
| Fixtures and slice | `tests/unit/contract_fixtures.py`; `tools/p03_slice.py` | <ul><li>The demo contract's `intent_hash` is now a real intent model hash.</li><li>Trusted setup registers the whole design chain: model, approved BRD and PRD, the answered Q1 question, and the freeze.</li><li>The P03 slice builds its own small synthetic chain and freezes against it. Its contract now names that stored model's hash instead of the P02 fixture **file** SHA (`INTENT_FIXTURE_SHA`, MAC-APP-009), which was a file hash and not a model hash.</li><li>The design approvals in fixtures and the slice use the synthetic refs `TEST-HG02` and `SYNTHETIC-SLICE-HG02`. They are test setup and record no owner decision.</li></ul> |

**Engineering decisions (delegated, shown for review):**
- **What a freeze names:** a freeze names the requirements the PRD scopes. Excluded requirements are recorded in the PRD, which the freeze names by hash.
- **One active baseline:** a new freeze needs a reopen first. A contract frozen under an earlier baseline is admitted again only if a new freeze names the same intent hash and requirement versions.
- **Exact current versions:** the store accepts a freeze only for the current BRD and PRD versions, not for older ones.
- **Readiness is passed in:** `freeze` takes the interview's readiness report. Computing it from stored questions and answers comes with the design workflow (WP-07), where questions and answers will be stored.

## Tests and results
- **New:** `tests/unit/test_design_baseline.py`, **53 tests**:
  - PRD construction: a well-formed draft; 19 refusal cases;
  - PRD blockers: each reason, coverage in both directions, inactive requirements, other projects' records, a same-version BRD with other content;
  - PRD lifecycle: approval binding; owner-only approval; refusals while blocked, stale or already approved; revision rules; approval stops counting when content, requirements or approval expiry change; canonical round trip;
  - baseline:
    - the freeze binds by hash and names the current requirement version;
    - freeze refusals;
    - reopen and re-freeze;
    - the HG-02 project transition needs an active freeze;
    - 13 construction refusals;
    - contract findings;
    - canonical round trip;
  - intent snapshot: round trip keeps the hash, including an image source's binary hash; malformed data;
  - storage on both stores: snapshot idempotence and isolation; PRD order, revision gaps and isolation; baseline history, refusals and project isolation;
  - SQLite only: append-only rows; the database refuses out-of-order, unbound and mismatched rows; altered bodies and bodies moved to another project are detected; survives a restart;
  - preflight on both stores: inside the baseline starts; a reopen stops runs; a new freeze admits the contract again; another intent is refused; no baseline at all is refused.
- **Adjusted:** `contract_fixtures` registers the design chain, and the slice sets up its own. The existing suite passed with these changes (597 unit tests OK, 1 skip) before the new file was added.
- **FULL** on the working tree (`docs/evidence/P05/WP02_FULL_OUTPUT.txt`, SHA-256 `e1761364…`). Every suite exited 0; the known-gap check exited 1, as expected.

  | Suite | Run | Pass | Skip |
  |---|---|---|---|
  | Product | 678 | 677 | 1 |
  | Lab | 102 | 84 | 18 |
  | Specs | 24 | 24 | 0 |

- **Mutation check** (`docs/evidence/P05/WP02_MUTATION_OUTPUT.txt`, SHA-256 `01593d73…`). Scratch copy; test `test_design_baseline`.
  - **Run 1: 81/85 killed.** The 4 survivors were real test gaps:
    - a BRD with other content at the same version;
    - a freeze of a requirement at version 2;
    - an image source's binary hash in the snapshot;
    - a PRD revision gap: the SQLite trigger refuses only lower revisions, so the store check is needed.
  - Tests were added for each. **Run 2 on a fresh copy: 7/7 killed**: the 4 former survivors and 3 `transition_report` mutants.
  - The mutants covered:
    - every PRD construction check, blocker branch and lifecycle and authority rule;
    - every baseline construction check, freeze and reopen guard and contract finding;
    - the canonical fields;
    - the intent snapshot fields;
    - the SQLite hash and project checks, order check, order triggers, kind and intent CHECKs, foreign key, write-once triggers and latest-revision query;
    - the MemoryStore order, reference check, active-entry rule and project filters;
    - both preflight codes.

## What this does not do
- **No facade or CLI yet:** commands to draft and approve a PRD, freeze, reopen and move the project state come in WP-P05-07. Until then only trusted setup records PRDs and baselines. The store's `project.state` column is still not updated.
- **Interview records are not stored:** questions, answers and conflicts are passed in (see above).
- **Trace closure:** a full trace graph and orphan report across all records is WP-P05-06.
- **Reviews:** AI self-review only (C-6).
