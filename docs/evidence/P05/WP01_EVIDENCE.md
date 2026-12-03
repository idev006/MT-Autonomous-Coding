# WP-P05-01 evidence — business analysis (BRD) domain

- **Branch:** `phase/P05-design`. The base is `3ccb57d`; the commit is in the handover update.
- **Data:** synthetic only (a Thai and English room-booking brief).
- **Live use:** none. No Codex run, no model call and no network.
- **Requirements:** INT-06 (BA-01 objectives and stakeholders); blueprint §6 S08 "BRD, objectives clear"; §9 target "unapproved business assumptions 0".

## What was built
| Item | Where | Behaviour |
|---|---|---|
| BRD record | `domain/business.py` | A typed, project-scoped, versioned record:<ul><li>**stakeholders:** role, interest, influence HIGH/MEDIUM/LOW;</li><li>**objectives:** statement, a measurable `measure`, a `target`, at least one stakeholder;</li><li>**constraints;**</li><li>**assumptions:** statement and rationale.</li></ul>Every element traces to at least one intent item. Element ids are unique across the BRD, and an objective cannot name an unknown stakeholder. The record names the hash of the intent model it was derived from. Its content hash covers that hash and every element, including the owner's confirmations and decisions. |
| BA-01 check | `blockers(brd, model)` | Returns `()` when the BRD may be approved; otherwise one (subject, reason) per problem:<ul><li>`intent_model_changed`, `cross_project`;</li><li>`unknown_intent_item`;</li><li>`wrong_dimension`: objectives cite DIM-05 or DIM-11, stakeholders DIM-06, constraints DIM-09;</li><li>`unconfirmed_hypothesis`: an element that rests only on INFERRED/ASSUMED items needs an owner confirmation;</li><li>`undecided_assumption`: every assumption needs an owner decision, ACCEPTED or REJECTED;</li><li>`rejected_basis`: a confirmed hypothesis that rests only on a rejected assumption's items;</li><li>`uncovered_intent_item`: every DIM-05/DIM-11 item is covered by an objective, and every DIM-06 item by a stakeholder;</li><li>`stakeholder_without_objective`.</li></ul> |
| Lifecycle and authority | `confirm`, `decide`, `approve`, `revise`, `approved` | <ul><li>**Confirm and decide:** owner only, in DRAFT. They record the owner's word on the same version, as a new revision.</li><li>**Approve:** owner only, from DRAFT, refused while any blocker remains. The approval binds the version and content hash.</li><li>**Revise:** owner or agent (an agent may draft); never SYSTEM. It makes a new version in DRAFT and drops the approval. An unchanged revision and unknown fields are refused.</li><li>**`approved()`:** true only while the approval binds the current version and content, and the intent model still raises no blocker.</li><li>Every step checks the expected revision.</li></ul> |
| Intent model hash | `domain/intent.py` `IntentModel.content_hash` | Canonical hash of the brief's sources (by content hash) and every item field. It does not depend on item order. A BRD is checked only against the exact model it names. |
| Storage | `sqlite_store.py` schema **v10** `brd_version`; `memory_store.py`; `ports/store.py` | One row per revision, append-only, with ordered revisions (trigger and store). A CHECK keeps an approval only on an APPROVED row. The body is the canonical record. On read it is rebuilt, and both its content hash and its project are compared with the row (`brd_hash_mismatch`). Methods: `business_analyses(project_id)`, `put_business_analysis(brd)` and the trusted-setup `register_business_analysis`, in both stores. |

**Engineering decisions (delegated, shown for review):**
- **Objective dimensions:** an objective may cite DIM-11 (success criteria) as well as DIM-05.
- **Confirmations keep the version:** confirmations and decisions stay in the same version as new revisions, because they record the owner's word on unchanged content. They are part of the content hash, so an approval made before them would not match.
- **Approval is not HG-02:** BRD approval here is the owner's acceptance of this record. The HG-02 requirement baseline that freezes the BRD, the PRD and the requirements together is WP-P05-02.

## Tests and results
- **New:** `tests/unit/test_business_analysis.py`, **27 tests**:
  - construction: a well-formed draft; 19 refusal cases;
  - blockers: each reason, coverage in both directions, the rejected-basis rule;
  - lifecycle: approval binding; refusals while blocked and for agent and system; stale revisions; decisions only on the right element kind; revision drops approval; approval stops counting when the model or record changes; canonical round trip;
  - intent model hash: exact, independent of order, sensitive to the source text;
  - storage on both stores: round trip with latest revision winning; order; refusals and project isolation;
  - SQLite only: append-only rows; the database refuses out-of-order rows and APPROVED rows without an approval; an altered body is detected; a body moved to another project is detected; survives a restart.
- **Full product suite before FULL:** 625 tests OK (1 skip).
- **FULL** on the working tree (`docs/evidence/P05/WP01_FULL_OUTPUT.txt`, SHA-256 `d83695a6…`). Every suite exited 0; the known-gap check exited 1, as expected.

  | Suite | Run | Pass | Skip |
  |---|---|---|---|
  | Product | 625 | 624 | 1 |
  | Lab | 102 | 84 | 18 |
  | Specs | 24 | 24 | 0 |

- **Mutation check** (`docs/evidence/P05/WP01_MUTATION_OUTPUT.txt`, SHA-256 `c1ea76b3…`). Scratch copy; test `test_business_analysis`. **49/49 killed on the first run.** The mutants covered:
  - every construction check, and the intent hash in the content;
  - every blocker branch;
  - each lifecycle and authority rule;
  - the intent model hash fields;
  - the SQLite hash and project check, order check, order trigger, approval CHECK, write-once triggers, latest-revision query and project check;
  - the MemoryStore order, latest revision and project filter.

## What this does not do
- **No facade or CLI yet:** commands to draft, confirm, decide and approve a BRD come in WP-P05-07. Until then only trusted setup records BRD versions.
- **Intent model not stored:** the intent model and brief are still domain-only. The BRD names their hash, and `blockers` needs the model passed in. Storing the brief and intent model, and comparing a contract's `intent_hash` with the approved baseline, belong with the HG-02 baseline record (WP-P05-02). WP-00's evidence said this would come with WP-01; it moves to WP-02, where the baseline that binds it is built.
- **Trace closure** from requirements to BRD elements, and the orphan report across all records, are WP-P05-06.
- **Reviews:** AI self-review only (C-6).
