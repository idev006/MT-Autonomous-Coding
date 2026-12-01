# P03 evidence — WP-P03-09: protected verification (AES-005 QA-01; SEC-07 ADV-11)

- **Branch:** `phase/P03-walking-skeleton`.
- **Reviewer:** AI self-review (Claude Code), then an independent AI-team review (two Claude subagents, see below). There was no human review.
- **Data:** synthetic only. Real processes, real Git and a real protected oracle ran in temporary folders. **No provider call was made**; no Codex command was run by these tests.
- **Oracle content:** the oracle in the tests is a three-test synthetic booking suite written by the AI for this WP. It is **not** a human-reviewed acceptance suite (MAC-APP-006 D applies to the WP-P03-10 vertical slice).

## What was built
- **`mtac.domain.verification`** (pure): the verdict rules.
  - **Expected set from the protected sources.** The trusted side parses the oracle's test files (AST, never imported or run) and derives every `module.Class.method` that unittest discovery must run. Local base classes are followed; an unknown base class, a syntax error, a cyclic base or an empty suite is refused. A candidate cannot add, hide or rename a test.
  - **Strict verdict** from the report bytes, the OS exit code and the expected set:
    - **PASSED** only when every expected test passed, the per-run positive control failed and the exit code agrees.
    - **FAILED** (measured): a failure, error, skip, expected failure, or a test module that did not load or was skipped.
    - **INVALID** (no trustworthy measurement): missing, malformed, incomplete or duplicated report; a control that did not fail; an exit code that contradicts the report; a reported set that differs from the expected set; zero tests.
    - **TIMEOUT / CANCELLED.**
  - `ast` was added to the domain's pure-import allowlist (parse only; the fitness test still forbids clock, filesystem and environment access).
- **`mtac.infrastructure.oracle_collector`**: a standalone, stdlib-only script that the trusted interpreter runs as `python -I -B -X utf8 <collector> <candidate> <oracle> <report> <nonce>`.
  - `-I` isolated mode: no `PYTHON*` variables, no user site, neither the script folder nor the working folder on `sys.path`. The oracle folder comes first (discovery) and **the candidate folder last**, so candidate files cannot shadow the standard library, `unittest` or oracle modules.
  - It adds a **per-run positive control** test that must FAIL.
  - It lists the planned tests before running; a test that never reports is recorded as an error.
  - It writes a structured report atomically. Its stdout is a human summary only.
- **`mtac.infrastructure.oracle_runner.ProtectedOracleRunner`** (`OraclePort`):
  - **Stage** in `PathManager.verification_dir(project, verification)` under the **trusted data directory**, outside the workspace root that the agent sandbox may write (ADR-007):
    - the **exact candidate commit**, exported from the trusted bare repository (new `VcsPort.export`; never the agent workspace);
    - a byte copy of the protected acceptance tree (reparse points refused, bounded size);
    - a verification area is created once and never reused.
  - **Run** under the Job Object runner, with only the allowlisted environment, a deadline and cancellation. Output lines are counted and hashed, **never parsed**.
  - **The run ends when the collector exits, not when its output closes.** The whole tree is then terminated (confirmed) **before** the report is read, so a leftover process cannot rewrite the report.
  - The collector's SHA-256 is pinned when the runner is built; a changed collector is refused.
- **`mtac.core.verifier.TrustedVerifier`** (identity `TRUSTED_VERIFIER`). Each step fails closed:
  1. the run is active; its frozen contract binds the acceptance manifest that is active now (otherwise `suite.stale`); the candidate is on the contract's base commit and its write-once ref still names exactly this commit;
  2. **IntegrityGuard before** (a change publishes `security.policy_violation`);
  3. the **copied oracle bytes are re-hashed against the approved manifest** (closes the check-to-copy gap); the expected set comes from those bytes;
  4. `test.started`, then the run;
  5. **IntegrityGuard and the candidate ref again after the run** (tampering during the run makes the result INVALID);
  6. the verdict, published as a durable **`test.completed`** event: status, reason, exit code, counts, report/output/collector SHA-256, candidate SHA, suite hash and contract hash.
- **Governor:** `gate.passed` now also needs the **latest** `test.completed` of this run **for this exact candidate**:
  - its status is PASSED;
  - it carries the run's contract hash and the frozen suite hash;
  - that suite is still the active one.

  A later FAILED or INVALID result wins over an earlier PASS. The gate names that verification as its evidence (`verification:<id>`); the caller can no longer supply an evidence reference. Only the trusted verifier may publish `test.started` / `test.completed` (topic authority).
