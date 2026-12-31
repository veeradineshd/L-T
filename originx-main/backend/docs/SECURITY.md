# Security
- The API validates configured Supabase JWT signatures and claims (expiry, audience and issuer); a live Supabase Auth
  project was not exercised in this build environment.
- Roles come from organisation membership records, not user-editable token metadata.
  administrator: all; analyst: upload, analyse, rights, consent; publisher: upload, publish; reviewer: review.
- RLS policies and database protections are defined in migrations. Their enforcement is not verified by SQLite; a
  migrated PostgreSQL test database and the dedicated RLS integration tests are required. Do not treat this statement
  as proof that every production table/policy has passed an RLS audit.
- Uploads: extension, MIME and magic bytes must agree; size and pixel limits; sanitised names; no overwrite.
- Private buckets; short-lived signed URLs.
- Evidence is signed with Ed25519. Set `EVIDENCE_SIGNING_KEY`, otherwise a temporary key is used that changes
  on restart. A valid signature shows integrity, not truth or legal admissibility.
- No biometric templates are computed or stored. Consent records are personal data: set a retention policy.
- Before production: add a shared rate limiter, malware scanning, TLS, secret rotation and an independent review.
  Media parsers (OpenCV, Pillow, ExifTool) handle untrusted files; keep them updated and isolate the worker.

## Policy and verdict integrity (V4)
- Policy capability names are checked against `app/modules/capability_registry.py`. Unknown modules, unknown
  capabilities, capabilities assigned to the wrong module, ineligible capabilities and empty lists are rejected
  with HTTP 422 (`invalid_policy`), naming each invalid entry. Stored policies are validated again before use.
- Only administrators can create or change a policy. A new version requires a reason. The audit entry records
  the previous and new configuration, both versions, both checksums, and any weakened mandatory setting.
- Every evaluation records a policy configuration checksum and a Rego bundle checksum. Both are stored in the
  signed evidence bundle (`policy_integrity`). If a checksum cannot be computed, the record says so.
- A review never rewrites the automated verdict. The publication decision is derived from the automated verdict
  and the latest review, by one function used by both the results and the publish routes.
- BLOCK is never publishable. A FLAG is publishable only after a reviewer approves. Publication requires the
  publisher or administrator role.

## V5 security corrections

- Missing, empty, inconsistent or unregistered applicability facts never satisfy a mandatory check. See CHANGES_v5.md.
- A policy change that weakens any mandatory requirement needs a reason and an administrator, and is recorded with
  both effective configurations.
- A policy integrity claim requires verification: the CLI snapshot must be unchanged after evaluation. In server mode,
  source-list comparisons before and after evaluation are diagnostic only; they do not bind a result to a policy revision,
  so server-mode integrity remains unverified and is a review finding when required by policy.
- Document AI output is validated before it can complete a check, and an uncalibrated result never completes one.
- A reviewer can never publish a BLOCK. A review adds a record and does not change the automated verdict.

## V6 security corrections (Part A)

- A comparison capability completes only after the comparison ran. An empty vault is never a clean rights check.
- A whole-module requirement requires every mandatory-eligible applicable capability to be satisfied, not just a
  completed module status. An empty named list never passes.
- Malformed policy values are rejected with structured 422 errors and are never coerced, dropped or persisted.
- OPA server-mode bundles are never reported as verified. An unverified bundle produces a review finding, so it cannot be GO.
- A document AI adapter must present a validation report whose checksum matches, and calibrated output is required to
  complete the capability.

## V6.1 defensive validation and applicability

- Nested, non-string capability values are checked before duplicate detection. Malformed policy input returns validation errors instead of raising an unhandled `TypeError`.
- Document adapter output field declarations must be lists of non-empty strings before required-field membership checks.
- Identity matching is considered not applicable only after a completed negative screen for images or audio with no declared identities. Video is not excluded because its audio track is not analysed. These rules are conservative applicability conditions, not proof that a media file contains no person or voice.
- OPA server source diagnostics are included in the signed evidence but are not represented as a verified policy revision.
