# P02 evidence — end-user zip packaging without PyInstaller (MAC-APP-011)

- **Owner request (2026-12-01):** "โครงการนี้ไม่ใช้ PyInstaller ... ทำคุ่มือและบอกว่าผมต้อง zip อะไร ส่งให้ผู้ใช้นำไปติดตั้ง" (no PyInstaller; write a manual and say what to zip for users).
- **Reviewer:** AI self-review (Claude Code). There was no independent human review.
- **Candidate:** `ade6977d9836877f1c233ba1e0c27f843fac10c8`. FULL ran on exactly this commit, with no other working-tree changes.

## Design
- **`package.bat` → `tools/dev.py package`:**
  - The zip is built from an **allowlist**: `src/mtac/**`, `tools/dev.py`, `install.bat`, `setup.bat`, `doctor.bat`, `pyproject.toml`, `LICENSE`, `INSTALL_TH.md` and `runtime/python/**`.
  - `runtime/python/**` is the base runtime of the `.venv`: the approved NuGet CPython 3.13.5 x64 (ADR-024), with its PSF `LICENSE.txt`.
  - Generated files: `MANIFEST.json` (version, commit, dirty flag, runtime version and `python.exe` SHA-256) and `SHA256SUMS.txt` for every file. A `.zip.sha256` is written next to the zip.
- **Refusals:**
  - forbidden parts or names (`.git`, `.venv`, `.env`, `lab`, `tests`, `credentials`, `codex-home`, `__pycache__`, `auth.json`, `settings.toml`) give exit 81;
  - a runtime that is not 3.13.5 x64 with `venv` and a license gives exit 82;
  - uncommitted packaged files give exit 80, unless `--allow-dirty` is given for a local test, which is marked in the manifest.
- **Timestamps:** taken from the commit time, so the zip is reproducible.
- **`install.bat`** (inside the zip):
  1. uses the bundled `runtime\python\python.exe`;
  2. runs `dev.py verify`, which checks every file against `SHA256SUMS.txt` (exit 70 on mismatch);
  3. then runs the existing setup with `--profile core --no-test`: a local `.venv`, the `src` link, the receipt and doctor.
  - It needs no Python install, no internet and no administrator rights.
- **Guides:** `docs/install/INSTALL_TH.md` (user, shipped in the zip) and `docs/install/PACKAGING_TH.md` (owner: what to send, what is never inside, and the limits).

## Runs on the target host
| Run | Result |
|---|---|
| package from the clean commit | exit 0 in 5 s; `MTAC-0.2.0.dev0-win64.zip`, 1317 entries, 14.5 MB; zip SHA-256 `63a04b00b885798478df3342409bac763f74d99b5a805b09f7d97c46d6e6b825`; manifest `dirty: false` |
| reproducibility | a second build into another folder gives the **same zip SHA-256** |
| contents audit | top level: 14 `src` files, 1 tool, 1294 runtime files, plus the docs and scripts. **0 forbidden paths**; the operator user name appears in no non-runtime file |
| install as a user | the zip was extracted with `Expand-Archive` into a **Thai folder name with spaces**, and run from `C:\Windows` with PATH = Windows + Git only (`python` not on PATH): **exit 0 in 22 s**; verify 1316/1316; `.venv` 3.13.5; `src` linked; doctor 8 checks, 0 FAIL, 1 WARN (codex not on that PATH) |
| `doctor.bat` and idempotent re-install | exit 0, exit 0 |
| tampered `src/mtac/bootstrap.py` | **exit 70**, "1 of 1316 files missing or changed"; nothing installed |
| folder moved after install | exit 20 with a re-install hint; `install.bat --recreate` gives exit 0 |
| `runtime` folder missing | exit 10 |

**Finding, fixed:** the first install from a Thai-named folder failed with exit 11. The interpreter probe printed `sys.executable` through the console code page and crashed with `UnicodeEncodeError: 'charmap'`; the source-link probe had the same flaw. Child probes now run with `-X utf8` and are decoded as UTF-8. A regression test (`test_interpreter_probe_in_thai_folder`) covers it. The developer setup tests had missed this because they used stub scripts.

## Tests and FULL
- **New tests in `tests/unit/test_dev_tools.py`:**
  - the Thai-folder interpreter probe;
  - the package plan is allowlisted and complete;
  - a forbidden input is refused (81);
  - verify detects a changed file, a missing file and a missing sums file (70);
  - `install.bat` verifies before setup;
  - `package.bat` follows the template.
- **FULL:** `docs/evidence/P02/PACKAGE_FULL_OUTPUT.txt`, overall exit 0, SHA-256 `55bff3a69d48d078787395d2e1ef7e387dcdf1e8258b68ed910a6fc7601d59fd`.

  | Suite | Run | Pass | Skip | Fail |
  |---|---|---|---|---|
  | product | 95 | 94 | 1 | 0 |
  | lab | 102 | 84 | 18 | 0 |
  | specs | 24 | 24 | 0 | 0 |

  The known gap FAILs as expected.

## Limitations
- **No end-user program yet.** The package installs the core and doctor only. A CLI comes at P03 and the desktop UI at P10.
- **No real clean-machine test.** The run above was on the development host with a reduced PATH, and Git, the pip cache and the user profile still existed. A clean machine, upgrade and uninstall stay G12 work (MAC-APP-006).
- **Moving the folder needs a re-install.** The `.venv` and `.pth` hold absolute paths, so `install.bat --recreate` is required after a move.
- **Not code-signed.** Windows may warn when running the `.bat` files; a signing decision is due before release.
- **Wheels and licences later.** When PySide6 arrives at P10, its pinned wheels must go into the zip with LGPL notices (ADR-013, the remaining part). No wheelhouse is packaged yet.
- **Distribution limits.** Sending the zip to others is a distribution. Until G12 it is for the owner's supervised testing only, and every user must use their own Codex account (MAC-APP-007).
- **PATH-02.** The zip uses the same `src` layout as development. It contains no packaged resources yet, so PATH-02 stays carried to G12 (MAC-APP-010).
