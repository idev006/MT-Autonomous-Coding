# WP-P05A-01 evidence: Claude CLI install and doctor (CR-001, MAC-APP-021)

- **Date:** 2026-12-08. **Branch:** `phase/P05A-claude-cli`, from `3033bd5` (G05 = PASS, MAC-APP-024).
- **Authorized by:** MAC-APP-024 ("starting P05A … WP-P05A-00 and WP-P05A-01 first"). The owner chose "ทำ P05A ก่อน".
- **Live:** none. No Claude session, no sign-in check, no model call, no install and no download. The only process run was the local `claude --version` probe below.

## What was built
- `src/mtac/providers/claude_cli.py`, detection only (no adapter; that is WP-P05A-04):
  - `parse_version` reads only the documented shape `X.Y.Z (Claude Code)`. Any other shape is UNREADABLE and is never guessed.
  - `assess` returns one of MISSING, UNREADABLE, UNPINNED, UNSUPPORTED, SUPPORTED.
  - `SUPPORTED_CLI` (major.minor pins) is **empty** until the owner pins a range (CR-001 open point 2). Until then every version is UNPINNED, which is not supported.
  - `PROBE_ENV` holds the documented switches that turn off auto-update, telemetry, error reporting and non-essential traffic.
  - `credential_variables` reports the names (never the values) of `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` and `CLAUDE_CODE_OAUTH_TOKEN` when set. Any of these would make the CLI bill the API instead of the subscription.
- `src/mtac/platform/paths.py`, `claude_executable()`:
  - a native `claude.exe` on PATH wins;
  - otherwise the official native installer location, `%USERPROFILE%\.local\bin\claude.exe`;
  - an npm `claude.cmd` shell launcher is never used (fail closed, as for Codex).
- `tools/dev.py doctor` gives two new checks:
  - the Claude CLI status;
  - the credential variable names.

  Both checks are WARN at most, never FAIL, because the CLI is needed only for live Claude runs (after G05A). The version probe runs with the allowlisted child environment plus `PROBE_ENV`, and stdin is closed.
- `tests/unit/test_claude_cli_detect.py`: 21 offline tests covering:
  - version shapes, the empty pin set and major.minor pins;
  - the credential names-only rule, and that the child environment never passes the credential variables;
  - executable lookup (PATH, installer location, a directory, the npm shim);
  - the doctor messages, and that a missing CLI runs nothing;
  - the probe environment, and a failed probe.

## Results
| Check | Command | Exit | Result |
|---|---|---|---|
| New tests | `.venv\Scripts\python.exe -m unittest tests.unit.test_claude_cli_detect` | 0 | 21 run, OK |
| Product suite | `.venv\Scripts\python.exe -I tools\dev.py test` | 0 | 964 run, 963 pass, 1 skip, 0 fail (570 s); before this change: 943 |
| Doctor with the version probe on the target host | `.venv\Scripts\python.exe -I tools\dev.py doctor` | 0 | 11 checks, 0 FAIL, 1 WARN |

The doctor's Claude lines on the target host (Windows 11, owner's machine):
```
[WARN] claude: 2.1.332 found; no supported range pinned yet (CR-001 open point 2)
[OK  ] no Anthropic credential variables set in this environment
[OK  ] doctor: 11 checks, 0 FAIL, 1 WARN
```
- The executable was found at the native installer location; `claude` is not on PATH in this shell.
- The other doctor lines are unchanged from G05 (Python 3.13.5, git, `codex-cli 0.147.0`, the trusted root Deny(R), memory and disk). One of them prints the profile path, so the full output is not committed.

## Owner decision and pin (MAC-APP-025)
- The owner chose "เลือก ยอมรับแบบมีเงื่อนไข และล็อกเวอร์ชัน 2.1": WP-P05A-00 accepted with conditions, and CR-001 open point 2 decided as `2.1`.
- `SUPPORTED_CLI = frozenset({'2.1'})`. The test for the empty pin set now passes the empty set explicitly, and a new test checks that the pin is exactly `2.1` (2.1.332 SUPPORTED, 2.2.0 UNSUPPORTED). That makes 22 tests.
- Results after the pin:

| Check | Command | Exit | Result |
|---|---|---|---|
| Claude detection tests | `.venv\Scripts\python.exe -m unittest discover -s tests -t . -p test_claude_cli_detect.py` | 0 | 22 run, OK |
| Product suite | `.venv\Scripts\python.exe -I tools\dev.py test` | 0 | 965 run, 964 pass, 1 skip, 0 fail (310 s) |
| Doctor on the target host | `.venv\Scripts\python.exe -I tools\dev.py doctor` | 0 | 11 checks, 0 FAIL, 0 WARN |

  The doctor's Claude lines:
  ```
  [OK  ] claude: 2.1.332 (supported)
  [OK  ] no Anthropic credential variables set in this environment
  [OK  ] doctor: 11 checks, 0 FAIL, 0 WARN
  ```

## Open
- WP-02 to WP-04 are live steps, and each needs its own batch approval.
