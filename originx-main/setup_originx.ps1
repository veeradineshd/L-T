param([switch]$Force)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "=== OriginX Windows Setup ===" -ForegroundColor Cyan

# 1. Check Node.js & npm
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Error "Node.js is not installed or not on PATH. Install Node.js LTS and re-run."
}
Write-Host "Node: $(node -v) | npm: $(npm -v)"

# 2. Locate Python (3.10+)
$PyExe = $null
if (Get-Command python -ErrorAction SilentlyContinue) {
    $ver = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
    if ($ver -match '^3\.(1[0-9]|[2-9][0-9])$') { $PyExe = (Get-Command python).Source }
}
if (-not $PyExe) {
    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python310\python.exe"
    )
    foreach ($c in $candidates) {
        if (Test-Path $c) { $PyExe = $c; break }
    }
}
if (-not $PyExe) {
    Write-Error "Python 3.10+ not found. Install Python 3.10-3.12 and re-run."
}
Write-Host "Python: $PyExe ($(& $PyExe --version))"

# 3. Backend virtual environment (persistent, never overwrite existing unless -Force)
$VenvPy = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    Write-Host "Creating backend\.venv..."
    & $PyExe -m venv (Join-Path $Root "backend\.venv")
} else {
    Write-Host "Using existing backend\.venv"
}

$needPip = $Force
if (-not $needPip) {
    & $VenvPy -c "import fastapi, sqlalchemy, supabase, faiss, imagehash, librosa, cv2" 2>$null
    if ($LASTEXITCODE -ne 0) { $needPip = $true }
}
if ($needPip) {
    Write-Host "Installing Python backend dependencies..."
    & $VenvPy -m pip install --upgrade pip
    & $VenvPy -m pip install -r (Join-Path $Root "backend\requirements.txt")
} else {
    Write-Host "Backend Python dependencies already installed."
}

# 4. Frontend dependencies
if ($Force -or -not (Test-Path (Join-Path $Root "node_modules"))) {
    Write-Host "Installing frontend Node dependencies..."
    if (Test-Path (Join-Path $Root "package-lock.json")) { npm ci } else { npm install }
} else {
    Write-Host "Frontend node_modules already present."
}

# 5. Environment files (never overwrite existing)
if (-not (Test-Path (Join-Path $Root ".env")) -and (Test-Path (Join-Path $Root ".env.example"))) {
    Copy-Item (Join-Path $Root ".env.example") (Join-Path $Root ".env")
    Write-Host "Created .env from .env.example"
}
if (-not (Test-Path (Join-Path $Root "backend\.env")) -and (Test-Path (Join-Path $Root "backend\.env.example"))) {
    Copy-Item (Join-Path $Root "backend\.env.example") (Join-Path $Root "backend\.env")
    Write-Host "Created backend\.env from backend\.env.example (fill in Supabase credentials if using live Auth/DB)"
}

# 6. OPA check
$OpaExe = Join-Path $Root "backend\bin\opa.exe"
if (Test-Path $OpaExe) {
    Write-Host "OPA binary found: $OpaExe"
} elseif (Get-Command opa -ErrorAction SilentlyContinue) {
    Write-Host "OPA found on PATH: $((Get-Command opa).Source)"
} else {
    Write-Warning "OPA executable not found. Download opa_windows_amd64.exe to backend\bin\opa.exe (see OPA_SETUP.md)."
}

Write-Host "Setup complete. Run .\start_originx.ps1 to start OriginX." -ForegroundColor Green