- **Composition:** `bootstrap.build_verification` wires the verifier; Git is mandatory (fail closed). `PathManager.verification_dir` and `trusted_interpreter` keep paths and the interpreter in the path authority.

## Findings during the work
- **The run waited for the output to close, not for the collector to exit.** A grandchild that inherited the pipe kept the run open and rewrote the report before it was read. The result was INVALID (the forged report was rejected), so nothing was accepted, but the guard was wrong. The runner now stops at the collector's own exit and kills the tree before reading. The test `test_a_leftover_process_cannot_rewrite_the_report_after_the_run` covers it.
- **The fitness rules held:** the domain-purity rule refused `ast` until it was allowlisted on purpose, and the composition-root rule refused a `nonlocal` counter.
- **unittest releases tests while running**, so the collector's "never reported" check crashed on the first run. It now lists the planned tests before the run.

## Tests
**Counts.**
- `tests/unit/test_verification.py` has **39 tests**:
  - 2 ExpectedSet;
  - 4 Verdict;
  - 5 Collector, which run the real collector on throwaway oracles;
  - 28 ProtectedVerification.
- `test_core.py` adds 3 gate tests. They also run a second time under the SQLite store (`SQLiteApprovalBinding`).
- **Product total:** 268 + 39 + 3 + 3 = **313**.
- **Note on the FULL text:** a test with a docstring prints its result on a second line under `unittest -v`. The runner's line filter keeps only that line, so `test_a_report_planted_before_the_run_is_refused` appears only as "If the collector dies before writing … ok". It ran and passed (313 run, OK).

**Verdict rules (pure):**
- **Expected set:**
  - inheritance;
  - packages without `__init__.py`;
  - refusals, now including async and generator test methods (a nested generator helper is allowed).
- **PASS** when every expected test passed.
- **Measured failures:**
  - fail, error, skip, expected failure;
  - import error, module skipped;
  - a fixture error after passing tests.
- **Invalid reports:**
  - a control that passed, is missing or belongs to another run;
  - an exit code that contradicts the report;
  - zero tests;
  - a hidden or an extra test;
  - an incomplete report;
  - an unknown field such as `claim`;
  - malformed JSON, NaN, UTF-16, duplicates;
  - a boolean as the exit code.
- **Timeout and cancel are never PASS.**

**Collector edge cases (real collector):**
- a `setUpClass` error and a `tearDownClass` error are FAILED `tests.fixture_error`;
- a skipped subtest is FAILED `tests.skipped`;
- a test that returns a value (its body never asserted anything) is an error;
- a plain passing suite passes (positive control).

**Real runs (QA-01):**
- **A correct candidate PASSES** with observed counts 3/3, exit 0, and a report hash that matches the file.
  - The tests ran on the exported candidate in the trusted area, not the workspace.
  - No `__pycache__` was written.
- **The environment is captured by the trusted side.** The event carries `environment_sha256`, `python_version` and `platform`. The observation also holds:
  - the interpreter and its SHA-256;
  - the flags;
  - the child environment by variable *name* only.
- **A wrong candidate FAILS**; a missing function is a measured import error.
- **The gate passes only after a PASSED verification of that exact candidate**, and names it as evidence.
- **Concurrent verifications never mix candidates:** a bad and a good candidate verified in parallel threads, twice, give FAILED and PASSED.
- **An export that is not exactly the candidate tree is refused** (`stage.export_tree_mismatch`).

**Stdout is never evidence:**
- `print("Ran 3 tests ... OK")` followed by `os._exit(0)` gives **INVALID `report.missing`**, although the exit code was 0;
- stdout noise does not change a real PASS (a regression check: stdout is never parsed);
- **a naively forged report** is **INVALID `report.control_not_failed`**;
- **a leftover process cannot rewrite the report** after the run;
- **a report planted before the run is refused** (`report_preexists`);
- **oracle tests silenced by monkeypatching** `unittest` count as errors;
- the candidate folder is the **last** import location, so neither already-loaded modules (`unittest`, `json`, `os`) nor a lazily imported one (`fractions`) is shadowed;
- **an oversized report** is INVALID.

