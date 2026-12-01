# P03 evidence — WP-P03-05: frozen run contract and protected SSOT/policy/acceptance

- **Requirements:** MAC-002 TRACE-01; SEC-07 (ADV-10, ADV-11).
- **Branch:** `phase/P03-walking-skeleton`.
- **Reviewer:** AI self-review (Claude Code). There was no independent human review.
- **Data:** synthetic only, in temporary folders.

## What was built
- **`mtac.domain.contract`:** the Frozen Run Contract (blueprint §7).
  - **What it binds:**
    - the exact approved requirement versions and content hashes;
    - the intent and SSOT hashes;
    - the **policy and acceptance manifest hashes**;
    - the exact base commit;
    - the provider, its version and a capabilities hash;
    - the configuration revision and hash;
    - runtime budget, deadline, attempts and workers;
    - permitted actions, approval references and publication scope.
  - **Hard limits:** `auto_merge=false` and `production_deploy=false` are enforced, with `max_workers=1`, `max_attempts≤3` and runtime ≤ 8 h (the ConfigManager ceilings).
  - **Canonical form:** sorted lists and a versioned hash scheme (`mtac-canonical-json-sha256-v1`), with a round trip from the stored form.
  - **`freeze_contract`:** accepts **only currently implementation-eligible** requirements (approved, unexpired, bound to this version and hash).
  - **`check_baseline` (TRACE-01):** reports `requirement_changed` (a new version **or** the same version with different content), `requirement_missing` or `requirement_not_approved`. An empty result means the baseline still holds.
- **`mtac.domain.manifest`:** protected manifests of kind POLICY, ACCEPTANCE or SSOT.
  - Each entry is a relative POSIX path with its SHA-256. Traversal, absolute, backslash and dot segments are rejected, and paths must be unique ignoring case.
  - **`compare`** is exact and reports changed, missing and extra files. An unreadable tree is also a violation.
- **Store (memory and SQLite):**
  - holds the **approved contract body** and the **active approved manifest per kind**;
  - re-hashes on read: a stored body or entry list altered behind the store is refused (`contract_hash_mismatch`, `manifest_hash_mismatch`);
  - **SQLite schema v2 through a real migration** (v1 → v2, one transaction per step). A WP-04 v1 database upgrades in place, keeping its epoch; its v1 contract rows have no body and are not usable until re-approved.
- **Core preflight on `run.start`.** It rejects:
  - a contract that is not approved for this project;
  - an **expired** contract;
  - a contract whose **config hash differs from the configuration as it is now** (the composition root re-reads the settings file);
  - a contract whose policy or acceptance manifest hash differs from the **currently approved** one: `contract.stale_policy` / `contract.stale_acceptance` (ADV-10/11, state side).
- **`mtac.core.integrity.IntegrityGuard`** with **`mtac.infrastructure.tree_hasher.FsTreeHasher`:**
  - re-hashes a protected tree through PathManager: validated under its root, **every reparse point refused** (even a junction to an empty folder), each file read through the handle-checked `open_confined`, and bounded;
  - compares the result with the approved manifest;
  - on any difference or unreadable tree, publishes a durable **`security.policy_violation`** event (authority `security_governor`; counts and a finding code only, **never file contents**) and returns the findings.
  - An agent can neither publish nor forge that event.
- **Composition root:** `build_core` wires the IntegrityGuard and the live config hash. The composition-root rule now also covers `IntegrityGuard` and `FsTreeHasher`.

## Tests (`tests/unit/test_contract_integrity.py`, 20 tests, including the 3 preflight tests re-run on SQLite)
- **Contract:**
  - the canonical hash is order-insensitive and round-trips;
  - an unknown hash scheme or a malformed stored form is refused;
  - 12 mandatory-term and hard-limit violations are each rejected;
  - freeze works only from approved and unexpired requirements in the same project;
  - **baseline:** unchanged, revised, removed, approval expired, and same-version forged content.
- **Manifests:** compare finds changed, missing and extra files; 7 bad path forms are rejected; case-insensitive duplicates are caught in both orders.
- **Preflight** (on memory **and** SQLite):
  - the exact contract starts;
  - a changed policy or acceptance manifest gives stale;
  - a config change gives stale;
  - an unapproved contract, another project's contract and an expired contract are each rejected.
- **SQLite storage:** round trip; detection of a tampered contract body or manifest; **v1 → v2 migration** of a real v1 database.
- **IntegrityGuard (ADV-10/11, real files):**
  - untouched trees pass and publish nothing;
  - **an edited policy** is found as `changed` and reported, with no contents in the event;
  - an **edited, added (`conftest.py`) or deleted acceptance test** is each detected;
  - a junction inside the tree, including one to an empty folder, is a violation;
  - a tree outside its root is unreadable;
  - a missing manifest, an agent identity and an agent forging a violation are each refused.
- **Existing suites:** updated to register real frozen contracts and manifests, and still green on memory and SQLite.
- **FULL:** `docs/evidence/P03/WP05_FULL_OUTPUT.txt`, overall exit 0, SHA-256 `ca97c6148ad4b12e58418589befea97761f697b6af7be43a21d558076edf9eca`.

  | Suite | Run | Pass | Skip | Fail |
  |---|---|---|---|---|
  | product | 217 | 216 | 1 | 0 |
  | lab | 102 | 84 | 18 | 0 |
  | specs | 24 | 24 | 0 | 0 |

  The known gap FAILs as expected.
- **Mutation check** (`docs/evidence/P03/WP05_MUTATION_OUTPUT.txt`):
  - **run 1:** 20 of 24 killed;
  - **the 4 not killed:**
    - **3 real test gaps:** same-version forged content in the baseline; case-insensitive duplicates in the reverse order; a junction to an empty folder. Tests were added for all three;
    - **1 equivalent mutation of mine** (`IF NOT EXISTS`), replaced by a meaningful one (skipping the v2 migration);
  - **run 2:** all 24 re-run, **24/24 killed**.

## Limitations
- **Detection is the second line of defense.** The first is OS isolation (ADR-007), which puts policy and oracle files outside the candidate's write reach. That placement, and verification against the protected oracle, come in WP-P03-09.
- **Requirements are not persisted yet.** `check_baseline` is tested in the domain; the core does not yet re-check requirement baselines at run start. Contract and manifest approval are trusted-setup calls (the owner's approval record is the caller's duty); no `contract.approve` or `manifest.approve` command exists yet.
- **The SSOT manifest kind is supported but not yet bound in the contract;** only policy and acceptance are checked at preflight. The `ssot_hash` field is bound as a hash only.
- **Run state:** the run stays INITIALIZING. The preflight transition to RUNNING arrives with execution (WP-08).
