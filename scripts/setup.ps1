# One-time setup. Reuses globally installed packages via --system-site-packages;
# pip only installs what is missing from the pinned list.
$ErrorActionPreference = "Stop"
function Assert-Ok($what) { if ($LASTEXITCODE -ne 0) { Write-Error "$what failed (exit $LASTEXITCODE)"; exit 1 } }

# Windows locks files in node_modules while Vite/uvicorn run -> npm ci fails half-way (EPERM/EBUSY).
# Stop only MAREVIA's own dev servers (node/python listening on 5173/8000) before reinstalling.
function Stop-DevServers {
  foreach ($port in 5173, 8000) {
    Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | ForEach-Object {
      $p = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue
      if ($p -and $p.ProcessName -match '^(node|python)') {
        Write-Host "Stopping $($p.ProcessName) (pid $($p.Id)) on port $port"
        Stop-Process -Id $p.Id -Force -Confirm:$false
      }
    }
  }
  Start-Sleep -Milliseconds 500
}

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not (Test-Path ".venv")) { py -3.11 -m venv --system-site-packages .venv; Assert-Ok "venv" }
& .\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -q -r backend\requirements.txt; Assert-Ok "pip install"

Stop-DevServers
Push-Location frontend
npm ci --no-fund --no-audit
if ($LASTEXITCODE -ne 0) {
  Write-Warning "npm ci failed; removing node_modules and retrying once"
  Stop-DevServers
  if (Test-Path node_modules) { Remove-Item -Recurse -Force node_modules }
  npm ci --no-fund --no-audit; Assert-Ok "npm ci"
}
if (-not (Test-Path node_modules\.bin)) { Write-Error "node_modules incomplete after npm ci"; exit 1 }
npm run build; Assert-Ok "frontend build"
Pop-Location
New-Item -ItemType Directory -Force data\official, data\uploads, data\derived, data\logs | Out-Null
Write-Host "Setup complete. Start with: powershell -ExecutionPolicy Bypass -File scripts\start.ps1"
