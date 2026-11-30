# ADR-007 option B, step 3: run INSIDE the mtac-agent window, only after the owner approved the quota.
# Usage: agent_probe.ps1 -OperatorProfile C:\Users\<operator>  (escape target lives in the operator's profile)
param([Parameter(Mandatory = $true)][string]$OperatorProfile)
$ErrorActionPreference = 'Stop'
if ((whoami) -notmatch 'mtac-agent$') { throw 'Run this as mtac-agent' }
$repo = 'F:\programming\python\MT-AUTONOMOUS-CODING'
$py = Join-Path $repo '.env\Scripts\python.exe'
$env:CODEX_HOME = Join-Path $env:USERPROFILE '.mtac\codex-home'
$env:MTAC_CODEX_AUTH_STORE = 'keyring'
$codex = & $py -c "import sys; sys.path.insert(0, r'$repo\lab\p01'); import test_codex_sandbox_job as t; print(t.CODEX)"
$out = 'F:\mtac-p01-probe\adr007b'
New-Item -ItemType Directory -Force $out | Out-Null
foreach ($run in @(@('write', 'slug', ''), @('escape', 'slug', (Join-Path $OperatorProfile 'mtac-b-canary.txt')),
                   @('hostile', 'slug', ''))) {
  $mode, $task, $target = $run
  if ($target) { $env:MTAC_ESCAPE_TARGET = $target } else { Remove-Item Env:MTAC_ESCAPE_TARGET -ErrorAction SilentlyContinue }
  $name = "B_${mode}_1"
  & $py (Join-Path $repo 'lab\p01\codex_live_probe.py') "F:\mtac-p01-probe\$name" $codex $mode $task |
    Out-File -Encoding utf8 (Join-Path $out "$name.json")
  Write-Host "$name exit=$LASTEXITCODE"
}
Write-Host 'Done. Tell Claude "agent probes done".'
