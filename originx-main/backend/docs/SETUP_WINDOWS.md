# Windows setup
1. Install Python 3.12 (tick "Add to PATH") and VS Code with the Python extension.
2. Unzip the project, open the folder in VS Code, open a PowerShell terminal.
3. If activation is blocked: `Set-ExecutionPolicy -Scope Process RemoteSigned`.
4. `py -3.12 -m venv .venv`, `.\.venv\Scripts\Activate.ps1`, `pip install -r requirements.txt`.
5. **OPA (required, otherwise every verdict is FLAG):** download `opa_windows_amd64.exe` (version 1.x) from the
   Open Policy Agent releases page, save it as `opa.exe` in the project folder and set `OPA_BINARY=./opa.exe`.
6. ExifTool (optional): install it, then set `EXIFTOOL_PATH` to `exiftool.exe`.
7. `Copy-Item .env.example .env` and fill it in (see SUPABASE_SETUP.md).
8. `alembic upgrade head`, then run the API and, in a second terminal, the worker.

Without Supabase (tests and local exploration only): set `DATABASE_URL=sqlite:///./storage/dev.db`,
`STORAGE_BACKEND=local`. Protected endpoints still need a valid token, so sign-in needs Supabase.
`JOB_MODE=inline` runs analysis without a separate worker (development only).

Docker alternative: `docker compose up --build`.

## V4 notes
- **Tests need `opa` on your PATH.** The test skip check looks up `opa` on PATH, not `OPA_BINARY`. Add the folder that
  contains `opa.exe` to PATH, or copy `opa.exe` into `.venv\Scripts`. Without it, the OPA-dependent tests skip (they are
  reported as skipped, never as passed).
- Run the test suite: `python -m pytest -q`. Expected output without `TEST_DATABASE_URL`: all tests pass, with one skipped
  (the Postgres RLS test).
- Optional adapter settings, all empty by default: `SEGMENTATION_MODEL_PATH`, `CLIP_MODEL_PATH`, `DINO_MODEL_PATH`,
  `DOCUMENT_ADAPTER`, `DOCUMENT_MODEL_PATH`. A path set here enables nothing on its own (see ANALYSIS_MODULES.md).
- Validate the OpenAPI document with `pip install openapi-spec-validator` (development only).
