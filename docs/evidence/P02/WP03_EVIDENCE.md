# P02 evidence — WP-P02-03 (ConfigManager, configuration SSOT) and the bootstrap order

- **Branch:** `phase/P02-discovery`.
- **Owner directive (2026-11-30):** "เรื่องพาทต่างๆ ควรดำเนินการผ่าน PathManager ที่สร้างขึ้น การตั้งค่าต่างๆ ควร SSOT" (paths go through the PathManager; settings have a single source of truth).
- **Reviewer:** AI self-review (Claude Code). There was no independent human review.
- **Data:** synthetic and temporary roots only. The real LocalAppData was never written.

## What was built
- **`mtac.platform.config`** (blueprint §4.3, AES-003):
  - `SCHEMA` is the only place a setting, its type, default, limits, choices and security ceiling are defined.
  - Merge order: defaults < user file < project < run, with the origin recorded per value.
  - Strict types (bool is not int); unknown sections and keys are rejected.
  - Hard ceilings in every layer: `auto_merge`, `production_deploy`, `workspace_network_access`, `unattended_runs` and `auto_paid_fallback` must be false; `require_test_evidence` and `require_independent_review` must be true.
  - The run layer may only set fields marked run-overridable.
  - The settings file is `settings.toml` inside `PathManager.config_dir()` and nowhere else.
  - Writes: a lock, revision CAS, a temp file that is re-parsed before `os.replace`, and a `.bak` of the previous file.
  - A failed migration leaves the file untouched.
  - Errors never echo values, so credentials cannot leak through error text.
  - Snapshots are read-only and carry a SHA-256 hash of the canonical content. `live_changes_allowed` permits mid-run changes only to fields marked live (appearance).
  - No environment variables are read.
- **`mtac.bootstrap.build_platform`** (seed of WP-P02-04) fixes the order:
  1. known-folder roots;
  2. ConfigManager;
  3. the effective PathManager, rebuilt with `paths.workspace_root`. That value is validated by the PathManager's own lexical policy.
- **`PathManager.check_root_text`** gives ConfigManager the path policy without duplicating it.
- **Fitness tests, `tests/architecture/test_central_paths_and_config.py`** (AST over `src/mtac`):
  - only `platform/paths.py` and `platform/winfolders.py` may use `os.environ`/`getenv`/`getcwd`, `Path.cwd`/`Path.home`, `expanduser`/`expandvars`, `tempfile`, or drive/profile/AppData path literals;
  - no environment variables anywhere;
  - only `platform/config.py` may import `tomllib`/`configparser` or name `settings.toml`;
  - a negative control proves the checker detects each violation kind.
  - These tests caught two real violations during the work, both fixed: a `settings.toml` literal in paths.py, and a `%s%s` format literal that matched the env-var pattern.

| RTM case | Test (`tests/unit/test_config.py`) | Result |
|---|---|---|
| CFG-01 precedence/origin | defaults with no file (and no file created); default < user < project < run with origins; deterministic hash | PASS |
| CFG-02 malformed/migration rollback | 10 malformed/invalid files (bad TOML, missing or future version, unknown section/key, string or bool for int, range, choice, non-table); failed migration leaves the file byte-identical and also blocks update; successful migration | PASS (migration exercised with a test-injected v2 schema; no real v2 exists yet) |
| CFG-03 concurrent update | stale revision is `ConfigConflict`; 4 threads × 5 updates with retry end at revision 20 with no lost update and no temp file; lock timeout is a conflict; Unicode, backslash and quote round trip with `.bak` | PASS (threads in one process; multi-process contention not tested) |
| CFG-04 frozen contract | snapshot attribute and mapping writes rejected; old snapshot and hash unchanged after update; only live fields may change mid-run | PASS |
| CFG-05 credential redaction, policy override denial | `api_key`/`token` keys rejected and secret absent from errors and file; all 7 ceilings rejected via project layer, update and file; run layer limited; UNC, relative, traversal and ADS workspace roots rejected | PASS |
| PATH-06 bootstrap | default workspace with no settings; `paths.workspace_root` from the settings file reaches `PathManager.workspace_dir`; config file stays in `config_dir` | PASS for the bootstrap order (real known-folder write not exercised, by design) |

## Commands and results
- Product suite: `.env\Scripts\python.exe -m unittest discover -s tests -t . -v` gives **38 run / 37 pass / 1 skip / 0 fail**. The skip is the PATH-04 symlink variant (privilege 1314).
- FULL: `lab/p01/tools/run_suite.py`, overall exit 0. Output with SHA-256 of `src/`, `tests/` and `pyproject.toml`: `docs/evidence/P02/WP03_FULL_OUTPUT.txt`.
  - lab: 102 run, OK, 18 skipped;
  - product: 38, OK, 1 skipped;
  - specs: 9 + 6 + 5 + 4 OK;
  - the known gap FAILs as recorded (expected).
- Key hashes:
  - `src/mtac/platform/config.py` `87922e0c…`
  - `src/mtac/platform/paths.py` `ff43b8b3…`
  - `src/mtac/bootstrap.py` `f7a7542f…`

## Limitations
- The TOML writer is minimal and covers this schema only (flat tables of str/int/bool). Every write is re-parsed before install.
- The lock is `msvcrt` byte-range locking on Windows (ADR-026 target). Multi-process contention is not yet tested.
- The project-override layer is accepted as a dict. Its approval and persistence belong to the project domain (WP-P02-05).
- There are no settings commands for CLI or UI yet; they come with the shells.
- `ui_font` and `cancel_deadline_seconds` were added to the §4.3 example schema to carry recorded decisions (ADR-013 font pin, ADR-027 deadline). These are derived from approved decisions, not new scope.
