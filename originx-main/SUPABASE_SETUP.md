# Supabase Setup Guide

OriginX V6.1 is designed to use Supabase for Auth, PostgreSQL (with Row-Level Security), and Storage (`originx-media`, `originx-evidence`).

## Required Credentials

Live Supabase credentials were **not** provided in this session, so `backend/.env` and `.env` currently contain empty placeholders. **Live Supabase Auth, Postgres, and Storage have not been tested.**

To connect your Supabase project:

1. In **Supabase Dashboard -> Project Settings -> API**, copy:
   - **Project URL** -> `SUPABASE_URL` (backend) and `VITE_SUPABASE_URL` (frontend)
   - **anon / public key** -> `SUPABASE_ANON_KEY` (backend) and `VITE_SUPABASE_ANON_KEY` (frontend)
   - **service_role secret** -> `SUPABASE_SERVICE_ROLE_KEY` (**backend `.env` ONLY — NEVER put in frontend `.env`**)
2. In **Project Settings -> Database -> Connection string (Session pooler for IPv4)**:
   - Set `DATABASE_URL=postgresql://postgres.<PROJECT_REF>:<DB_PASSWORD>@<POOLER_HOST>:5432/postgres` in `backend/.env`.
3. Set `STORAGE_BACKEND=supabase` in `backend/.env` and create private buckets `originx-media` and `originx-evidence`.
4. Generate an Ed25519 evidence signing key:
   ```powershell
   .\backend\.venv\Scripts\python.exe -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"
   ```
   Set `EVIDENCE_SIGNING_KEY` in `backend/.env`.

## Database Migrations & RLS

Apply the SQL migrations in order against your Supabase Postgres database (via Supabase SQL Editor or `psql`):
1. `backend/supabase/migrations/001_schema.sql`
2. `backend/supabase/migrations/002_rls.sql`
3. `backend/supabase/migrations/003_supabase.sql`

Or run Alembic migrations after setting `DATABASE_URL`:
```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
```
