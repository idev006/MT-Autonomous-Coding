# P03 evidence — WP-P03-09: protected verification (AES-005 QA-01; SEC-07 ADV-11)

- **Branch:** `phase/P03-walking-skeleton`.
- **Reviewer:** AI self-review (Claude Code). There was no independent human review.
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

## Tests (`tests/unit/test_verification.py`, 28 tests; `test_core.py` +3 gate tests)
- **Verdict rules (pure):** the expected set (inheritance, packages without `__init__.py`, refusals); PASS; measured failures (fail, error, skip, expected failure, import error, module skipped); invalid reports (control passed, missing or foreign; exit contradicts the report; zero tests; a hidden or an extra test; incomplete; an unknown field such as `claim`; malformed JSON, NaN, UTF-16, duplicates; a boolean as exit code); timeout and cancel are never PASS.
- **Real runs (QA-01):**
  - a correct candidate PASSES with observed counts 3/3, exit 0 and a report hash that matches the file; the tests ran on the exported candidate in the trusted area (not the workspace) and no `__pycache__` was written;
  - a wrong candidate FAILS; a missing function is a measured import error;
  - **the gate passes only after a PASSED verification of that exact candidate**, and names it as evidence.
- **Stdout is never evidence:**
  - `print("Ran 3 tests ... OK")` plus `os._exit(0)` gives **INVALID `report.missing`** although the exit code was 0;
  - stdout noise such as `FAILED (failures=99)` does not change a real PASS;
  - **a naively forged report** (all tests "passed", no control) is **INVALID `report.control_not_failed`**;
  - **a leftover process cannot rewrite the report** after the run;
  - **oracle tests silenced by monkeypatching** `unittest` count as errors (FAILED, 3 errors);
  - candidate `unittest.py`, `json.py` and `os.py` do not shadow the standard library.
- **Deadlines:** a hung candidate gives TIMEOUT within the deadline (tree killed); cancellation gives CANCELLED.
- **SEC-07 protected oracle (ADV-11):**
  - an edited oracle stops verification **before anything runs** (`suite.tampered`, `security.policy_violation`, no `test.started`);
  - an extra oracle file is tampering;
  - **an oracle edited by the candidate during the run** gives INVALID `suite.tampered_during_run`;
  - **an oracle swapped between the integrity check and the copy** is caught by re-hashing the copied bytes;
  - the staged copy equals the approved bytes;
  - a replaced suite makes the contract stale.
- **Exact candidate:**
  - edits to the agent workspace after capture are not verified;
  - a swapped SHA or base is refused;
  - **a candidate ref moved during the run** gives INVALID;
  - a verification area is never reused;
  - a changed collector is refused.
- **Gate (`test_core.py`):**
  - approval alone is not enough;
  - another candidate's PASS does not count;
  - a later bad result wins;
  - stale suite or contract;
  - only the verifier identity may publish results (agent, owner, governor and state manager are all denied).
- **FULL:** `docs/evidence/P03/WP09_FULL_OUTPUT.txt`, overall exit 0, SHA-256 `22bc0c891e6f5322a0c698694362b0102134973e8f04573f2d19e6199de8f787`.

  | Suite | Run | Pass | Skip | Fail |
  |---|---|---|---|---|
  | product | 303 | 302 | 1 | 0 |
  | lab | 102 | 84 | 18 | 0 |
  | specs | 24 | 24 | 0 | 0 |

  The known gap FAILs as expected. The first FULL attempt exited 1: the composition-root fitness rule (no `global`/`nonlocal`) flagged a `nonlocal` output-line counter in the oracle runner. It was replaced by a local counter object, and FULL was re-run.
- **Mutation check** (`docs/evidence/P03/WP09_MUTATION_OUTPUT.txt`, SHA-256 `be8c6288cae6118acd27db610432cce9586c070cf846be762b8ceac43f3ec575`; tests `test_verification` + `test_core`, `-W error::ResourceWarning`):
  - **run 1:** 26 of 28 killed. **Both survivors were real test gaps**, and a test was added for each:
    - putting the candidate folder **first** on `sys.path` went unnoticed. The shadowing test used `unittest`/`json`/`os`, which the collector has already imported, so it never checked the ordering. A candidate now asserts it is the last import location, and a lazily imported stdlib module (`fractions`) is not shadowed;
    - nothing tested the refusal of a **report planted before the run**. Without it, a forged report would be read whenever the collector dies before writing its own. A test now plants a perfect-looking forgery and requires `report_preexists`;
  - **run 2:** 28/28 killed.
  - Runs 1 and 2 used the oracle runner before the `nonlocal` counter change; that change touches only the output-line count, which no mutant targets.

## Limitations
- **Same-process forgery is not prevented.** Candidate code runs inside the collector process, under MTAC's own OS identity, so a deliberately malicious candidate can forge a complete report, control included (it can read the nonce and the report path). What holds today:
  - stdout claims and naive forgeries are rejected;
  - the expected set, the oracle bytes, the candidate SHA and the post-run integrity checks are all decided outside the child.

  The full mitigation is the separate `mtac-agent` verification identity with DACL-protected oracle and report folders (ADR-007 option B), plus QA-03 tamper tests at G07. This is acceptable only for supervised synthetic work (E0).
- **Verification runs as the owner's identity.** The agent sandbox cannot write the trusted data directory (P01 T06/T09 canaries), but candidate code at verification time is not sandboxed. Network egress is not blocked during verification yet.
- **Static expected set:** dynamically generated tests, mixins from other modules and `load_tests` protocols are refused or reported as a mismatch. Human-reviewed oracles must use plain `unittest.TestCase` classes.
- **pytest** is not used; the collector runs unittest only.
- **Verification areas are not removed** (retention policy pending, DATA_AND_RETENTION).
- **Not mutated, reasoned as equivalent** (not run, not counted): removing `-I`/`-B` from the argv (the collector also sets `dont_write_bytecode`, and no candidate folder is on `sys.path` by default); removing the confirmed terminate before reading the report (closing the job also kills the tree before the report is read). Both are kept as defense in depth.
