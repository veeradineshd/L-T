# Testing OriginX backend

## Local setup

1. Create and activate a Python virtual environment.
2. Install dependencies from `requirements.txt`.
3. Install the OPA CLI version supported by your deployment and place it on `PATH`. The server-mode regression fixture also launches a local OPA server binary; setting `OPA_URL` alone does not replace that test dependency.
4. Configure test-only environment variables. The test suite uses SQLite and local object storage by default.
5. Run `pytest -q`.

The PostgreSQL RLS integration test is conditional on `TEST_DATABASE_URL` pointing to a throwaway, migrated PostgreSQL database. A plain database also needs the `authenticated` role and an `auth.uid()` function. Never point tests at production data.

## V6 baseline and V6.1 status

The V6 build report supplied with the archive reports 389 passed and 1 skipped from a cleanly extracted V6 archive. The skipped test is the PostgreSQL RLS integration test. Those totals are the builder's report, not an independent result from this environment.

V6.1 adds regression coverage for malformed nested policy capability values, malformed document adapter output-field declarations, conditional identity-matching applicability, and preservation of OPA server source diagnostics in signed evidence. A focused set of 19 tests passed in this environment using temporary import-only stand-ins for `imagehash` and FAISS; those tests do not execute either algorithm. The full suite could not be collected with real dependencies because `imagehash` and `faiss-cpu` are absent and network access is unavailable to install them. OPA is also not installed here. Run the complete suite after installing all requirements and OPA; report passed, failed, skipped and unrun tests separately.

## Required release checks

- `python -m compileall -q app tests`
- `pytest -q`
- `opa check` on every Rego file
- OPA CLI and server-mode policy regression tests
- PostgreSQL RLS tests with `TEST_DATABASE_URL`
- Supabase Auth and Storage integration tests in a non-production project
- Docker build and clean-container startup
- Windows setup and startup verification
- Re-extract the final ZIP and rerun the tests against the extracted copy

## Known unverified integrations

Supabase Auth/Storage/Realtime, PostgreSQL RLS in a real PostgreSQL instance, Windows, Docker and production-like deployment were not verified as part of the V6.1 source changes. A test-only SQLite run is not evidence that PostgreSQL RLS works.
