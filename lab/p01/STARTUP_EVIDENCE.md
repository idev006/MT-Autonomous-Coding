# P01 iteration 17 — UI cold-start investigation on the target host (W1, ADR-026)

**Question.** Why did the frozen Qt app take 2.3–11 s (TARGET_W1_EVIDENCE.md: UI cold start AT RISK against the 3 s budget)?
- The owner said "ตรวจสอบเลย" ("go ahead and check") on 2026-11-30.
- Reviewer: AI self-review. No quota was used, and no host settings were changed.

## Method
- **Probe:** `packaging/qt_window_app.py` records **milliseconds since the OS created the process** (from `GetProcessTimes`) at four points: first script line (bootloader + interpreter), PySide6 imports done, QApplication constructed, and **main window shown and exposed**.
- **Builds:** PyInstaller onedir, run from F: (a 5,400 rpm SATA **HDD**) and from a copy on C: (NVMe **SSD**). The unfrozen venv run is the third variant.
- **Benchmark:** `tools/startup_bench.py`, 10 interleaved runs per variant; raw output in `live/startup_bench_{2,3,4}.json`.
- **Host facts (read-only):** F: = Disk 0 HDD; C: = Disk 1 NVMe SSD; Windows Defender real-time protection on.

## Results (p50 of 10 runs, ms since process creation)
| Variant | Interpreter ready | Imports | QApplication | **Window exposed** | p95 | ≤ 3 s |
|---|---|---|---|---|---|---|
| frozen F: (HDD), Thai label | 338 | 372 | 441 | **2,426** | 4,504 (first run) | 7/10 |
| frozen F: (HDD), ASCII label | 331 | 367 | 435 | **1,163** | 2,044 | 10/10 |
| frozen C: (SSD), Thai label | 323 | 353 | 423 | **2,520** | 3,299 | 8/10 |
| frozen C: (SSD), ASCII label | 305 | 339 | 413 | **1,150** | 1,285 | 10/10 |
| venv F:, Thai label | 133 | 607 | 679 | **2,650** | 3,533 | 8/10 |
| venv F:, ASCII label | 128 | 587 | 653 | **1,398** | 2,840 | 10/10 |
| **frozen C:, Thai + `Leelawadee UI`** | — | — | 402 | **1,149** | **1,368** | **10/10** |
| **frozen F:, Thai + `Leelawadee UI`** | — | — | — | **1,126** | **1,411** | **10/10** |
| frozen C:, ASCII + `Leelawadee UI` | — | — | 417 | 660 | 830 | 10/10 |

## Findings
1. **The earlier 2.3–11 s figures were not time-to-window.** They were whole-process wall time, including the in-app checks, the 2,000-event bridge test and shutdown. The budget metric is now defined as **time from process creation to window exposed**.
2. **HDD versus SSD is not the main factor when files are cached** (about 15–30 ms). The very first run from the HDD was slower (4.5 s Thai), which is consistent with cold disk reads and/or Defender first-scan. A true cold-cache measurement needs a reboot and was not done.
3. **Thai text in the default UI font costs about 1.3 s** on the first window, and pushes p95 over 3 s.
   - Segoe UI does report Thai glyph coverage, so the cost is most likely font matching and fallback resolution, or complex-script shaping setup, for the first Thai string. The exact internal cause is **not proven**.
4. **Mitigation shown.** Setting the application font family to **`Leelawadee UI`** (the Windows Thai UI font, which covers Thai and ASCII digits) cuts Thai time-to-window to **p50 about 1.1 s and p95 about 1.4 s, 10/10 under 3 s**, from both HDD and SSD.
5. **Frozen bootstrap is not the bottleneck.** The interpreter is ready at about 0.3 s and imports finish within about 35 ms.

## Consequences
- **UI cold start (≤ 3 s): from AT RISK to "within, with mitigation (proxy)".**
  - Measured on W1: time to window with Leelawadee UI, p95 1.4 s.
  - Still a proxy: the real P10 shell does not exist yet.
  - The first-run, cold-cache case is unmeasured.
- **P10 design input (UI-01–04).**
  - Pin an explicit UI font family with Thai coverage (Leelawadee UI on Windows, with Segoe UI for Latin if needed), rather than relying on fallback. This is consistent with the blueprint's "OS font" requirement, because Leelawadee UI is the Windows Thai UI font.
  - Measure time-to-window in the UI performance tests.
