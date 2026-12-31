# ORIGINX backend

Pre-publication content compliance gate (project: Provenance-Graph). FastAPI + Supabase.
Verdicts: **GO**, **FLAG**, **BLOCK**. Findings are indicators, not proof.

## What works and what needs more
| Area | State |
|---|---|
| Upload validation, hashing, metadata, rights matching, consent checks, policies, provenance, signed evidence | Implemented in code; full production integration and external database verification remain outstanding |
| AI-generation likelihood / generator family | **Unavailable** until you supply validated TorchScript weights (`GENERATOR_MODEL_PATH`); adapter untested |
| Face/voice identity matching | **Not implemented**; uses identities declared by the uploader |
| PRNU camera attribution | Interface only |
| Localization | Compression/signal anomaly maps, not synthesis detection |
| Similarity | Perceptual hashes and simple descriptors, not semantic embeddings |
| Video audio tracks | Not analysed |
| Integrations | Configuration storage only |

**GO means the configured checks passed. It does not mean the content is not AI-generated.**

## Quick start (Windows, VS Code)
See [docs/SETUP_WINDOWS.md](docs/SETUP_WINDOWS.md) and [docs/SUPABASE_SETUP.md](docs/SUPABASE_SETUP.md). Windows and Docker startup were not verified for V6.1; follow the instructions in a test environment before relying on them.

## Release status
V6.1 is a targeted hardening update, not a production-ready publication gate. The full eight-module, PostgreSQL RLS/Supabase, authentication, worker-reliability, Windows and Docker acceptance work remains outstanding. See [V6.1 verification report](docs/V6_1_VERIFICATION_REPORT.md) and [known limitations](docs/KNOWN_LIMITATIONS.md).

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env      # then fill in your values
alembic upgrade head
uvicorn app.main:app --reload                 # terminal 1
python -m app.workers.analysis_worker         # terminal 2
```
API docs: http://localhost:8000/docs
