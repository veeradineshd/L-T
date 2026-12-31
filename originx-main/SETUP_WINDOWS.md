# Windows & VS Code Setup Guide

## Prerequisites

- **Windows 10/11 (x64)**
- **Node.js** `v25.8.0` / **npm** `11.11.0` (verified on this machine)
- **Python** `3.10.11` (installed at `C:\Users\Admin\AppData\Local\Programs\Python\Python310\python.exe`)
- **VS Code** with recommended extensions in `.vscode/extensions.json`

## Persistent Environment Location

All dependencies are stored locally inside the project workspace so they survive closing VS Code, closing PowerShell, rebooting Windows, and restarting Antigravity:

- Python virtual environment: `backend\.venv\`
- OPA Windows executable: `backend\bin\opa.exe` (also copied to `backend\.venv\Scripts\opa.exe`)
- Node dependencies: `node_modules\` (pinned via `package-lock.json`)

## Scripts

- `.\setup_originx.ps1` — Idempotent setup; checks Python/Node, creates `backend\.venv` if missing, installs `requirements.txt` and `npm ci` only when needed, creates `.env` files from `.env.example` without overwriting existing ones.
- `.\start_originx.ps1` — Validates environment + OPA, starts FastAPI (`127.0.0.1:8000`) and Vite (`localhost:5173`), and records PIDs in `.originx_pids.json`. If `JOB_MODE=worker` is set in `backend\.env`, also starts `app.workers.analysis_worker`.
- `.\start_backend.ps1` — Starts only the FastAPI backend with `--reload`.
- `.\start_frontend.ps1` — Starts only the Vite React dev server.
- `.\stop_originx.ps1` — Stops processes recorded in `.originx_pids.json`.

## VS Code Integration

Open `E:\Downloads\originx` in VS Code:
- `.vscode\settings.json` selects `backend\.venv\Scripts\python.exe` as the Python interpreter and puts `backend\.venv\Scripts` + `backend\bin` on the integrated terminal `PATH`.
- `.vscode\launch.json` provides **OriginX: FastAPI Backend** and **OriginX: Analysis Worker** debug configurations.
- `.vscode\tasks.json` provides **OriginX: Setup**, **OriginX: Start All**, **OriginX: Stop All**, **OriginX: Backend Tests (pytest)**, and **OriginX: Frontend Build**.
