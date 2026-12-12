# Runs backend tests + frontend typecheck/build. Exit code != 0 on any failure.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
Push-Location (Join-Path $root "backend"); & $py -m pytest; $b = $LASTEXITCODE; Pop-Location
Push-Location (Join-Path $root "frontend"); npx tsc --noEmit -p .; $t = $LASTEXITCODE; Pop-Location
& $py (Join-Path $root "scripts\marevia_launcher.py") derle; $f = $LASTEXITCODE; if ($t -ne 0) { $f = $t }
if ($b -ne 0 -or $f -ne 0) { Write-Error "TESTS FAILED (backend=$b frontend=$f)"; exit 1 }
Write-Host "ALL CHECKS PASSED"
