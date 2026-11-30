# MTAC P01 - W2 (8 GB target host) offline test bundle. Run from the unzipped bundle folder:
#   powershell -ExecutionPolicy Bypass -File .\run_w2.ps1
# Needs no network, no admin, installs nothing outside this folder. Takes about 15 minutes.
# Result: mtac_w2_results.zip next to this script; copy it back to the main machine.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$work = Join-Path $root 'work'
Write-Host '[1/6] Verifying bundle integrity (SHA-256 manifest)...'
$manifest = Get-Content (Join-Path $root 'MANIFEST.sha256')
foreach ($line in $manifest) {
  $hash, $rel = $line -split '  ', 2
  $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $root $rel)).Hash.ToLower()
  if ($actual -ne $hash) { throw "Integrity check failed for $rel" }
}
Write-Host '      OK'
Write-Host '[2/6] Verifying Python 3.13.5 package (SHA-512 from nuget.org, recorded in P01)...'
$nupkg = Join-Path $root 'python.3.13.5.nupkg'
$expected = 'Uig2D9G9kCzLy5FHs+roPN8RGpFsPEcl0UjGww3XEVaJy1ixVbvoPzjcUS4hR82WKF++qG8HRSDMsGVfhug05g=='
$sha = [Convert]::ToBase64String([Security.Cryptography.SHA512]::Create().ComputeHash([IO.File]::ReadAllBytes($nupkg)))
if ($sha -ne $expected) { throw 'Python package SHA-512 mismatch' }
Write-Host '      OK'
if (Test-Path $work) { Remove-Item $work -Recurse -Force }
New-Item -ItemType Directory $work | Out-Null
Write-Host '[3/6] Unpacking Python, source and the frozen app...'
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::ExtractToDirectory($nupkg, (Join-Path $work 'python'))
[IO.Compression.ZipFile]::ExtractToDirectory((Join-Path $root 'src.zip'), (Join-Path $work 'src'))
[IO.Compression.ZipFile]::ExtractToDirectory((Join-Path $root 'frozen_app.zip'), (Join-Path $work 'frozen'))
$py = Join-Path $work 'python\tools\python.exe'
& $py -c "import sys; assert sys.version_info[:3] == (3, 13, 5), sys.version; print('      Python', sys.version.split()[0])"
Write-Host '[4/6] Creating venv and installing pinned wheels offline (hash-checked)...'
& $py -m venv (Join-Path $work 'venv')
$vpy = Join-Path $work 'venv\Scripts\python.exe'
& $vpy -m pip install --no-index --find-links (Join-Path $root 'wheelhouse') --require-hashes --no-deps --only-binary=:all: -r (Join-Path $work 'src\lab\p01\requirements-lab.txt') --quiet
if ($LASTEXITCODE -ne 0) { throw 'offline install failed' }
Write-Host '      OK'
Write-Host '[5/6] Running tests and measurements (about 12 minutes; please leave the PC idle)...'
$env:W2_ORIG_PATH = $env:PATH
$results = Join-Path $work 'results'
& $vpy (Join-Path $work 'src\lab\p01\tools\w2_runner.py') --src (Join-Path $work 'src') --frozen (Join-Path $work 'frozen\mtac_qt_smoke\mtac_qt_smoke.exe') --out $results
if ($LASTEXITCODE -ne 0) { throw 'runner failed' }
Write-Host '[6/6] Packing results...'
$zip = Join-Path $root 'mtac_w2_results.zip'
if (Test-Path $zip) { Remove-Item $zip -Force }
[IO.Compression.ZipFile]::CreateFromDirectory($results, $zip)
Write-Host ''
Write-Host "DONE. Copy this file back to the main machine: $zip"