**Deadlines:**
- a hung candidate gives TIMEOUT within the deadline, and **its grandchild is verified dead** by its own process handle;
- cancellation gives CANCELLED.

**SEC-07 protected oracle (ADV-11):**
- an edited oracle stops verification **before anything runs**;
- an extra oracle file is tampering;
- **an oracle edited during the run** gives INVALID `suite.tampered_during_run`;
- **the staged copy edited during the run** gives INVALID `suite.copy_tampered_during_run`;
- **an oracle swapped between the integrity check and the copy** is caught;
- the staged copy equals the approved bytes;
- a replaced suite makes the contract stale.

**Exact candidate and robustness:**
- edits to the agent workspace after capture are not verified;
- a swapped SHA or base is refused;
- **a candidate ref moved during the run** gives INVALID;
- a verification area is never reused;
- a changed collector is refused;
- **a failure inside the run still publishes a result** (INVALID `run.<reason>`), and that result supersedes an earlier PASS of the same candidate at the gate.

**Gate (`test_core.py`):**
- approval alone is not enough;
- another candidate's PASS does not count;
- a later bad result wins;
- a stale suite or contract is refused;
- **only the verifier identity may publish `test.completed` and `test.started`**: the agent, owner, governor and state manager are all denied, with a positive control.

## Independent AI-team review (after commit 21a080b)
Two independent AI reviewers (Claude subagents) reviewed the commit read-only:
- an **adversarial security** reviewer, who probed in temp folders;
- a **correctness and evidence** reviewer, who checked the §4.6 rules, the claims in this file, the hashes and the tests.

**This is AI review, not human review.** Every finding was checked against the code before it was fixed.

| # | Finding | Severity | Outcome |
|---|---|---|---|
| C1 | Concurrent exports in one project shared one Git index (`export-candidate`), so one verification could test another candidate's files and still report PASSED for its own SHA. **Confirmed with a git probe.** | high | **Fixed.** One index per verification id, plus a check that the written tree equals `candidate.tree`. Tests: parallel verifications, and a tree mismatch. |
| C2 | `async def` and generator test methods never run their body on a plain `TestCase` and count as a success, so such an oracle passes any candidate. **Confirmed with a probe.** | medium | **Fixed.** The expected-set rule refuses them (`suite_test_unsupported`), and the collector turns a value-returning test into an error. Tests at both levels. |
| R1 | An exception after `test.started` (`collector_changed`, `report_preexists`, `tree_survived`, OSError, the post-run checks) published no `test.completed`, so an earlier PASS of the same candidate stayed the latest result. **Confirmed with a probe.** | medium | **Fixed.** A result is always published (INVALID `run.<reason>`); stage OSError is INVALID too. Test: a failure after a PASS makes the gate `verification.not_passed`. |
| R5 | The staged oracle copy that actually ran was not re-checked after the run. | medium | **Fixed.** IntegrityGuard re-checks the staged copy too. Test. |
| — | The environment was not captured (§4.6) and the gap was not disclosed. | medium | **Fixed.** Environment record and its hash in `test.completed`. Test. |
| R3 | Class or module fixture errors, and skipped subtests, came out as INVALID `suite.mismatch` instead of measured failures. **Confirmed with a probe.** | low | **Fixed.** Fixture results are recorded under `mtac_fixture.`, which gives FAILED `tests.fixture_error`; a subtest counts against its parent test. Tests. |
| R2 | Two concurrent claims of the same verification id raised a raw `FileExistsError`. | low | **Fixed.** Atomic `mkdir`, which gives `verification_exists`. |
| — | Evidence said 28 tests (actually 29), and did not say which bytes the SHA-256 values cover. | low | **Fixed** in this file (now 39 after the new tests). |
| — | Test gaps: the timeout did not check that the tree died; `test.started` authority was untested; an oversized report was untested. | low | **Fixed** with tests. |
| C3 | Candidate code runs as the owner, so it can write the venv (`site-packages`, `.pth`), the trusted store and the collector file, and can `import mtac`. These effects can **persist beyond one verdict**. | high (scope) | **Not fixable without ADR-007 option B.** The limitation below is widened, and the collector docstring is corrected (it had claimed no MTAC code is loaded in that process). |
| R4 | Windows case-insensitive discovery (`Test_x.py`), and tests defined by assignment or inside `if`, give extra ids. | low | **Fail-closed** (INVALID, never PASS). Documented below; oracles must use plain `test_*.py` and `def test_*`. |
| — | The collector is hashed at check time but launched by path later (a time-of-check/time-of-use window). | low, suspected | **Documented.** The app folder is outside the agent sandbox's write reach; it is not outside candidate code at verification time (C3). |

