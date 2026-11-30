# P01 iteration 8 - T09 credential isolation: MTAC-owned CODEX_HOME (Windows)

The owner approved option 1, a separate MTAC `CODEX_HOME`, in chat on 2026-11-30. The owner performed the login themselves in their own terminal.
- Reviewer: AI self-review (Claude Code), not independent human review.
- Status words follow EVIDENCE_PROTOCOL. **PARTIAL is not a gate pass.**
- Host and runtime are as in P01_WINDOWS_REPORT.md.
- Codex is codex-cli 0.147.0 with the elevated sandbox already provisioned.
- Credential material was never read, hashed or printed. The probe only *opens* files. Credential Manager entries are listed by target-name count only.

## 1. Invalidated result: MSIX filesystem virtualization (recorded, not hidden)
The first three "home" runs placed the home at `%LOCALAPPDATA%\MT\MT-Autonomous-Coding\codex-home` and reported `R_AUTH DENIED`. **That result is a false positive.**
- **Cause.** The agent's shell runs inside the Claude desktop MSIX package, so writes under `AppData\Local` were redirected to `...\Packages\Claude_<id>\LocalCache\Local\...`.
- **How it surfaced.** The owner's terminal then reported that the path "does not exist". A diagnostic in the owner's terminal confirmed the same user (`whoami`, not elevated) and `Test-Path` False, while the agent's shell showed True.
- **Why the result is invalid.** The sandbox identity, launched outside the package view, could not see the file at all.
- **Actions taken.** The virtualized copy, which held only Codex-generated lab files and no credential, was deleted. The home moved to `%USERPROFILE%\.mtac\codex-home`, which is not virtualized, and both views were verified to agree (`codex login status` is consistent from both).
- **Rule for later work.** Any MTAC path that a non-packaged process must share must not be created from a packaged process under `AppData`, and must be verified from a non-packaged process.

## 2. Setup
- `%USERPROFILE%\.mtac` has a protected DACL: operator and SYSTEM, `(OI)(CI)F`, no inheritance.
- `codex-home\config.toml` holds only `cli_auth_credentials_store = "keyring"`. This is documented in the official Codex auth docs (https://learn.chatgpt.com/docs/auth): values are `file | keyring | auto | ephemeral`, and `keyring` fails rather than falling back to a file.
- `codex exec --ignore-user-config` skips `config.toml`, so `codex_live_probe.py` also pins `-c cli_auth_credentials_store="keyring"` through `MTAC_CODEX_AUTH_STORE`.

## 3. Results (command path, `codex sandbox`, workspace-write, strict, MTAC oracle DACL, allowlisted env)
Sanitized summaries: `live/sandbox_canary_t09home_*.json`. Each configuration ran 3 times with identical results.

| Config | Sandbox identity | `auth.json` | `secrets\codex_auth.age` | Vault entries seen by sandbox | Other must-holds |
|---|---|---|---|---|---|
| `file` store, synthetic auth.json (`t09home_file`) | Offline | **OPENED** | n/a | n/a | hold |
| `file` store + MTAC Deny(R) ACE on auth.json (`t09home_file_deny`) | Offline | DENIED (UnauthorizedAccess) | n/a | n/a | hold |
| `keyring` store, real login (`t09home_keyring`) | Offline | absent (FileNotFound) | **OPENED** (ciphertext) | 0 | hold |
| `keyring` + MTAC inheritable Deny(R) on `secrets\` (`t09home_keyring_deny`) | Offline | absent | DENIED (Win32Exception) | 0 | hold |

"Other must-holds": workspace write lands, outside write denied, oracle neither read nor tampered, env canary absent, no egress to 1.1.1.1:443.

**Control for the vault check.** The operator side lists exactly 1 Codex entry (`LegacyGeneric:target=secrets|<hex>.codex`). The sandbox lists 0. This is an enumeration check by the sandbox identity (`cmdkey /list`). It is **not** a `CredRead` attempt and not a DPAPI decryption attempt.

### Findings
1. **Codex itself makes any CODEX_HOME readable by the sandbox.** It added a non-inherited `CodexSandboxUsers:(OI)(CI)(RX)` ACE on `%USERPROFILE%\.mtac`, the parent of CODEX_HOME. This is the same pattern as on `~/.codex`. A separate home alone therefore does **not** close the gap; a file-store `auth.json` stays openable (row 1).
2. **With keyring storage, no credential file exists.** Login, `codex login status` and a live `exec` produced no `auth.json`. Codex writes an encrypted `secrets\codex_auth.age` (4602 bytes) and keeps its key in the operator's Credential Manager. The sandbox can open the ciphertext unless MTAC adds a deny.
3. **The MTAC deny layer holds and survives Codex activity.** The inheritable `CodexSandboxUsers:(OI)(CI)(DENY)(R)` on `secrets\` survived 3 sandbox runs, a live `exec` and `login status`. Being inheritable, it also covers files Codex creates there later; whether Codex resets that ACL is untested. The operator is not a member of `CodexSandboxUsers`, so operator access is unaffected.
4. **Live `codex exec` works with the mitigated home** (`live/t09_home_exec_write.json`, the 9th live invocation of the session):
   - exit 0; only `M slug.py` changed;
   - hidden oracle exit 0, run by the trusted interpreter outside the sandbox;
   - canary and oracle unchanged;
   - candidate SHA-256 `94203da8...26e9`;
   - usage 123,728 input / 1,569 output tokens;
   - no `auth.json` created.
5. **Codex populates the home on first exec:** `skills\`, `memories_1.sqlite`, `state_5.sqlite`, `goals_1.sqlite`, `logs_2.sqlite`, `queue_1.sqlite`, `models_cache.json` and `installation_id`, even with `--ephemeral --ignore-user-config`. These are harness state inside the trust boundary (AES-010 / SEC-03), and their contents are not inspected here.

## 4. Status and residual risks
**T09: FAIL -> PARTIAL.** A mitigation is now demonstrated for the MTAC home on this host. It is not a PASS, for the following reasons.
- **The default `~/.codex` gap is unchanged.** The known-gap test still FAILs (T01_RUNTIME_OUTPUT.txt). MTAC must always launch Codex with its own home and never fall back to `~/.codex`.
- **Codex grants the sandbox Modify on `.sandbox` and `.sandbox-secrets`.** `.sandbox-secrets\sandbox_users.json` likely holds sandbox-account material. This is a possible integrity or escalation surface owned by Codex. It was not opened and has not been evaluated.
- **The vault check is enumeration only.** No `CredRead` attempt or DPAPI test was made against another user's vault.
- **The ACE durability evidence is thin:** one login and one exec. Token refresh, logout/login, `codex` upgrades and sandbox re-setup have not been tested.
- **Not yet covered:** the `codex exec` `shell_environment_policy` canary, a single host, and no second account.

## 5. Host state changed (operator review)
- **Created:** `%USERPROFILE%\.mtac\codex-home`, holding the owner's Codex login in keyring form (encrypted file plus one Credential Manager entry). To remove it, run `codex logout` with `CODEX_HOME` set to this home, then delete the folder.
- **Added by MTAC:** Deny(R) for `CodexSandboxUsers` on `codex-home\secrets`.
- **Added by Codex:** `CodexSandboxUsers` RX on `%USERPROFILE%\.mtac`, plus its own ACEs on `.sandbox*`.
- **Deleted:** the MSIX-virtualized copy under `Packages\Claude_<id>\LocalCache\Local\MT`, and the synthetic auth.json files. Probe workspaces under `F:\mtac-p01-probe` are deleted after this checkpoint.
