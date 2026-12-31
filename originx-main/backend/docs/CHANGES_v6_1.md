# OriginX backend V6.1: targeted hardening

V6.1 is a targeted correction release based on the supplied V6 archive. It is not the full release candidate described by the broader V6 brief; Parts B-G remain open unless separately verified and implemented.

## Corrected defects

1. **Policy validator malformed nested capability values.** Duplicate detection now runs only on entries already confirmed to be strings. A nested list/dictionary value produces a structured validation error instead of `TypeError: unhashable type`.
2. **Document adapter malformed output schema.** `output_spec.fields` must first be a list of non-empty strings. Membership checks are only run after that validation. The validation-report file read also converts filesystem errors into a registration error.
3. **OPA server diagnostics in evidence.** The policy module now carries source-before/source-after checksums, availability, local-source matches and stability into `scores`; the evidence summary copies those values into the signed `policy_integrity` object. They remain diagnostics and never turn server mode into verified mode.
4. **Conditional identity-matching applicability.** A completed negative image screen (zero detected faces) or audio screen (zero detected voice-activity seconds), with no declared identity, may make matching not applicable. A candidate, declaration, failed/incomplete detector or unknown result keeps matching applicable. Video remains conservative because audio tracks are not analysed. Applicability, `applicable` and `mandatory_eligible` are derived from the same registry state.
5. **Documentation.** API evidence fields, server-mode limitations, identity applicability, test status and release limitations were reconciled across the main security, API and limitation documents.

## Tests added

- Malformed nested policy capability values return validation errors.
- Malformed adapter output field lists return errors without crashing.
- Completed negative image and audio screens make identity matching conditionally not applicable.
- A detected or declared identity keeps identity matching mandatory and unresolved when the matcher is absent.
- A video with no detected face is not treated as identity-free while its audio track is unanalyzed.
- OPA source diagnostics survive into the evidence integrity summary.

## Verification status

- `python -m compileall -q app tests`: passed in the build environment.
- Full pytest suite: not run in this environment. The Python environment is missing `imagehash` and `faiss-cpu`; external package installation is unavailable.
- OPA CLI / server checks: not run here; OPA is not installed.
- Supabase, PostgreSQL RLS, Windows and Docker: not verified.
- Archive integrity and a fresh extraction are checked during packaging. These checks do not substitute for the missing runtime tests.

Do not treat V6.1 as production-ready. Complete the outstanding full module, database, authentication, worker, deployment and integration audits before production use.
