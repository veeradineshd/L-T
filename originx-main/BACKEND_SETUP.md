# Backend Setup (OriginX V6.1 FastAPI)

The V6.1 backend lives in `backend/` and preserves all 8 analysis modules, the central capability registry, OPA/Rego policy engine, GO/FLAG/BLOCK gate, Ed25519 evidence signing, provenance graph, and review/publication workflow.

## Configuration (`backend/.env`)

`backend/.env` is pre-configured for local development with SQLite and local file storage:
- `APP_ENV=development`
- `DATABASE_URL=sqlite:///./storage/dev.db`
- `STORAGE_BACKEND=local`
- `LOCAL_STORAGE_DIR=./storage/objects`
- `JOB_MODE=inline` (runs analysis in a background thread inside FastAPI; set `JOB_MODE=worker` to run `python -m app.workers.analysis_worker` separately)
- `DEMO_MODE=false`
- `OPA_BINARY=./bin/opa.exe`
- `CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173`

## Running Manually

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If `JOB_MODE=worker`:
```powershell
cd backend
.\.venv\Scripts\python.exe -m app.workers.analysis_worker
```

## Health & OpenAPI

- `GET http://127.0.0.1:8000/api/v1/health`
- `GET http://127.0.0.1:8000/api/v1/health/ready`
- `GET http://127.0.0.1:8000/docs`