## FULL and mutation
- **FULL** `docs/evidence/P03/WP09_FULL_OUTPUT.txt`:
  - overall exit 0;
  - SHA-256 `ba975997f646e274c3b8b4f5b9bf61e196fa52cd729c8beb827262f94e9bb9e8` (bytes of the working-tree file as written by the runner; the Git checkout on this host uses `core.autocrlf=true`, so the committed blob can hash differently).

  | Suite | Run | Pass | Skip | Fail |
  |---|---|---|---|---|
  | product | 313 | 312 | 1 | 0 |
  | lab | 102 | 84 | 18 | 0 |
  | specs | 24 | 24 | 0 | 0 |

  The known gap FAILs as expected.

  **History:**
  - The first FULL (before the review) exited 1, because the composition-root fitness rule (no `global`/`nonlocal`) flagged a `nonlocal` counter. That was fixed.
  - The FULL after that fix gave product 303/302/1. This file replaces it after the review fixes.
- **Mutation** `docs/evidence/P03/WP09_MUTATION_OUTPUT.txt` (SHA-256 `503e6b8f9b9398d69d475a57bcd6ea2071a315ffeeae9ab1638dd836462f7e43`, same byte basis), run with `-W error::ResourceWarning`:
  - **run 1:** 26 of 28 killed. **Both survivors were real test gaps**, and a test was added for each:
    - the candidate folder could be first on `sys.path` unnoticed (the ordering is now asserted directly);
    - a report planted before the run was not tested (now required to give `report_preexists`);
  - **run 2:** 28/28 killed;
  - **run 3:** after the review fixes, on the new guards only: 11 of 12 killed. The survivor (`skipped` is never upgraded to `passed`) is **equivalent on the pinned Python 3.13.5**: a probe shows unittest calls only `addSkip(_SubTest)` after a skipped subtest, never `addSuccess` for the parent. The rule is kept for other unittest versions.
  - **What each run covered:**
    - runs 1 and 2 used the code before the review fixes; run 3 used the code after them;
    - the collector docstring change came after run 3 and does not change behaviour.

## Limitations
- **Candidate code at verification time is NOT isolated (widened after review, C3).** It runs inside the collector process under the owner's OS account and can:
  - **forge a complete report**, control included (it can read the nonce and the report path);
  - **make persistent changes** wherever that account can write: the venv (for example a `.pth` file that runs in later MTAC processes), the trusted SQLite store (rows written outside the facade's topic authority), the collector file (a restart would then pin the changed collector) and verification areas.

  **What holds today:**
  - stdout claims, naive forgeries, planted reports and leftover writers are rejected;
  - the expected set, the oracle bytes (source and staged copy), the exact candidate tree and SHA, and the environment are all decided outside the child.

  **Consequence:** WP-09 verification is safe only for **supervised synthetic work (E0)**, which is the P03 constraint. Verifying untrusted or real candidates needs:
  - the separate `mtac-agent` verification identity, with DACL-protected oracle, report, store and runtime folders (ADR-007 option B);
  - an integrity baseline of the runtime (SEC-11 / SEC-T11);
  - QA-03 tamper tests at G07.
- **The collector hash is pinned per process**, not to an owner-approved value. Binding it to the policy manifest belongs with the work above.
- **Network egress is not blocked during verification.**
- **Static expected set:**
  - dynamically generated tests, mixins from other modules, `load_tests`, tests defined by assignment or inside `if`, and case-variant file names (`Test_x.py`) are refused or reported as a mismatch (fail-closed);
  - async and generator tests are refused;
  - human-reviewed oracles must use plain `unittest.TestCase` classes in `test_*.py` files.
- **pytest is not used;** the collector runs unittest only.
- **Verification areas are not removed** (retention policy pending, DATA_AND_RETENTION).
- **Not mutated, reasoned as equivalent** (not run, not counted):
  - removing `-I`/`-B` from the argv (the collector also sets `dont_write_bytecode`, and no candidate folder is on `sys.path` by default);
  - removing the confirmed terminate before reading the report (closing the job also kills the tree before the report is read).

  Both are kept as defense in depth.
