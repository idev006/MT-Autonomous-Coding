# P02 evidence — developer setup workflow (`setup.bat`, blueprint §4.7, BAT-01/BAT-02)

- **Owner request (2026-11-30):** design a complete and easy install workflow; the owner then chose "Build setup.bat", with the name kept as `setup.bat` per §4.7.
- **Reviewer:** AI self-review (Claude Code). There was no independent human review.
- **Scope:** developer machines only. The end-user installer (no Python required) is P12/G12.

## Design
- **Batch is thin:** the root `.bat` files only find an interpreter and forward arguments, using `%~dp0`, quoted paths, an isolated `-I` interpreter and the exit status. Every rule lives in `tools/dev.py`, so no business rule is duplicated.
- **`setup.bat`:**
  1. Find Python: `--python <path>` first, then `py -3.13`, then `python`. The interpreter must be 3.13 x64, otherwise exit 11. If it is not the approved 3.13.5 (G01 T01) setup only warns.
  2. Create or verify the repo-local `.venv`. A broken venv is never silently replaced: `--recreate` is required, and it deletes only a plain venv directory.
  3. `pip install --require-hashes --no-deps --only-binary=:all:` from the pinned files, per profile (`core`/`dev`/`packaging`), then `pip check`. `--wheelhouse` installs offline.
  4. Link `src/` with a `.pth` file (no editable build, so setuptools is not needed) and verify that `import mtac` resolves to `src/`.
  5. Write a receipt to `.venv\mtac-setup.json` (interpreter and its SHA-256, requirement-file hashes).
  6. Run doctor.
  7. Run the QUICK tests.
- **`doctor`** is read-only:
  - interpreter;
  - `.venv`;
  - mtac import and PathManager bootstrap (creates nothing);
  - git;
  - codex;
  - the MTAC Codex home (keyring store set, `auth.json` absent; checked by **existence only, never opened**);
  - free memory against the 1536 MB reserve;
  - disk.
  - It never installs anything and never stores credentials.
- **`clean`** removes only `__pycache__`, `build`, `dist`, `.pytest_cache` and `*.egg-info` inside the repository. It never follows or removes reparse points or junctions, never touches `.git`, `.venv` or `.env`, and re-checks every target's real path before deleting.
- **Exit codes:**

  | Code | Meaning |
  |---|---|
  | 0 | OK |
  | 1 | `.venv` missing (wrapper) |
  | 2 | usage error |
  | 10 | no interpreter |
  | 11 | wrong interpreter |
  | 20 | venv problem |
  | 30 | dependency install failed |
  | 31 | `src/` link failed |
  | 40 | doctor FAIL |
  | 50 | tests failed |
  | 60 | clean refused |

## Runs on the target host (ADR-026)
| Run | Command | Result |
|---|---|---|
| fresh | `setup.bat --python <NuGet 3.13.5>` | exit 0 in 73 s: `.venv` created (3.13.5 x64), 7 pinned packages installed **from the pip cache (0 downloads)**, `pip check` clean, src linked, receipt written, doctor 8 OK / 0 WARN / 0 FAIL, QUICK 77 run / 1 skip |
| idempotent | same command with `--no-test` | exit 0: `.venv present`, packages already satisfied |
| no interpreter | `--python C:\nope\python.exe` | exit 10 |
| empty `--python` | `--python ""` | **first try: silently fell back to `py -3.13`.** Fixed to exit 2 and now tested |
| unapproved patch | fallback picked `py -3.13` = 3.13.2 | **finding:** the host's `py -3.13` is not the approved 3.13.5. Setup and doctor now WARN; use `--python` |
| wrong version | Python 3.14 | exit 11, no side effects (test) |
| wrappers | `doctor.bat` and `clean.bat --dry-run` | exit 0; dry run listed 4 `__pycache__` directories |

## Tests (`tests/unit/test_dev_tools.py`, 9 tests)
- **BAT-01:**
  - every wrapper follows the §4.7 template (CRLF, `pushd "%~dp0"`, `-I`, `exit /b %RESULT%`, no pip/rmdir/del/mklink logic);
  - a missing `.venv` gives exit 1;
  - exit codes and arguments with spaces and Thai text propagate through `doctor`/`test`/`clean`/`test-full` from an unrelated CWD in a Thai-named directory;
  - `setup.bat` forwards to `dev.py` with the given interpreter.
- **BAT-02:**
  - bad interpreter choices give exits 2/10/11 and leave the real `.venv` unchanged;
  - usage errors give exit 2;
  - clean removes only generated directories;
  - two junctions (one named `build`) pointing outside the repo are neither followed nor removed, and the outside content is intact;
  - a dry run removes nothing.

## FULL
- `test-full.bat --out docs/evidence/P02/SETUP_FULL_OUTPUT.txt`: overall exit 0, interpreter `.venv` 3.13.5.
  - lab: 102, OK, 18 skipped;
  - product: 86, OK, 1 skipped;
  - specs: all OK;
  - the known gap FAILs as expected.
- The runner now also hashes `tools/*.py` and the root `*.bat` files.

## Changes and limitations
- **Hooks and docs:** the Claude Code hooks and the live docs (handover, test plan, lab README, tool usage lines) now use `.venv`. Historical evidence files keep the commands that were actually run (`.env`).
- **`.env` is kept, not deleted:** `lab/p01/adr007b/agent_probe.ps1` (recorded ADR-007 B tooling, run as `mtac-agent`) still uses it, and its sandbox ACLs were verified against that location. Moving it requires re-running that ADR-007 B check. Deleting `.env` is left to the owner.
- **Dependency pins:** the `dev`/`packaging` profiles reuse the P01 lab pin files. Product dependency pins get their own file when a product dependency is added.
- **Clean-machine smoke** (no cache, no network, fresh user) is not done. It moves to G12 (MAC-APP-006).
- **Wrappers not yet created:** `run`, `run-cli`, `run-worker`, `lint`, `build`, `package` and the other `test-*` tiers wait for the commands they would wrap.
