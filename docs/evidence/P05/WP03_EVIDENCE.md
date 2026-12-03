# WP-P05-03 evidence — architecture: ADRs, design elements and the Architecture engine boundary

- **Branch:** `phase/P05-design`. The base is `48356e6`; the commit is in the handover update.
- **Data:** synthetic only (the room-booking design chain from WP-02).
- **Live use:** none. No Codex run, no model call and no network. The Architecture engine in the tests is a deterministic stand-in. Owner decision 2 (live drafting) was not needed and stays open.
- **Requirements:**
  - INT-07 (design and acceptance mapping);
  - blueprint §6 S07 "decision matrix, tradeoffs" and S11 "ADR/design, boundaries/ports";
  - HG-03 (material architecture);
  - §4.1, the Architecture engine "approved needs → design/ADR alternatives, cannot change baseline";
  - ROLE_CONTRACTS Planner/Architect ("no scope expansion").

## What was built
| Item | Where | Behaviour |
|---|---|---|
| ADR record | `domain/architecture.py` `Adr` | A typed, project-scoped, versioned record. It holds:<ul><li>context;</li><li>**at least two options**, each with pros **and** cons;</li><li>decision criteria;</li><li>a **complete decision matrix**: one categorical rating (STRONG, ADEQUATE, WEAK) with a note for every option and criterion pair, no more and no fewer;</li><li>the requirements it serves (at least one);</li><li>the chosen option, which must be one of the options, with its rationale;</li><li>consequences;</li><li>the ADR it supersedes, if any.</li></ul>An accepted or superseded ADR must have a decision and consequences. The content hash covers every field and does not depend on order. The ratings are categorical on purpose: a model's numeric self-score is not evidence (§5). |
| ADR lifecycle | `accept_adr`, `reject_adr`, `supersede_adr`, `revise_adr`, `adr_decided`, `adr_blockers` | <ul><li>**Status changes are the owner's only:** PROPOSED → ACCEPTED or REJECTED, and ACCEPTED → SUPERSEDED. Each decision binds the version, content hash and decided status.</li><li>**Accept** is refused while any blocker remains:<ul><li>no active baseline;</li><li>another project;</li><li>a requirement outside the baseline;</li><li>no decision or no consequences.</li></ul></li><li>**A superseding ADR** is accepted only while its predecessor in the same project is ACCEPTED. The predecessor becomes SUPERSEDED only by an accepted ADR of the same project that names it.</li><li>**Revise:** owner or agent, never SYSTEM, only while PROPOSED. An accepted ADR changes only through a new ADR that supersedes it.</li></ul> |
| Design | `Design`, `DesignElement`, `BaselineRef` | A versioned set of COMPONENT, PORT and DATA elements. Each element has a name and a responsibility, serves at least one requirement and may cite ADRs. The design names the HG-02 freeze it was derived from by seq **and** content hash. |
| Design check and HG-03 | `design_blockers`, `approve_design`, `design_approved`, `revise_design` | **Blockers:**<ul><li>`no_active_baseline`, `cross_project`;</li><li>`baseline_changed`: the seq and hash are not exactly the active ones;</li><li>`outside_baseline`: an element cites a requirement the baseline does not name. Excluded requirements are never in a baseline, so this also refuses them;</li><li>`unknown_adr`, `adr_not_accepted`: only this project's ADRs count;</li><li>`requirement_not_designed`: every baselined requirement needs an element.</li></ul>**HG-03 approval** is owner only, from DRAFT, refused while blocked, and bound to the version and content hash. `design_approved` stops counting when:<ul><li>the content changes;</li><li>a cited ADR is superseded;</li><li>the baseline is reopened.</li></ul>**Revise** (owner or agent) makes a new DRAFT version. |
| Architecture engine boundary | `core/architecture.py` | The engine is an ordinary `EnginePort` with one operation, `architecture.propose` (schema 1).<ul><li>**The request** carries only the approved needs: the active baseline reference and each baselined requirement at its exact version and statement. It is refused with no baseline, or when a baselined version is missing.</li><li>**`admit`** turns the engine result into PROPOSED ADRs and DRAFT designs. The core sets the project, the baseline reference and the initial state.</li><li>**Refusals**, each per proposal:<ul><li>`not_a_design_proposal`: anything but an ADR or a design, such as a requirement or a baseline;</li><li>`claims_authority`: status, approval, version, revision, state or a baseline choice;</li><li>`unexpected_field`, `cross_project`, `malformed_proposal`;</li><li>`outside_baseline`;</li><li>`duplicate_id`: an ADR id already recorded, or repeated in the same result;</li><li>`engine_failed`: an engine failure admits nothing.</li></ul></li><li>Admission is pure. A test records admitted proposals and shows that the baseline, requirements, BRD and PRD are unchanged.</li></ul> |
| Storage | `sqlite_store.py` schema **v12**; `memory_store.py`; `ports/store.py` | `adr_version` and `design_version`. Each holds one row per revision, append-only (write-once triggers), with ordered revisions (trigger and store).<ul><li>A CHECK keeps an owner decision only on a decided ADR row, and an approval only on an APPROVED design row.</li><li>Bodies are canonical records. On read they are rebuilt, and both the hash and the project are compared (`adr_hash_mismatch`, `design_hash_mismatch`).</li><li>Methods `adrs`, `put_adr`, `designs`, `put_design`, and the trusted-setup `register_adr` and `register_design`, in both stores.</li></ul> |

