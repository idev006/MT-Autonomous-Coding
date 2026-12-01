# P03 evidence — WP-P03-06: headless CLI and wrapper (AES-001 headless parity, AES-008 BAT-01/02)

- **Branch:** `phase/P03-walking-skeleton`.
- **Reviewer:** AI self-review (Claude Code). There was no independent human review.
- **Data:** synthetic only. The real LocalAppData state was never opened by the tests.

## What was built
- **`mtac.shells.cli` + `python -m mtac`:** the canonical command implementation (blueprint §4.7).
  - **Commands:** `version`, `run start`, `run status`, `receipt` (look up your receipt after a lost reply), `events` and `approve`.
  - **One port call per command:** each command is exactly **one ApplicationPort call** (`dispatch`, `query` or `events`). The shell holds no business rules.
  - **Output:** one UTF-8 JSON object on stdout; errors give a stable code and a safe message, never a stack trace.
  - **Exit codes:**

    | Code | Meaning |
    |---|---|
    | 0 | SUCCEEDED or ACCEPTED |
    | 2 | usage |
    | 3 | REJECTED |
    | 4 | FAILED |
    | 5 | UNKNOWN (reconcile first) |
    | 6 | store unavailable or locked |

  - **`version`** opens no state.
  - **Sessions** are always closed, including after failures.
- **Identity boundary:** the caller comes from the **process's Windows access token (user SID)** (`winfolders.current_user_sid`, checked against `whoami /user`), never from environment variables.
  - The store records the **first owner SID** (`claim_owner`, durable, never replaced).
  - The owner account gets the owner console roles (operator, approver, scoped reader) for the registered projects.
  - **Any other account**, such as the ADR-007 `mtac-agent` sandbox identity, is an **untrusted AGENT** and every authorization check denies it.
- **Composition root:**
  - `bootstrap.open_cli_session` builds the platform and core and maps the SID to a Caller;
  - `mtac.__main__` is the only module allowed to import the composition root (fitness rule `ENTRY_POINTS`).
- **`run-cli.bat`:** follows the §4.7 template (`%~dp0`, the `.venv` interpreter with `-I`, exit status propagated, no logic). It is included in the end-user zip, and the Thai install and packaging guides and the README are updated.
- **Fitness:** the new rule `test_shells_reach_only_ports` forbids shells from importing core, infrastructure, platform, bootstrap, engines, providers, communication, `sqlite3`, `subprocess` or `git`. This implements `shell_forbidden` from `specs/v060/engine-boundaries.json`.

## Tests (`tests/unit/test_cli.py`, 10 tests, plus wrapper template and package checks in `test_dev_tools.py`)
- **Exit codes and JSON:** start, stale revision (3), status, receipt, approve, events, an invalid events range (3); every session is closed.
- **Usage errors:** 6 malformed command lines give exit 2 and open nothing; `version` opens no state.
- **Headless parity (AES-001):** the same command through the CLI and directly through ApplicationPort gives an **identical status, result, receipt id and event journal**.
- **Safe failures:**
  - a locked store gives exit 6 (`store.store_locked`);
  - an internal exception gives exit 4, with no path, token text or traceback in the output;
  - **an UNKNOWN outcome gives exit 5**. This test was added after the mutation check found the gap.
- **Unicode:** a Thai idempotency key round-trips as UTF-8 JSON.
- **Identity:**
  - the owner SID gets owner roles;
  - another SID becomes an AGENT and is denied for `run start` and `events`;
  - the first owner wins and survives a restart (SQLite and memory);
  - a non-SID value is refused;
  - the token SID equals `whoami /user`.
- **Real wrapper (BAT-01):** `run-cli.bat version` from an unrelated CWD gives exit 0 with the right version; a Thai unknown command gives exit 2; `--help` gives exit 0.
- **FULL:** `docs/evidence/P03/WP06_FULL_OUTPUT.txt`, overall exit 0, SHA-256 `0ffe588ed6c546b99abcfb350ee1a7ac8be62f0b1c34a502a8461ecd9de22fcd`.

  | Suite | Run | Pass | Skip | Fail |
  |---|---|---|---|---|
  | product | 228 | 227 | 1 | 0 |
  | lab | 102 | 84 | 18 | 0 |
  | specs | 24 | 24 | 0 | 0 |

  The known gap FAILs as expected.
- **Mutation check** (`docs/evidence/P03/WP06_MUTATION_OUTPUT.txt`):
  - **run 1:** 11 of 12 killed;
  - **the survivor** was a real gap: the UNKNOWN exit code was untested. A test was added;
  - **run 2:** all 12, **12/12 killed**.

## Limitations
- **CLI scope:**
  - Project, contract and manifest registration are still trusted-setup calls; the CLI cannot create a project yet.
  - The CLI is local only (same machine, same process). The IPC transport for the desktop shell comes at P10.
- **The wrapper's real run covers `version` and usage only.** Store-backed commands through the real wrapper would use the real LocalAppData; they are covered in-process against test stores instead.
- **Ownership is first-come.** The owner is whoever runs MTAC first on that data folder; the install guide says so. A deliberate ownership transfer command does not exist yet.
- **Other wrappers in §4.7 are not built yet:** `run`, `run-worker`, `test-ui`, `test-security`, `test-live`, `test-endurance`, `lint` and `build`. They wait for the components they would start.
