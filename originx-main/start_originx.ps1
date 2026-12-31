$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Backend = Join-Path $Root "backend"
$VenvScripts = Join-Path $Backend ".venv\Scripts"
$VenvPy = Join-Path $VenvScripts "python.exe"
$PidFile = Join-Path $Root ".originx_pids.json"

Write-Host "=== Starting OriginX ===" -ForegroundColor Cyan

if (-not (Get-Command node -ErrorAction SilentlyContinue)) { Write-Error "Node.js is missing." }
if (-not (Test-Path $VenvPy)) { Write-Error "backend\.venv is missing. Run .\setup_originx.ps1 first." }
if (-not (Test-Path (Join-Path $Backend ".env"))) { Write-Error "backend\.env is missing. Run .\setup_originx.ps1 first." }
if (-not (Test-Path (Join-Path $Root "node_modules"))) { Write-Error "node_modules is missing. Run .\setup_originx.ps1 first." }

$OpaPath = Join-Path $Backend "bin\opa.exe"
if (Test-Path $OpaPath) {
    Write-Host "OPA verified: $OpaPath" -ForegroundColor Green
} elseif (Get-Command opa -ErrorAction SilentlyContinue) {
    Write-Host "OPA verified on PATH" -ForegroundColor Green
} else {
    Write-Warning "OPA executable not found; policy checks will be unavailable."
}

$env:PATH = "$VenvScripts;$(Join-Path $Backend 'bin');$env:PATH"

$beProc = Start-Process -FilePath $VenvPy -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory $Backend -PassThru
$feProc = Start-Process -FilePath "cmd.exe" -ArgumentList "/c", "npm run dev" -WorkingDirectory $Root -PassThru

$pids = @{ backend = $beProc.Id; frontend = $feProc.Id }

$envContent = Get-Content (Join-Path $Backend ".env") -ErrorAction SilentlyContinue
if ($envContent -match '^JOB_MODE=worker\s*$') {
    $wkProc = Start-Process -FilePath $VenvPy -ArgumentList "-m", "app.workers.analysis_worker" -WorkingDirectory $Backend -PassThru
    $pids.worker = $wkProc.Id
    Write-Host "Worker started (PID $($wkProc.Id))"
}

$pids | ConvertTo-Json | Out-File -Encoding utf8 $PidFile

Write-Host ""
Write-Host "OriginX is running:" -ForegroundColor Green
Write-Host "  Frontend : http://localhost:5173"
Write-Host "  Backend  : http://127.0.0.1:8000"
Write-Host "  API Docs : http://127.0.0.1:8000/docs"
Write-Host "  Stop all : .\stop_originx.ps1"
