# Frontend Setup (React + Vite)

The existing OriginX React frontend (`src/`) is preserved with its branding, login animation, pastel aurora theme, slate/indigo dashboard palette, upload UI, and lock screens.

## Environment Variables (`.env` / `.env.example`)

```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
VITE_SUPABASE_URL=
VITE_SUPABASE_ANON_KEY=
```

Never place `SUPABASE_SERVICE_ROLE_KEY` or backend secrets in `.env` or any `VITE_*` variable.

## Modes of Operation

1. **Live Backend Mode** (when signed in via `/api/v1/auth/login` or `/api/v1/auth/register`):
   - Top bar displays `Live Backend · <role>`.
   - All uploads, analysis jobs, module results, evidence verification/downloads, Rights Vault, Consent Manager, Policies, Provenance Graph, Reviews, and Publication Gate call the real FastAPI backend.
2. **Offline Preview Mode** (`Offline preview (demo)` button on Login):
   - Top bar displays `Offline preview · simulated`.
   - Allows exploring the UI with local sample data when Supabase/backend is not yet configured; clearly labeled as simulated and never presented as genuine verification.

## Build & Dev Commands

```powershell
npm run dev
npm run build
```
