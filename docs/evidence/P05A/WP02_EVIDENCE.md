# WP-P05A-02 evidence: Claude CLI authentication and secret isolation (CR-001, MAC-APP-021, MAC-APP-025)

- **Date:** 2026-12-08. **Branch:** `phase/P05A-claude-cli`.
- **Batch approval:** the AI asked "Approve the WP-02 live batch (Claude sign-in check, with you present)?" and the owner answered "Approve WP-02".
- **Batch scope (as run):**
  - `claude auth status` only;
  - an existence check of the credential file;
  - the owner signs in personally with `claude auth login`.

  The batch had no model call, no session, no prompt, no install and no download. MTAC never signed in or out.
- **Status:** DONE. The owner signed in. MTAC reads SIGNED_IN through the CLI's own status, with the subscription method `claude.ai`, and the credential isolation tests pass.

## What was built (offline)
- `src/mtac/providers/claude_cli.py`:
  - `AuthState` is one of SIGNED_IN, SIGNED_OUT, OTHER_METHOD or UNKNOWN.
  - `parse_auth_status` reads `claude auth status --json` and keeps only `loggedIn`, `authMethod`, `apiProvider` and `subscriptionType`:
    - on 2.1.332, the status output also carries the e-mail, organization id and name, directories and other account details; these are dropped before anything is printed or stored;
    - a value is copied out only if it is a short identifier.
  - `SUBSCRIPTION_METHODS` was empty until the owner's sign-in; it is now `{'claude.ai'}`, the method observed in run 3.
    - Any other method is OTHER_METHOD and is refused (fail closed, MAC-APP-025: no API key).
    - A provider other than `firstParty` is refused too.
    - `subscriptionType` is shown for information only.
  - `CREDENTIAL_FILE` is `.claude/.credentials.json` under the profile. It is checked for existence only.
- `tools/dev.py claude-auth` is a live command, run only in an owner-approved batch:
  - it stops before running anything if a credential variable is set;
  - it prints whether the credential file exists, without opening it;
  - it runs `claude auth status --json` with the allowlisted child environment plus `PROBE_ENV`, and with stdin closed;
  - it prints only the sanitized state, and tells the owner to sign in in their own terminal;
  - it exits 0 only if SIGNED_IN, otherwise 40.
- `tests/unit/test_claude_cli_auth.py` has 17 offline tests, covering:
  - parsing: the pinned method, unknown, key and third-party methods, the empty method pin, and unreadable output;
  - allowlisted fields only: a planted e-mail, organization and directory never reach the result or the printed output;
  - a credential variable stops the command before any process runs, and its value is never printed;
  - the child environment never receives `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` or `CLAUDE_CODE_OAUTH_TOKEN`;
  - the credential file is never opened (checked with an `open` spy);
  - the command never runs `login`.

## Live run 1: before sign-in
Before writing the parser, the AI read the local help (`claude auth --help` and `claude auth status --help`). A one-off script then printed only the **shape** of the JSON:
- the key names were `loggedIn`, `authMethod`, `apiProvider`, `analyticsDisabled`, `projectsDirectory`, `configDirectory`, `loginExpiresAt` and `consoleProfileSignInOffered`;
- only three values were shown: `loggedIn` (`False`), `authMethod` (`none`) and `apiProvider` (`firstParty`);
- the CLI exited 1.

The result was the same with the full environment and with MTAC's allowlisted one, and both times `configDirectory` was the profile's `.claude`. So MTAC's environment did not cause the signed-out state: the standalone `claude.exe` had not been signed in.

`.venv\Scripts\python.exe -I tools\dev.py claude-auth` exited 40:
```
[OK  ] credential file %USERPROFILE%/.claude/.credentials.json: present (not opened)
[FAIL] claude auth: SIGNED_OUT (method none, provider firstParty)
[INFO] the owner signs in: run `claude auth login` in your own terminal; MTAC never does
```

## Live run 2: after the owner said "Signed in"
- `claude-auth` exited 40 with the same three lines as run 1.
- The full-environment comparison gave the same result: exit 1, `loggedIn` False, and `configDirectory` was the profile's `.claude`.
- Only one native `claude.exe` existed (`%USERPROFILE%/.local/bin`). No `claude` was on PATH in this shell, and `CLAUDE_CONFIG_DIR` was not set.
- The app's Terminal panel showed no `claude auth login` command at that point.

The sign-in had not reached this CLI's config folder. The AI gave the owner the exact command for the standalone CLI.

## Live run 3: after the owner said "Done, check again"
- `claude-auth` without a method pin exited 40 with `OTHER_METHOD (method claude.ai, provider firstParty)`. This is the fail-closed path working as designed.
- The shape script exited 0. The new keys were `email`, `orgId`, `orgName`, `subscriptionType`, `storedClaudeAiLogin` and `planTier`. Their values were not shown, apart from `authMethod` `claude.ai`, `apiProvider` `firstParty` and `subscriptionType` `max`.
- The AI pinned `SUBSCRIPTION_METHODS = {'claude.ai'}`, since that is the Claude account sign-in, not a Console or API key method.
- `claude-auth` was then run again and exited 0:
  ```
  [OK  ] credential file %USERPROFILE%/.claude/.credentials.json: present (not opened)
  [OK  ] claude auth: SIGNED_IN (method claude.ai, provider firstParty, plan max)
  ```

## Results
| Check | Command | Exit | Result |
|---|---|---|---|
| Claude tests | `.venv\Scripts\python.exe -m unittest discover -s tests -t . -p "test_claude_cli_*.py"` | 0 | 39 run, OK (22 detection, 17 auth) |
| Product suite | `.venv\Scripts\python.exe -I tools\dev.py test` | 0 | 982 run, 981 pass, 1 skip, 0 fail (347 s) |
| Live status, run 3 | `.venv\Scripts\python.exe -I tools\dev.py claude-auth` | 0 | SIGNED_IN, claude.ai, firstParty, max |

## Notes
- **Shared plan quota:** this Claude CLI sign-in uses the same Max plan quota as the owner's other Claude use, including this development session.
- **Not yet covered:** WP-P05A-02 checks the sign-in and the environment only. Isolation of a running Claude session (workspace write scope, process tree, network) is WP-P05A-03. The adapter and AI-07 conformance are WP-P05A-04.
