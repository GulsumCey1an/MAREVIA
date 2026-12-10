# demo (default): single offline process, backend serves built frontend at http://127.0.0.1:8000
# dev: backend with reload on :8000 + Vite dev server on :5173 (proxy /api)
param([ValidateSet("demo", "dev")][string]$Mode = "demo")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
if ($Mode -eq "demo") {
  if (-not (Test-Path (Join-Path $root "frontend\dist\index.html"))) {
    Push-Location (Join-Path $root "frontend"); npm run build; Pop-Location
  }
  Write-Host "MAREVIA demo -> http://127.0.0.1:8000"
  Set-Location (Join-Path $root "backend")
  & $py -m uvicorn marevia.api.app:app --host 127.0.0.1 --port 8000
} else {
  Start-Process -WorkingDirectory (Join-Path $root "backend") -FilePath $py -ArgumentList "-m","uvicorn","marevia.api.app:app","--host","127.0.0.1","--port","8000","--reload"
  Set-Location (Join-Path $root "frontend")
  Write-Host "MAREVIA dev -> http://127.0.0.1:5173"
  npm run dev
}
