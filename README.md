# MT Autonomous Coding
Autonomous software engineering studio (design target, not certification).

P00 foundation published; P01 feasibility in progress, G01 BLOCKED. No production application yet. Start at [PROJECT_HANDOVER.md](PROJECT_HANDOVER.md), [agent instructions](AGENTS.md), [approved blueprint](docs/ssot/MASTER_BLUEPRINT.md), [RTM](docs/ssot/REQUIREMENT_TRACEABILITY_MATRIX.md), [MT-CP](docs/architecture/MT_COMMUNICATION_PROTOCOL.md) and [P01 lab](lab/p01/README.md). Python 3.13.5 / Windows x64 target; current offline probes ran on Linux. Local-first, Codex-first, independent protected verification. MIT for project-owned materials; third-party terms retained. [License](LICENSE).

## Coding Agent handover
Read [PROJECT_HANDOVER.md](PROJECT_HANDOVER.md) and [start guide](docs/handover/START_HERE.md). Final documentation edition is ready for transfer, not a software release. P00 accepted, P01 G01 blocked; latest Linux offline reproduction 35/35. Windows and live Codex remain mandatory. No production code. See delivery receipt for final Git identity.

## Developer setup (Windows x64)
Run `setup.bat --python "C:\path\to\python.exe"` with Python **3.13.5 x64** (the approved runtime). Plain `setup.bat` tries `py -3.13`, then `python`.

`setup.bat`:
1. creates the repo-local `.venv`;
2. installs the pinned, hash-checked packages (`--profile core|dev|packaging`, default `dev`; `--wheelhouse DIR` for offline installs);
3. links `src/`;
4. runs `doctor`;
5. runs the QUICK tests (skip them with `--no-test`).

It is safe to re-run. `--recreate` rebuilds a broken `.venv`. Exit codes are listed in `tools/dev.py`.

| Wrapper | Purpose |
|---|---|
| `doctor.bat` | Read-only checks. Never installs anything or touches credentials. |
| `test.bat` | QUICK product suite |
| `test-full.bat` | FULL offline regression with an evidence file (`--title`, `--out`) |
| `clean.bat` | Removes only generated directories (`--dry-run` to preview). Never follows junctions or touches `.venv`, `.env` or `.git`. |

| `run-cli.bat` | Headless CLI (`python -m mtac`): `version`, `run start/status`, `receipt`, `events`, `approve`. One JSON object per call; exit 0 ok, 2 usage, 3 rejected, 4 failed, 5 unknown, 6 store unavailable. The caller is the process's Windows account (SID); only the store's owner account is the owner console. |
| `package.bat` | Builds `dist\MTAC-<version>-win64.zip` (plus `.zip.sha256`) from an allowlist: source, `install.bat`, and the bundled CPython 3.13.5 runtime. Refuses uncommitted changes. |

**End users (MAC-APP-011, no PyInstaller):**
- Send `dist\MTAC-<version>-win64.zip` and its `.zip.sha256`.
- The user extracts the zip and runs `install.bat`. No Python install and no internet are needed.
- Guides: `docs/install/PACKAGING_TH.md` (owner) and `docs/install/INSTALL_TH.md` (user, shipped in the zip).
- Until G12 a package is for the owner's supervised testing only.
