# Runs backend tests + frontend typecheck/build. Exit code != 0 on any failure.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
Push-Location (Join-Path $root "backend"); & $py -m pytest; $b = $LASTEXITCODE; Pop-Location
Push-Location (Join-Path $root "frontend"); npm run build; $f = $LASTEXITCODE; Pop-Location
if ($b -ne 0 -or $f -ne 0) { Write-Error "TESTS FAILED (backend=$b frontend=$f)"; exit 1 }
Write-Host "ALL CHECKS PASSED"
