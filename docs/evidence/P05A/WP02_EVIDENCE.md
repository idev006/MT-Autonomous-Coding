# WP-P05A-02 evidence: Claude CLI authentication and secret isolation (CR-001, MAC-APP-021, MAC-APP-025)

- **Date:** 2026-12-08. **Branch:** `phase/P05A-claude-cli`.
- **Batch approval:** the AI asked "Approve the WP-02 live batch (Claude sign-in check, with you present)?" and the owner answered "Approve WP-02".
- **Batch scope (as run):**
  - `claude auth status` only;
  - an existence check of the credential file;
  - the owner signs in personally with `claude auth login`.

  The batch has no model call, no session, no prompt, no install or download, and MTAC never signs in or out.
- **Status:** IN PROGRESS. Signed out on the first check; waiting for the owner to sign in.

## What was built (offline)
- `src/mtac/providers/claude_cli.py`:
  - `AuthState` is one of SIGNED_IN, SIGNED_OUT, OTHER_METHOD or UNKNOWN.
  - `parse_auth_status` reads `claude auth status --json` and keeps only `loggedIn`, `authMethod` and `apiProvider`:
    - the status output also carries account details such as directories, and on other versions possibly the e-mail; these are dropped before anything is printed or stored;
    - a value is copied out only if it is a short identifier.
  - `SUBSCRIPTION_METHODS` is **empty** until the method is observed after the owner's sign-in. Until then, any signed-in method is OTHER_METHOD and is refused (fail closed, MAC-APP-025: no API key). A provider other than `firstParty` is refused too.
  - `CREDENTIAL_FILE` is `.claude/.credentials.json` under the profile, checked for existence only.
- `tools/dev.py claude-auth` is a live command, run only in an owner-approved batch:
  - it stops before running anything if a credential variable is set;
  - it prints the credential file's existence, without opening it;
  - it runs `claude auth status --json` with the allowlisted child environment plus `PROBE_ENV`, with stdin closed;
  - it prints only the sanitized state, and tells the owner to sign in in their own terminal;
  - it exits 0 only if SIGNED_IN, otherwise 40.
- `tests/unit/test_claude_cli_auth.py` has 16 offline tests:
  - parsing, including unknown, key and third-party methods, the empty method pin, and unreadable output;
  - the allowlisted fields: a planted e-mail, organization and directory never reach the result or the printed output;
  - a credential variable stops the command before any process runs, and its value is never printed;
  - the child environment never receives `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` or `CLAUDE_CODE_OAUTH_TOKEN`;
  - the credential file is never opened (an `open` spy);
  - the command never runs `login`.

## Offline results
| Check | Command | Exit | Result |
|---|---|---|---|
| Claude tests | `.venv\Scripts\python.exe -m unittest discover -s tests -t . -p "test_claude_cli_*.py"` | 0 | 38 run, OK (22 detection, 16 auth) |
| Product suite | `.venv\Scripts\python.exe -I tools\dev.py test` | 0 | 981 run, 980 pass, 1 skip, 0 fail (379 s) |

## Live run 1: before sign-in
Before writing the parser, the AI read the local help (`claude auth --help`, `claude auth status --help`). A one-off script then printed only the **shape** of the JSON:
- the key names were `loggedIn`, `authMethod`, `apiProvider`, `analyticsDisabled`, `projectsDirectory`, `configDirectory`, `loginExpiresAt` and `consoleProfileSignInOffered`;
- only the values of `loggedIn` (`False`), `authMethod` (`none`) and `apiProvider` (`firstParty`) were shown;
- the CLI exited 1.

The same status came back with the full environment and with MTAC's allowlisted one, and `configDirectory` was the profile's `.claude` in both cases. So MTAC's environment did not cause the signed-out state: the standalone `claude.exe` had not been signed in.

| Command | Exit | Output |
|---|---|---|
| `.venv\Scripts\python.exe -I tools\dev.py claude-auth` | 40 | see below |

```
[OK  ] credential file %USERPROFILE%/.claude/.credentials.json: present (not opened)
[FAIL] claude auth: SIGNED_OUT (method none, provider firstParty)
[INFO] the owner signs in: run `claude auth login` in your own terminal; MTAC never does
```
The credential file exists, but the CLI reports no sign-in. The file was not opened, so its contents are unknown to MTAC.

## Open
- The owner signs in with `claude auth login`, choosing the Claude subscription account, not an Anthropic Console or API key.
- Then live run 2: `claude-auth` again. If SIGNED_IN shows the observed `authMethod`, that method is pinned in `SUBSCRIPTION_METHODS` with this evidence.
