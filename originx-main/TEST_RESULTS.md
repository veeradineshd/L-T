# Test & Verification Results

All tests below were executed on Windows with real installed packages in `backend\.venv` and `node_modules\`.

## Summary

| Suite / Check | Result | Notes |
|---|---|---|
| Python dependency imports (`fastapi`, `sqlalchemy`, `supabase`, `cv2`, `librosa`, `soundfile`, `faiss`, `imagehash`, `networkx`, `pypdf`, `reportlab`, `pytest`) | **Passed** | Verified inside `backend\.venv` |
| OPA binary & Rego policy check (`opa version`, `opa check .\policies\`) | **Passed** | OPA `1.23.3` (`windows/amd64`, Rego v1) |
| Full Backend `pytest -q` | **400 passed, 1 skipped** | Skipped: `tests/integration/test_rls.py` (requires `TEST_DATABASE_URL` pointing to live Postgres/Supabase) |
| End-to-End Backend Integration (`TestClient` with SQLite + local storage + real OPA + real Pillow/ImageHash/FAISS) | **Passed** | Verified `/health`, `/health/ready` (`opa: true`), `/openapi.json` (39 paths), `POST /assets/upload` (`201`), `POST /analysis` (`202`), polling to `completed`, 8-module results, OPA `FLAG` verdict, `POST /evidence/{id}/verify` (`signature_valid: True`, `asset_integrity: True`), `401` unauthenticated guard |
| Frontend Production Build (`npm run build`) | **Passed** | Vite 6.4.6 built `dist/` cleanly (2276 modules transformed, exit code 0) |

## Unverified / Pending External Credentials

- **Live Supabase Auth, Postgres RLS (`test_rls.py`), and Supabase Storage**: Not verified because live Supabase project URL/keys and `TEST_DATABASE_URL` were not provided.
- **Trained AI Detector Weights (`GENERATOR_MODEL_PATH`)**: Not verified because no TorchScript model weights are supplied.
- **ExifTool**: Not installed on this machine (`health/ready` reports `exiftool: false`).
