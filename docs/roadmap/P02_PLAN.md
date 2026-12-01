# P02 — Discovery skeleton: work packages and READY records

**Phase:** P02, after G01 PASS (MAC-APP-008).
**Exit gate G02:** validated understanding, plus path and config tests (PATH-01–06, CFG-01–05, INT-T01–04, PROJ-01 per the RTM).
**Branch:** `phase/P02-discovery`, from `e76ec1d`.
**Data:** synthetic only.
**Binding constraints (MAC-APP-008):** ADR-003/007/013/020/024/026/027; supervised synthetic work; no unattended runs; no real code.

This is a derived plan, not new scope. Contracts come from the blueprint §4.1–4.3 and §5, plus the RTM. Following IMPLEMENTATION_GUIDE.md, lab code is not promoted into `src/`: everything is re-designed and re-tested against the contracts.

## Engineering rules for P02
- **Layout:** `src/mtac/...` (src layout), with tests in `tests/` mirroring the blueprint test tree. A directory or module is created only when it is implemented.
- **Layering:** shell → application → core → ports → engines/platform/infrastructure. The domain imports no Qt, SQLite or provider code. The architecture import test is added **before** any feature.
- **Paths (owner directive 2026-11-30):** every path goes through PathManager. No current-working-directory dependence, no hard-coded drives or user names, no `os.environ`/`tempfile`/`Path.home` outside `platform/paths.py` and `platform/winfolders.py`. Enforced by `tests/architecture/test_central_paths_and_config.py`.
- **Configuration SSOT (owner directive 2026-11-30):** ConfigManager (`platform/config.py`) is the only definition of settings, defaults and ceilings, and the only reader of the one settings file in `PathManager.config_dir()`. No environment variables as overrides. Enforced by the same fitness test.
- **Tests:** `unittest` from the standard library. pytest is listed in blueprint §4.6, but adding it is a separate dependency decision; for now the pinned runtime is used. Skips are reported, never counted as passes.
- **Evidence per work package:** the command, exit code and counts; source SHA-256; limitations. AI self-review is labelled as such.

## Work packages
| WP | Requirement IDs | Depends on | Scope | Oracle / tests | Status |
|---|---|---|---|---|---|
| WP-P02-01 package bootstrap | AES-004 (ARCH-01 early), AES-001 | G01 | `pyproject.toml` (Python ==3.13.*, MIT, no runtime deps); `src/mtac` package; AST architecture import test (no Qt/SQLite/provider/lab imports in non-shell layers); test runner | ARCH-01 subset | **DONE** (docs/evidence/P02/WP01_02_EVIDENCE.md) |
| WP-P02-02 PathManager | AES-002 | WP-01 | `mtac.platform.paths` + Windows known-folder bootstrap; contract §4.2 | PATH-01, PATH-03, PATH-04 (traversal, ADS, device names, UNC, reparse/junction, handle-based race check), PATH-05; PATH-02/06 partial | **DONE** (PATH-02 partial; PATH-06 completed in WP-03; symlink variant skipped) |
| WP-P02-03 ConfigManager | AES-003 | WP-02 | typed TOML schema §4.3, precedence/provenance, schema validation, atomic CAS write, migration/rollback, frozen run hash, credential/policy override denial | CFG-01–05 | **DONE** (docs/evidence/P02/WP03_EVIDENCE.md) |
| WP-P02-04 composition root / DI | AES-001, AES-004 | WP-02, WP-03 | `mtac.bootstrap` wiring immutable managers; no service locator | ARCH-01/02 subset | **DONE** (`tests/architecture/test_composition_root.py`; docs/handover/G02_DECISION_PACKET.md) |
| WP-P02-05 project and discovery domain | MAC-001, INT-01–04 | WP-04 | typed domain: project lifecycle, brief source record, intent (explicit/inferred/assumed), interview questions, conflicts, approval state | PROJ-01, INT-T01–04 (synthetic, seeded) | **DONE** (INT-T02 human rubric open; docs/evidence/P02/WP05_EVIDENCE.md) |
| WP-P02-06 G02 evidence | all of the above | WP-01–05 | full suite, traceability rows, G02 packet | G02 | **PACKET READY**; G02 BLOCKED on owner input (INT-T02 human rubric, approved intent, PATH-02 bundle decision) |

## READY record: WP-P02-02 PathManager (example of the format)
- **Requirements:** AES-002; RTM PATH-01–06.
- **Approved baseline:** blueprint §4.2, ADR-024 and ADR-026 (Windows x64 target).
- **Scope:** application-owned root resolution and path validation. It is **not** a sandbox: OS isolation stays ADR-007.
- **Dependency decision:** `platformdirs` (marked "evaluate/pin" in §4.2) is **not added**. The v1.0 target is Windows-only (ADR-026), so Windows known folders are read directly through `SHGetKnownFolderPath`. This can be revisited if non-Windows targets arrive (P13).
- **Security policy:**
  - reject traversal, UNC (unless allowed), alternate data streams, device names, trailing dots and spaces, unexpected reparse points and junctions, and case-alias collisions;
  - validate the parent on create;
  - a handle-based final-path check (`GetFinalPathNameByHandleW`) when opening, against TOCTOU.
- **Oracle:** unit tests using temporary roots on two drives, Unicode and spaces in paths, a changed CWD, real junctions (`mklink /J`, no admin), a symlink (skipped and recorded if the OS refuses the privilege), a denied directory, and a race that swaps a directory for a junction.
- **Known host caveat:** a process started from the Claude desktop (MSIX) shell has its writes under `AppData` redirected. Tests therefore never write to the real LocalAppData.
