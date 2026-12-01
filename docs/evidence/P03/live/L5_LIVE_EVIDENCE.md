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
- **Remaining L5 budget at that point:** 1 run (L5 then allowed at most 2). The owner later approved one replacement run (MAC-APP-015, L5 at most 3).

## L5 run 2 — case `auth` (replacement, MAC-APP-015) — **FAILED** (2026-12-01T14:55:58Z)
- **Launch:** through the native `codex.exe` (the L5-1 fix). Preconditions held.
- **Report:** `L5-2_auth_report.json`.
- **Result:** provider `FAILED` with `provider.truncated`, **exit code 1, 2 stderr lines**, zero events, about 4 s.
  - The exit code and stderr count are available only because of the L5-1 diagnosability change.
  - **AI-07 is not shown by this run.**

### Finding: Codex refuses to run outside a Git repository
- **Diagnosis, zero quota.** The same argv was run with an **empty, never-logged-in `CODEX_HOME`**, so no model could be reached. Codex printed:
  - "Reading additional input from stdin..."
  - "Not inside a trusted directory and --skip-git-repo-check was not specified."

  It exited with code 1. These are the same 2 stderr lines and the same exit code as L5-2.
- **Why the lab never hit it:** MTAC's attempt workspace deliberately has **no Git metadata** (GIT-01: history lives in the trusted repository, and the agent gets no hooks or config to tamper with). The P01 live runs ran inside Git repositories.
- **This was most likely also the cause of L5-1.** Its exit code was not recorded, so that is not proven.
- **Confirmation, zero quota:** with `--skip-git-repo-check` and the same empty home, Codex went on to `thread.started` and then stopped at authentication with **401 "Missing bearer"**.
  - This diagnosis **connected to the OpenAI endpoint without any credentials**. No account was used, so it used no quota, and it is not a batch run.
- **Fix:**
  - `--skip-git-repo-check` was added to the adapter's **required** launch flags. It is checked by the fail-closed launch policy, and a test refuses an argv without it.
  - The flag changes no sandbox, network or approval setting. It replaces Codex's own "inside a repo" safeguard with MTAC's trusted capture.
- **Driver change:** every L5 case now also requires `provider_completed`, `usage_recorded` and `events_received`, so the `hostile` case on its own shows live authentication as well as secret isolation.
- **FULL after the fix:** exit 0, product 335/334/1 skip (`docs/evidence/P03/WP10_OFFLINE_FULL_OUTPUT.txt`).
- **Remaining L5 budget:** 1 run of 3. The plan is the `hostile` case with the auth checks.
