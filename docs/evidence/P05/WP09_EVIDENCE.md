# WP-P05-09 evidence — G05 decision packet and the design offered for acceptance

- **Branch:** `phase/P05-design`. Code candidate `3d3a08e` (the design builder and its tests); the packet commit changes documentation and evidence only.
- **Data:** synthetic only. **Live use:** none. No provider call, no network, no ACL change.
- **Requirements:** P05 plan row WP-P05-09 ("row-by-row packet; FULL, mutation and suite outputs; one design accepted by the owner on a synthetic project; receipt on decision"); MASTER_BLUEPRINT §10 "G05 design accepted"; P05 owner decision 3.

## What was built
| Item | Where | Behaviour |
|---|---|---|
| G05 design builder | `tests/g05/design_g05.py` | <ul><li>Builds a synthetic room-booking project through the real core facade, using the G05 harness and its fixed clock, from the owner's brief to the acceptance design.</li><li>Reuses the corpus booking intake, BRD and PRD (the requirement renamed `r-no-double-booking`, as in P03), and adds its own ADR `adr-slots` (half-open slots, two options, a full decision matrix), two design elements, two tasks and six acceptance criteria.</li><li>The protected acceptance manifest is the P03 oracle `test_no_double_booking.py` (SHA-256 `ac11d034…`, pinned in `test_slice_oracle.py`, reviewed by the owner under MAC-APP-013 option ก). The six criteria cite all nine of its tests.</li><li>`python -m tests.g05.design_g05` prints every view (intent, requirements, interview, baseline, BRD, PRD, ADR, design, backlog with acceptance) and the content hash of each record.</li></ul> |
| The design document | `docs/evidence/P05/G05_DESIGN.md` | APPROVED, trace clean: 1/1 requirement both ways, 38 edges, no finding. Build approvals use the synthetic `TEST-G05`. |
| Decision packet | `docs/handover/G05_DECISION_PACKET.md` | Row by row, with a Thai summary, the candidate, FULL, suite and mutation results, findings and the recommendation. |

**Engineering decisions (delegated, shown for review):**
- **The design follows the P03 task, not the corpus booking base.** The corpus base has a store task and a durability ADR that the P03 oracle does not test; a criterion for them would have no honest oracle. The offered design is the `can_book` rule only.
- **The CRLF form of the oracle is normalised to LF** before hashing, so a Windows checkout gives the pinned hash.

## Tests and results
- **New:** `tests/unit/test_g05_design.py`, **9 tests**: the design is APPROVED with a clean trace; the manifest is the pinned P03 oracle (also from a CRLF copy); every oracle test is cited and every citation exists; the six records are approved and bound, with their hashes in the document; the document is deterministic, has every view and no local path; the committed document equals a fresh build; the trace line; a dropped criterion is seen.
- **G05 suite on the candidate:** `docs/evidence/P05/G05_SUITE_OUTPUT.txt`, exit 0, 67/67, byte-identical to `WP08_SUITE_OUTPUT.txt`.
- **FULL on the candidate** (clean working tree): `docs/evidence/P05/G05_FULL_OUTPUT.txt`, overall PASS: product 943/942/1, lab 102/84/18, specs 24/24; the known gap exits 1 as expected.
- **Mutation** (`docs/evidence/P05/WP09_MUTATION_OUTPUT.txt`): run 1 5/7; two tests were added (the CRLF oracle, the trace line); run 2 6/7; the remaining mutant inserted a no-op replacement in front of the real one, so it changed nothing; rewritten, run 3 **7/7**.

## What this does not do
- **No G05 decision and no design acceptance.** Both are the owner's (decision 3 and the gate decision).
- **The build's approvals are synthetic** (`TEST-G05`). The owner's acceptance is a separate record that binds the content hashes in `G05_DESIGN.md`.
- **The design was written by the AI** in the session as a synthetic fixture (no live drafting, decision 2).
