# ADR-007 option B, step 2: run INSIDE the mtac-agent PowerShell window (opened via runas by the owner).
# Creates the agent's own protected MTAC CODEX_HOME with keyring storage. No password is handled here.
$ErrorActionPreference = 'Stop'
$who = (whoami)
if ($who -notmatch 'mtac-agent$') { throw "Run this as mtac-agent (current: $who)" }
$mtac = Join-Path $env:USERPROFILE '.mtac'
$home2 = Join-Path $mtac 'codex-home'
New-Item -ItemType Directory -Force $home2 | Out-Null
# protected DACL: this account + SYSTEM only (same pattern as the operator's MTAC home)
icacls $mtac /inheritance:r /grant:r "$($env:USERDOMAIN)\$($env:USERNAME):(OI)(CI)F" /grant:r '*S-1-5-18:(OI)(CI)F' | Out-Null
Set-Content -LiteralPath (Join-Path $home2 'config.toml') -Encoding ascii -Value @(
  '# MTAC ADR-007 option B agent CODEX_HOME. Credentials in the OS store, never auth.json.',
  'cli_auth_credentials_store = "keyring"')
$env:CODEX_HOME = $home2
Write-Host "whoami: $who"
Write-Host "CODEX_HOME: $home2 (protected; keyring store)"
Write-Host ""
Write-Host "NEXT (owner): run   codex login   in THIS window and complete the browser sign-in."
Write-Host "Then run:           codex login status"
Write-Host "Tell Claude 'agent login done'. Do not run any probe until the quota for option B is approved."
