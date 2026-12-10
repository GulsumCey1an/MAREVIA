# One-time setup (offline after first run). Reuses globally installed packages via --system-site-packages;
# pip only installs what is missing from the pinned list.
$ErrorActionPreference = "Stop"
function Assert-Ok($what) { if ($LASTEXITCODE -ne 0) { Write-Error "$what failed (exit $LASTEXITCODE)"; exit 1 } }
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not (Test-Path ".venv")) { py -3.11 -m venv --system-site-packages .venv; Assert-Ok "venv" }
& .\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -q -r backend\requirements.txt; Assert-Ok "pip install"
Push-Location frontend
npm ci --no-fund --no-audit; Assert-Ok "npm ci (close running dev servers first)"
npm run build; Assert-Ok "frontend build"
Pop-Location
New-Item -ItemType Directory -Force data\official, data\uploads, data\derived, data\logs | Out-Null
Write-Host "Setup complete. Start with: powershell -ExecutionPolicy Bypass -File scripts\start.ps1"
