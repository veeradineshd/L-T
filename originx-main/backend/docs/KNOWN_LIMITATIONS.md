# Known limitations

## Detection and matching (not implemented in this version)
- No generator detector weights are bundled. Image and video AI detection are `partial`, and audio is `unavailable`.
  Verdicts are FLAG by default.
- Document AI-content analysis has no registered adapter. Documents are `partial` until one is validated and installed.
- PRNU camera attribution is never performed.
- Trained segmentation (`ml_segmentation`) is not implemented.
- CLIP and DINOv2 semantic similarity are not implemented.
- Identity matching is not implemented. Declared identities are not verified against media, and a consent record does not
  prove who appears in the media.
- Model-training memorization analysis is not implemented. Reference-work similarity is the only memorization check.
- OCR and logo-detection adapters are not implemented.
- Robustness transforms are image-only. Detector output stability needs a loaded detector.
- Accuracy, precision, recall and false-positive rates are not reported. They need labelled data.
- All thresholds are heuristic and not calibrated.
- Document text extraction supports PDF only.

## Biometric data
- Biometric templates are not computed or stored. Encryption at rest, retention schedules and deletion workflows for
  biometric data are not implemented in this code. These are operational controls that must be configured for any deployment.

## Policy and gate
- Sample policies (India, EU, US) are illustrative and are not legal advice.
- A regional file or stored policy that sets `mandatory_capabilities` replaces the defaults for that key. Include every
  entry you need.
- `require_ai_detection: false` removes only the AI-001 flag. The generator remains a mandatory module with its
  capability list, so MODULE-001 still applies. To remove that requirement, remove `generator_detection` from
  `mandatory_modules` and its entry from `mandatory_capabilities`. Both edits are needed; the validator rejects one without the other.
- In OPA **server** mode, the Rego checksum describes the local files. The server's own copy is not verified.
- Identity matching is not implemented. The registry now marks the matching capability not applicable only after a
  completed negative screen for an image (zero detected faces) or audio (zero detected voice-activity seconds), with no
  consent declarations. A detected/declared identity remains unresolved and produces FLAG. Video remains unresolved
  because this version does not analyse video audio tracks; zero detected faces alone is insufficient to exclude voice
  identity matching. These negative screens are heuristic and can miss content; they are not identity verification.

## Persistence and verification
- No database migration was added in V4. Policy reasons and old configurations are stored in the existing audit log
  details. Reviews, decisions and evidence use the existing tables.
- Postgres RLS integration tests need `TEST_DATABASE_URL` (a migrated Postgres database). They are skipped in this
  verification run, so RLS enforcement is not verified here.
- The v2 brief's database and RLS audit, worker heartbeat and cancellation hardening, and Windows and Docker review are
  not part of this revision.

## API documentation
- `openapi.json` now types the analysis results (`AnalysisResultsOut`, `ModuleResultOut`, `DecisionOut`). Policy and
  evidence bodies remain flexible JSON; `API_DOCUMENTATION.md` is the contract for those.
- Examples in `API_DOCUMENTATION.md` are recorded from the test suite and shortened for readability.
- A reviewer from another organisation receives the same 409 as for a nonexistent analysis. This is deliberate and
  documented in `API_PREAMBLE.md`.

## V5 limitations

- OPA server mode records policy source checks before and after evaluation, but does not verify the exact policy revision
  used by the evaluation. `rego_bundle_verified` remains false and `opa_version` is null in server mode. When
  `require_policy_integrity` is true, this produces a review finding and prevents GO.
- Policy weakening detection covers the settings the engine knows. Unknown settings are recorded as changes, not as
  weakenings, so a reviewer must read `other_changes`.
- No document AI model ships. The document capability is unavailable by default and the default policy FLAGs.
- The Postgres row-level-security test needs a migrated database and is not verified in this release.
- Audit immutability relies on database policies, not on application code alone.

## V6 open items (not implemented in this release)

- Parts B to G of the V6 brief are not implemented: the module-by-module reaudit (generator family, metadata
  contradiction, synthesis localisation, identity consent, memorization, adversarial robustness), the review and
  publication transition tests, database and Supabase RLS work, authentication and job-lifecycle work, Windows and Docker
  verification, and the full documentation refresh.
- Identity matching is not implemented. Conditional applicability prevents an image or audio item with no detected or
  declared identity candidate from being flagged solely for the missing matcher; a detected/declared identity remains
  unresolved. Video remains conservative because its audio track is not analysed. See CHANGES_v6.md and CHANGES_v6_1.md.
- OPA server mode cannot be verified as bound to a revision. Under the default `require_policy_integrity: true`, server-mode
  evaluations are FLAG. Use the CLI path, or record an authorised waiver.
- An organisation with an empty Rights Vault is FLAG for rights checks. Loading references is required for a rights
  check to complete.

## V6.1 corrections and verification boundary

- Malformed nested policy capability entries and malformed document adapter output-field lists are rejected without set-operation TypeErrors.
- OPA server source-before/source-after availability, match and stability diagnostics are carried into signed policy-integrity evidence. They remain diagnostic, not verification.
- Identity matching has narrow conditional applicability for completed negative image/audio screens; video remains conservative because its audio track is not analysed.
- V6.1 does not complete the outstanding Parts B-G audit. Supabase, PostgreSQL RLS, Windows, Docker and production deployment remain unverified. See `CHANGES_v6_1.md` and `TESTING.md`.
