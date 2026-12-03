# WP-P05-00 evidence — TRACE-01 carry-in (G03 C-4)

- **Branch:** `phase/P05-design`. The base is `2622b3b`; the commit is in the handover update.
- **Data:** synthetic only.
- **Live use:** none. No Codex run, no model call, no network and no ACL change.
- **Requirements:** MAC-002 TRACE-01 and INT-08. This closes the two TRACE-01 gaps that G03 accepted as PARTIAL (C-4):
  - the core did not re-check requirement baselines at run start;
  - the SSOT manifest was not bound in the contract.

## What was found first
The trusted store held **no requirements at all**. `check_baseline` existed (WP-P03-05), but only tests called it, so nothing in the core could re-check it. The P03 slice's frozen `ssot_hash` was the SHA-256 of one file (`APPROVAL_REGISTER.md`), not an approved SSOT manifest, and preflight never compared it with anything.

## What changed
| Item | Change | Requirement |
|---|---|---|
| Requirement record (`sqlite_store.py` schema **v9**, `memory_store.py`, `ports/store.py`) | New `requirement_version` table: one row per revision, append-only (UPDATE and DELETE abort). The latest revision is the current state.<ul><li>A trigger refuses a revision that is not above the last one, and the store also requires exactly the next revision.</li><li>A CHECK keeps an approval only on an APPROVED row.</li><li>Rows are scoped by project (foreign key).</li><li>On read, the content hash is recomputed from the text and compared (`requirement_hash_mismatch`).</li><li>Unit-of-work methods `requirements(project_id)` and `put_requirement(req)`, plus the trusted-setup `register_requirement`, in both stores.</li></ul> | TRACE-01 |
| Run-start preflight (`core/facade.py`) | After the contract, deadline, configuration and manifest checks, the preflight now also: <ul><li>checks the **SSOT** manifest like POLICY and ACCEPTANCE: a missing or replaced one gives `contract.stale_ssot`;</li><li>calls `check_baseline` against the stored requirements of this project: a frozen requirement that is missing, changed (version or content hash) or no longer implementation-eligible (approval lost or expired) gives `contract.stale_baseline`.</li></ul>A refusal records nothing: no run, event or receipt (the transaction rolls back), as for the other stale-contract refusals. | TRACE-01; SEC-07 |
| Contract (`domain/contract.py`) | Docstring: `ssot_hash` is the hash of the approved SSOT manifest. The schema is unchanged. | TRACE-01 |
| P03 slice tool (`tools/p03_slice.py`) | Setup now copies `APPROVAL_REGISTER.md` into a protected `ssot` folder, registers its SSOT manifest, and records the slice requirement as captured → confirmed → approved by the owner (MAC-APP-013). The contract freezes that record's version and hash. The approved oracle (MAC-APP-014) is unchanged. | TRACE-01 |
| Test fixtures (`tests/unit/contract_fixtures.py`) | The demo contract now freezes a real approved requirement and the SSOT manifest's hash, instead of invented hashes. `register_baseline` records both. | — |

A refused start answers with a typed error code (`contract.stale_baseline`, `contract.stale_ssot`), not a durable event. This matches how P03 refuses a stale policy or acceptance manifest. P05_PLAN's wording "typed event" is corrected to "typed refusal".

## Tests and results
- **New:** `tests/unit/test_baseline_preflight.py`, **35 tests**. The preflight and store cases run on both MemoryStore and SQLite.
  - **Preflight:**
    - a matching baseline starts;
    - a revised requirement → stale;
    - revised and re-approved, the old contract is still stale (it names version 1);
    - lost approval → stale;
    - expired approval → stale after expiry, valid before;
    - a requirement never recorded → stale;
    - another project's approved requirement does not count;
    - a replaced SSOT manifest → stale, and restoring it starts again;
    - no SSOT manifest → stale.
    - Each refusal is checked to leave the store unchanged.
  - **check_baseline directly** (added after mutation run 1):
    - another project's identical requirement is not this baseline;
    - a new version with the same text is still a change.
  - **Record:**
    - round trip, latest revision wins;
    - revisions in order only;
    - refusals (not a requirement, unknown project, read-only);
    - projects kept apart;
    - a failed transaction records nothing.
  - **SQLite only:**
    - rows are append-only;
    - the database refuses out-of-order and unapproved-with-approval rows;
    - altered text is detected on read;
    - the approval, with its expiry, survives a restart.
- **Updated:**
  - `test_contract_integrity`: the SSOT manifest and requirement now round-trip, and the missing-manifest case uses a project without manifests;
  - `test_verification`: setup records the baseline;
  - every existing run-start test now runs through the new checks.
- **FULL** on the working tree (`docs/evidence/P05/WP00_FULL_OUTPUT.txt`, SHA-256 `c8eb2b9e…`). Every suite exited 0; the known-gap check exited 1, as expected.

  | Suite | Run | Pass | Skip |
  |---|---|---|---|
  | Product | 598 | 597 | 1 |
  | Lab | 102 | 84 | 18 |
  | Specs | 24 | 24 | 0 |

- **Mutation check** (`docs/evidence/P05/WP00_MUTATION_OUTPUT.txt`, SHA-256 `923ec08f…`). Scratch copy; tests `test_baseline_preflight` and `test_contract_integrity`.
  - **Run 1:** 17/19. Both survivors were real test gaps in direct use of `check_baseline`:
    - the project filter (a caller passing unfiltered requirements);
    - the version comparison (a new version with the same text keeps the content hash).

    The two tests above were added.
  - **Run 2:** the 2 survivors, 2/2 killed. **Final: 19/19.**
  - The mutants covered: SSOT in the preflight; the baseline call; each `check_baseline` branch; the SQLite latest-revision query, hash check, order check, order trigger, approval CHECK, both write-once triggers, expiry round trip and project check; the MemoryStore order check, latest revision and project filter.

## What this does not do
- **Who writes requirements:** only trusted setup (`register_requirement`) records them today. The owner's commands to capture, confirm, approve and revise them through the facade and CLI come in WP-P05-02/07, with the baseline record (HG-02).
- **Mid-run changes:** the check runs at run start. A requirement changed during a run is caught at the next start. Stopping affected work during a run belongs with the run loop (P06).
- **Intent hash:** `intent_hash` is still not compared with a stored intent model. The intent model is not in the trusted store; it comes with the BRD records (WP-P05-01).
- **Existing databases:** schema v9 adds an empty table. An existing store has no requirement rows, so its old contracts are refused at run start until the requirement is recorded. This fails closed, and all earlier data was synthetic.
- **Reviews:** AI self-review only (C-6).
