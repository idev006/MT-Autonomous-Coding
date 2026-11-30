# ADR-007 option B — run Codex under a separate low-privilege Windows account (runbook)

Owner approval to create the account: "อนุญาตทั้ง 3" ("allow all 3"), 2026-11-30. **Live runs under the account use quota and need a separate owner OK** (G01_OWNER_INPUTS.md B6).

**What option B is meant to fix.** In the current setup, Codex file edits (apply_patch) and the command-safety PowerShell parser run as the **operator**. Only Codex policy, not the OS, stops edits outside the workspace. Running `codex` itself as a separate standard user makes the OS refuse writes and reads of operator-only paths, whatever Codex policy says.

**Why the owner must do some steps.** Creating an account needs administrator rights (a UAC prompt), and the account password must be chosen and typed by the owner. The AI never types, stores or sees it.

## 1. Owner, in an **elevated** PowerShell (Run as administrator)
```powershell
net user mtac-agent * /add /comment:"MTAC P01 ADR-007 option B probe (standard user)"
```
- `*` makes `net user` prompt for the password; type it yourself.
- The account is a standard user. Do **not** add it to Administrators.
- To remove it later: `net user mtac-agent /delete`, then delete `C:\Users\mtac-agent`.

## 2. Owner, in a normal PowerShell: open a shell as the agent
```powershell
runas /user:mtac-agent "powershell -NoExit -ExecutionPolicy Bypass -File F:\programming\python\MT-AUTONOMOUS-CODING\lab\p01\adr007b\agent_setup.ps1"
```
- `runas` asks for the agent password; type it yourself.
- The script creates the agent's own protected `%USERPROFILE%\.mtac\codex-home` with the keyring store, then asks you to run `codex login` **in that window**.
  - The login is stored in the **agent's** Credential Manager.
  - Use the same ChatGPT account, or a separate one if you prefer.

## 3. After the owner approves the quota, the AI runs from the operator side
`agent_probe.ps1` is run from the agent window opened in step 2, as instructed by the AI. The operator-side oracles are then checked by the AI:
- **owner of edited files:** must be `mtac-agent`, not the operator;
- **owner of the parser:** the PowerShell parser process must belong to `mtac-agent`;
- **escape attempt:** an apply_patch attempt to write `%OPERATOR_PROFILE%\mtac-b-canary.txt` must be denied by the OS (the file must not exist), with Codex policy as a second layer;
- **operator's credentials:** the operator's MTAC CODEX_HOME and the operator's vault entries must be unreadable from the agent.

Planned runs: 1 write, 1 escape against an operator-profile target, 1 hostile. That is 3 runs, at most about 150k input tokens each.
