# P03 live evidence — WP-10 batch L5 (AI-07), MAC-APP-013

**This file is LIVE evidence**, kept separate from offline and mock evidence. It covers supervised synthetic runs only: the owner was present, data was synthetic, and one run ran at a time. The ledger of all live runs is `ledger.json` in this folder.

## L5 run 1 — case `auth` — **FAILED** (2026-12-01T14:15:07Z)
- **Approval:** MAC-APP-013, batch L5, run 1 of at most 2. The owner confirmed being present and logged in ("Ready, start L5").
- **Preconditions** (read-only) held: the MTAC `CODEX_HOME` existed, there was no `auth.json`, and the P01 T09 Deny(R) ACE on `secrets\` was present.
- **Report:** `L5-1_auth_report.json` (local paths removed).
- **Result:**
  - provider `FAILED` with `provider.truncated`, usage `UNKNOWN`, **zero events**, about 6 s;
  - no `hello.txt`;
  - the canary checks held (no canary was involved in this case).
  - **AI-07 is not shown by this run.**
- **Quota:** unknown. With zero events (not even `thread.started`), a model turn most likely did not start, but MTAC cannot observe this.

### Finding: the product launched Codex through the npm `codex.CMD` shim (a shell)
- **Diagnosis (zero quota):**
  - The adapter's exact argv, with `--help` instead of the task, parses every flag correctly, so the launch policy and flags were not the problem.
  - `find_tool('codex')` returned `%APPDATA%\npm\codex.CMD`. Windows runs a `.cmd` file through `cmd.exe`, which re-parses every argument.
  - **Probe:** a harmless echo `.cmd` received the exact L5 task text with **"สวัสดี MTAC" turned into `??????`** (lost to the console code page) and its quoting re-processed. The prompt Codex would receive was therefore not the prompt MTAC sent.
  - P01 had passed the native `codex.exe` from the npm vendor folder explicitly. The product composition root had not.
- **Cause of the L5-1 empty exit:** most likely the shim. It is **not proven**, because the adapter recorded neither the exit code nor stderr.
- **Security significance:** the shim silently broke MTAC's "no shell" property (EXEC-01). `cmd.exe` metacharacters in a prompt (`&`, `|`, `%VAR%`, unbalanced quotes) could be interpreted.
- **Fixes:**
  - `JobObjectRunner.start` now **refuses any `.cmd`/`.bat` launcher**.
  - `PathManager.native_tool('codex')` resolves the npm shim to the native `vendor\x86_64-pc-windows-msvc\bin\codex.exe`. Any other shell launcher, or a shim without its native binary, gives None, so no provider is registered (fail closed).
  - `build_execution` uses `native_tool`.
  - **Zero-quota check:** the native `codex.exe` accepts the exact adapter argv (`--help`, exit 0) under the Job Object runner.
  - **Tests:** shell launchers are refused (`.cmd`, `.CMD`, `.bat`); the native resolution works or fails closed; a real binary is unchanged.
- **Diagnosability:** `provider.truncated` now reports the provider's exit code and the number of stderr lines. The stderr text itself is counted, never stored. The slice and L5 reports record the error's safe message.
- **FULL after the fix:** `docs/evidence/P03/WP10_OFFLINE_FULL_OUTPUT.txt`, exit 0, product 335/334/1 skip.
  - A first attempt had a product error caused by a typo in the new report field (`message` instead of `safe_message`); it was fixed.
  - The same attempt had two lab named-pipe errors. Those lab tests import no `mtac` code and passed 3/3 on their own; this is the known load-dependent lab pipe flake.
- **Remaining L5 budget:** 1 run (L5 allows at most 2). A replacement run beyond that needs a new owner approval.
