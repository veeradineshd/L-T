# OriginX / Provenance-Graph — New Backend (`backend_new`)

A completely independent FastAPI + SQLAlchemy 2.0 backend built from scratch for **AI Content Compliance as a Pre-Publication Gate**.
The existing React/Vite frontend (`src/`, `public/`, `index.html`) is preserved without modification and connects directly via `/api/v1`.

## Quick Start (Windows PowerShell)

```powershell
cd originx-main\backend_new
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs: `http://localhost:8000/docs`

## Running the Existing Frontend

In a second terminal:
```powershell
cd originx-main
npm install
npm run dev
```

Frontend runs at `http://localhost:5173` and points to `http://localhost:8000/api/v1` by default (configurable via `VITE_API_BASE_URL`).

## Docker Deployment (with PostgreSQL)

```powershell
cd originx-main\backend_new
docker compose up --build
```

## Architecture

- `app/main.py` — FastAPI application factory & CORS
- `app/core/` — Config, JWT/bcrypt/PBKDF2 security, RBAC, logging, exceptions
- `app/database/` — SQLAlchemy 2.0 engine & normalized models (UUIDs, org isolation, foreign keys, indexes)
- `app/api/` — `/api/v1` REST routers (`auth`, `assets`, `analysis`, `rights`, `consent`, `policies`, `provenance`, `evidence`, `reviews`, `users`, `health`)
- `app/modules/` — All 8 compliance modules (honest `unavailable` / `heuristic` / `cryptographic` / `rule` labeling; zero fabricated scores)
- `app/graph/` — Provenance graph engine returning React Flow `{ nodes, edges }`
- `app/services/` — Decision engine (GO/FLAG/BLOCK, no score averaging), policy seeding, Ed25519 evidence signing & verification, immutable audit logs
- `app/workers/` — Background analysis worker orchestrating all 8 modules
