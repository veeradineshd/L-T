# Architecture
```
React ──HTTPS──> FastAPI (api → services → repositories) ──> Supabase Postgres / Storage / Auth
                                      │ queued row in analysis_jobs
                                      └──> worker ──> 8 modules ──> OPA ──> verdict ──> evidence + graph
React <── Supabase Realtime (analysis_jobs, module_results)
```
- **Queue:** the `analysis_jobs` table. A worker claims a job with a conditional update, so several workers are safe.
  Failures retry up to `JOB_MAX_ATTEMPTS`; stale running jobs are re-queued. Cancellation is checked between modules.
  A heartbeat older than 15 minutes counts as stale; a single module running longer than that needs a higher limit.
- **Idempotency:** send an `Idempotency-Key` header with `POST /analysis`.
- **Tenancy:** every query is scoped by `organisation_id`; user requests also run as the `authenticated` role so
  RLS applies. The worker and registration use the service connection.
- **Verdict:** BLOCK if any policy blocks; else FLAG if any policy flags, a mandatory check is missing, a module
  failed, demo data is present or OPA is unavailable; else GO. Scores are never averaged.
- **Publishing gate:** `POST /provenance/{asset}/publish` allows GO, or FLAG approved by a reviewer. Never BLOCK.
- **Policies:** users change YAML parameters only. Rego lives in the repository.
- **Limits:** the rate limiter is in-memory (single API process); uploads are held in memory, so keep
  `MAX_UPLOAD_MB` modest. Provenance queries load one organisation's graph into NetworkX.
