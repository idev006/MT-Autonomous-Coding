# P01 iteration 15 — T10 packaging, DPI and live theme (Windows W1)

The owner granted three permissions, "อนุญาตทั้ง 3" ("allow all 3"), on 2026-11-30: download a packaging tool, change DPI/theme temporarily, and create a separate account (ADR-007 B). Option B is prepared but not run; see `adr007b/README.md`.
- **Reviewer:** AI self-review (Claude Code).
- **Host:** W1. This is **not** a clean profile (W3) or the target (W2).

## TP-T10-01 standalone build (PyInstaller)
- **Download.** `requirements-packaging.txt` was resolved from the PyPI JSON API and installed with `pip --require-hashes --no-deps --only-binary=:all:`. pip verified all 7 hashes; `pip check` reported no broken requirements.
  - pyinstaller 6.22.3, altgraph 0.17.5, packaging 26.4, pefile 2024.8.26, pyinstaller-hooks-contrib 2026.10, pywin32-ctypes 0.2.3, setuptools 84.2.1.
- **Licenses for the ADR-013 review:**
  - PyInstaller: GPLv2-or-later with a bootloader exception (per PyPI metadata).
  - pyinstaller-hooks-contrib: not stated in the PyPI metadata; **human check needed**.
  - Others: MIT / BSD / Apache.
- **Build.** `pyinstaller --onedir` of `packaging/qt_smoke_app.py` (Qt spike checks), output outside the repo in `F:\mtac-p01-build`.
  - Exit 0 in 120 s; 193 files, 91.6 MB.
  - `mtac_qt_smoke.exe` SHA-256 `8e83192e…2699c`.
- **Frozen run (TP-T10-02 partial):** 5 runs with a minimal environment: PATH = System32 only, no PYTHON* variables, cwd = %SystemRoot%.
  - **5/5 exit 0, `frozen=true`.**
  - All checks passed: 2000-event queued bridge in order on the GUI thread; ASCII digits under th_TH, ar_EG and fa_IR; Thai text covered by the UI font; colorScheme Light, matching the registry.
- **Startup (measured, not a pass):**
  - Process start to exit took 8.7 s (first run), then 3.0 / 3.3 / 4.1 / 6.2 s. QApplication construction was 68–587 ms.
  - This **exceeds** the proposed UI cold start of 3 s or less (AES-009).
  - Likely contributor: on-access antivirus scanning of the 193 fresh files. **Not proven**; to measure on W2/W3.
- **Not shown:** a clean machine without Python (W3); an installer, upgrade or uninstall (P12); code signing.

## TP-T10-03 DPI
- **The host's real display scaling is 125%** (Qt dpr 1.25), so the build ran natively at a non-100% DPI.
- **Additional scales, no system change:** `QT_SCALE_FACTOR` 1.0, 1.5 and 2.0 gave dpr 1.25 / 1.875 / 2.5; every check passed.
- **Limitation:** this is a functional smoke test. Layout clipping and screenshots were **not** checked, and a real change of the Windows scaling setting was not done (it needs the Settings UI and a sign-out).

## TP-T10-04 live theme switch (host change, reverted)
`tools/theme_switch_probe.py` ran a Qt app, flipped HKCU `AppsUseLightTheme`, and broadcast `WM_SETTINGCHANGE("ImmersiveColorSet")`, as the Settings app does.

| Step | Registry value | Qt `colorSchemeChanged` | Latency |
|---|---|---|---|
| initial | 1 (Light) | `INIT Light` | — |
| switch | 0 | **Dark** | 7.8 s |
| restore | 1 | **Light** | 4.5 s |

- **The value was restored to 1** and verified in `finally` and afterwards.
- **About the latency:** it includes the synchronous broadcast to every top-level window, which waits up to 2 s per window. The Claude Code hook suite was also running at the time. Treat the numbers as an upper bound.
- **Finding:** Qt 6.12 follows a live OS theme change without restarting. AES-011 requires following runtime OS changes.

## Host state
- **Installed into `.env`:** the 7 packaging packages.
- **Created:** `F:\mtac-p01-build`, the build output, which is disposable.
- **Theme:** restored to the original value.
- **No account has been created yet.**