**Engineering decisions (delegated, shown for review):**
- **Every ADR status change is the owner's,** not only material ones. A separate "material" flag would have no behaviour of its own: the owner's HG-03 act is the design approval, and the ADRs it cites must be accepted by the owner.
- **One design per baseline:** a design names one exact freeze. After a reopen and a new freeze it must be revised to name the new one.
- **Admission does not store anything.** Recording admitted proposals is the caller's step, which comes with the design workflow (WP-07).

## Tests and results
- **New:** `tests/unit/test_architecture.py`, **33 tests**:
  - ADR: construction (a well-formed record, order independence, 24 refusal cases);
  - ADR lifecycle:
    - blockers;
    - acceptance binding and its refusals;
    - reject and supersede rules (6 refusal cases);
    - revise only while proposed;
    - canonical round trip;
  - design:
    - construction (14 refusal cases);
    - each blocker, including a forged reference with the right hash and a wrong seq;
    - HG-03 approval and its refusals;
    - approval stops counting on a content change, a superseded ADR or a reopen;
    - revise;
    - canonical round trip;
  - engine boundary:
    - the request carries only baselined needs;
    - admission as PROPOSED and DRAFT, including against a baseline at seq 3;
    - each of the 18 refusal cases;
    - a repeated id in one result;
    - another project's ADR ids;
    - engine failure;
    - preconditions;
    - the baseline is unchanged after admission and recording;
  - storage on both stores: round trip with the latest revision winning, refusals and isolation;
  - SQLite only: append-only rows; out-of-order and unbound rows refused by the database; altered or moved bodies detected; survives a restart.
- **FULL** on the working tree (`docs/evidence/P05/WP03_FULL_OUTPUT.txt`, SHA-256 `ed3f4194…`). Every suite exited 0; the known-gap check exited 1, as expected.

  | Suite | Run | Pass | Skip |
  |---|---|---|---|
  | Product | 711 | 710 | 1 |
  | Lab | 102 | 84 | 18 |
  | Specs | 24 | 24 | 0 |

- **Mutation check** (`docs/evidence/P05/WP03_MUTATION_OUTPUT.txt`, SHA-256 `a60915c6…`). Scratch copy; test `test_architecture`.
  - **Run 1: 90/92 killed.** The 2 survivors were real test gaps:
    - comparing a design's baseline by hash only (a forged seq went unnoticed);
    - admission writing seq 1 (every test baseline was at seq 1).
  - Tests were added for both. **Run 2: 3/3 killed**: both baseline-reference variants, which share a label in the output, and the admission mutant.
  - The mutants covered:
    - every ADR and design construction check, blocker and lifecycle and authority rule;
    - the canonical fields;
    - every admission refusal and the request builder;
    - the SQLite hash and project checks, order checks, order triggers, decision CHECK, write-once triggers and latest-revision query;
    - the MemoryStore order and project filters.

## What this does not do
- **No facade or CLI yet:** commands to propose, accept, reject, supersede and approve, and running the engine through the facade, come in WP-P05-07. Until then only trusted setup records ADRs and designs.
- **No live engine:** a live Architecture engine (Codex drafting) needs owner decision 2 and its own batch approval.
- **The full trace graph and orphan report** across all records is WP-P05-06.
- **Reviews:** AI self-review only (C-6).
