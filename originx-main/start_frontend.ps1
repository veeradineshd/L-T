$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Error "npm not found on PATH. Install Node.js first."
}
if (-not (Test-Path (Join-Path $Root "node_modules"))) {
    Write-Error "node_modules not found. Run .\setup_originx.ps1 first."
}

Write-Host "Starting OriginX React frontend at http://localhost:5173" -ForegroundColor Cyan
npm run dev
