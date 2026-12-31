$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Backend = Join-Path $Root "backend"
$VenvScripts = Join-Path $Backend ".venv\Scripts"
$VenvPy = Join-Path $VenvScripts "python.exe"

if (-not (Test-Path $VenvPy)) {
    Write-Error "backend\.venv not found. Run .\setup_originx.ps1 first."
}
if (-not (Test-Path (Join-Path $Backend ".env"))) {
    Write-Error "backend\.env not found. Copy backend\.env.example to backend\.env and configure it."
}

$env:PATH = "$VenvScripts;$(Join-Path $Backend 'bin');$env:PATH"
Set-Location $Backend

if (Get-Command opa -ErrorAction SilentlyContinue) {
    Write-Host "OPA: $(opa version | Select-Object -First 1)" -ForegroundColor Green
} else {
    Write-Warning "OPA not found on PATH; policy evaluations will report unavailable/FLAG."
}

Write-Host "Starting OriginX FastAPI backend at http://127.0.0.1:8000 (docs: http://127.0.0.1:8000/docs)" -ForegroundColor Cyan
& $VenvPy -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
