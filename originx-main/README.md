# OriginX — Pre-Publication Content Compliance & Provenance Platform

OriginX integrates the existing React + Vite frontend with the V6.1 FastAPI backend, OPA/Rego policy engine, signed evidence generator, and Supabase-ready persistence layer.

## Architecture

- **Frontend (`src/`)**: React 18, Vite 6, Tailwind CSS 4, React Router v6, Recharts, React Flow (`@xyflow/react`), Lucide icons.
- **Backend (`backend/`)**: FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, Supabase client, OpenCV, ImageHash, FAISS (`faiss-cpu`), Librosa, SoundFile, NetworkX, PyPDF, ReportLab, and OPA CLI (`backend/bin/opa.exe`).
- **API Prefix**: `/api/v1` (OpenAPI at `http://127.0.0.1:8000/docs`).

## Quick Start (Windows / VS Code)

1. Run setup once (only installs if missing):
   ```powershell
   .\setup_originx.ps1
   ```
2. Start backend and frontend together:
   ```powershell
   .\start_originx.ps1
   ```
   - Frontend: `http://localhost:5173`
   - Backend API: `http://127.0.0.1:8000`
   - OpenAPI Docs: `http://127.0.0.1:8000/docs`
3. Stop both services:
   ```powershell
   .\stop_originx.ps1
   ```

## Documentation Index

- [SETUP_WINDOWS.md](SETUP_WINDOWS.md) — Windows & VS Code setup, startup/stop scripts
- [DEPENDENCY_INSTALLATION.md](DEPENDENCY_INSTALLATION.md) — Persistent Python venv & Node lockfile setup
- [BACKEND_SETUP.md](BACKEND_SETUP.md) — FastAPI V6.1 backend, workers, and local SQLite vs Postgres
- [FRONTEND_SETUP.md](FRONTEND_SETUP.md) — React frontend, env variables, live vs offline preview modes
- [SUPABASE_SETUP.md](SUPABASE_SETUP.md) — Supabase Auth, Postgres migrations, RLS, and Storage
- [OPA_SETUP.md](OPA_SETUP.md) — OPA Windows binary, Rego policy checks, and server-mode notes
- [MODEL_SETUP.md](MODEL_SETUP.md) — AI model/weights availability and `backend/models/` configuration
- [API_INTEGRATION.md](API_INTEGRATION.md) — Frontend-to-backend endpoint mapping and reliability handling
- [TEST_RESULTS.md](TEST_RESULTS.md) — Observed test results, coverage, and unverified external items
