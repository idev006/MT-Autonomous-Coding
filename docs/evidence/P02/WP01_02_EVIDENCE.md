# P02 evidence — WP-P02-01 (package bootstrap) and WP-P02-02 (PathManager)

- **Branch:** `phase/P02-discovery`, based on `e76ec1d` (G01 PASS, MAC-APP-008).
- **Target host:** ADR-026.
- **Reviewer:** AI self-review (Claude Code). There was no independent human review.
- **Data:** synthetic and temporary only. The real LocalAppData was never written.

## WP-P02-01 package bootstrap (AES-004 / ARCH-01 subset)
- **`pyproject.toml`:** setuptools src layout, `requires-python >=3.13,<3.14`, MIT, **no runtime dependencies**.
- **Wheel build:** the wheel built offline (`pip wheel . --no-deps --no-build-isolation --no-index`, exit 0). It contains exactly `mtac/__init__.py`, `mtac/platform/{__init__,paths,winfolders}.py`. The `*.egg-info` build artefact was removed and is now gitignored.
- **Import rules:** `tests/architecture/test_imports.py` (6 tests) checks, by AST:
  - no lab-spike imports;
  - Qt only in shells;
  - domain, ports and core free of sqlite/Qt/providers/infrastructure/engines/shells;
  - platform has no upward dependency.
  - The negative control confirms the checker detects violations.

## WP-P02-02 PathManager (AES-002)
- **Module:** `mtac.platform.paths` (contract names from §4.2). Windows bootstrap in `mtac.platform.winfolders` (`SHGetKnownFolderPath`, `GetFinalPathNameByHandleW`).
- **Dependency decision:** `platformdirs` is not added. ADR-026 makes Windows the only v1.0 target; recorded in `docs/roadmap/P02_PLAN.md`.

| RTM case | Test | Result |
|---|---|---|
| PATH-01 drive, CWD, Unicode, spaces | roots under a temp path with Thai text and spaces; same result from a different CWD; roots on C: and F: with cross-drive confinement | PASS |
| PATH-02 source, wheel, bundle | resource-name validation, missing resource is typed; wheel contents verified | PARTIAL: no packaged resources exist yet, and bundle resolution is untested |
| PATH-03 nonexistent or denied | validating a not-yet-existing path is allowed; a parent with a Deny(W,AD) ACE gives `cannot_create:PermissionError`, and the ACE is removed afterwards | PASS |
| PATH-04 traversal, symlink, junction, race | lexical: traversal, ADS, device names (incl. `com1.txt`), trailing dot/space, invalid characters, UNC, `\\?\`, relative. A real junction escape is rejected (`reparse_point`); in lax mode it gives `resolves_outside_root`. **Race:** a directory is swapped for a junction after validation, and the handle check reports `handle_outside_root`. Symlink: **SKIPPED** (privilege 1314, Developer Mode off); the junction case covers reparse escapes | PASS (symlink variant skipped, not passed) |
| PATH-05 isolated project roots | invalid IDs rejected, including the device names `con/nul/com1/lpt9` (a flaw found and fixed during WP-02); a path in another project is `outside_root` | PASS |
| PATH-06 config-root bootstrap and migration | `default_roots()` comes from the LocalAppData known folder, independent of CWD, and creates nothing; workspace override | PARTIAL: migration belongs to WP-P02-03 (ConfigManager) |

## Commands and results
- Product suite: `.env\Scripts\python.exe -m unittest discover -s tests -t . -v` gives **16 run / 15 pass / 1 skip / 0 fail**.
- FULL output with source SHA-256 values: `docs/evidence/P02/WP01_02_FULL_OUTPUT.txt`.
  - lab 102 run / 89 pass / 13 skip / 0 fail;
  - product 16 / 15 / 1 skip;
  - specs 24/24;
  - the known gap FAILs as recorded.
- **Hooks:** the Claude Code hooks now also watch `src/` and `tests/` and run the product suite.

## Limitations
- `unittest` rather than pytest (no new dependency yet).
- PathManager is not a sandbox (ADR-007).
- There is no fully TOCTOU-free operation set for directory creation yet; only the open path is handle-checked.
- PATH-02 and PATH-06 are partial until packaged resources and ConfigManager exist.
