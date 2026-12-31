# Frontend integration contract

The response shapes, status rules, publication rules and error codes are in `API_DOCUMENTATION.md` (generated, with a
contract preamble). This file explains how the React frontend should use them.

## Envelope and auth
- Base URL `/api/v1`. Headers: `Authorization: Bearer <access_token>`; optional `X-Organisation-Id`.
- Success: `{"success": true, "data": ..., "meta": {...}}`.
- Error: `{"success": false, "error": {"code", "message", "details", "request_id"}}`.
- Frontend environment: the API URL, and for Realtime the Supabase URL and **anon** key only.

## Flow
1. `POST /auth/login`; store tokens; renew with `POST /auth/refresh`.
2. `POST /assets/upload` (multipart `file`).
3. `POST /analysis` with `{"asset_id", "region", "declared": {...}}`.
4. Poll `GET /analysis/{id}/status`, or subscribe to `analysis_jobs` updates with supabase-js.
5. `GET /analysis/{id}/results`: `modules` keyed by name, and `decision`.
6. Review (reviewer role): `POST /reviews` with `{"analysis_id", "outcome": "approve"|"reject"|"request_changes", "comments"}`.
   Comments are at least 3 characters.
7. Publish (publisher or administrator role): `POST /provenance/{asset_id}/publish`.

## Verdicts and publication
- `decision.verdict` is the **automated** verdict. It never changes after a review.
- `decision.review_status` is `none`, `approved`, `rejected` or `changes_requested`.
- `decision.publication_authorized` is the only value to use for "can this be published". `publication_reason` says why.
- Show the automated verdict and the review status as separate labels. Example: "Automated: FLAG · Reviewer: approved ·
  Publication: authorised". Never show an approved FLAG as a clean GO.
- BLOCK: publication is never authorised, whatever the review. Show the triggers.
- Publish returns `409` with `error.details.reason` when the gate is closed. Show that reason.
- Never compute a verdict or an average of module scores in the UI.

## Module results
- Show each module's `status` with its own badge. `completed` is a pass only for the capabilities that were attempted.
- Show `coverage` as "N of M checks ran" when it is not null.
- List `capabilities_unavailable` by name, with the matching entry in `limitations`.
- `not_applicable` is neutral grey: not a pass and not a failure.
- `demo` must never look like a result. Show it with a warning and no score.
- Always render `limitations`. Put `model_name` and `model_version` in an expandable details area.
- Show `not_assessed` and `capability_gaps` on GO results too. A GO never hides gaps.

Module keys: `generator_detection`, `metadata_forensics`, `synthesis_localization`, `rights_radar`,
`identity_consent`, `memorization_probe`, `policy_compliance`, `adversarial_robustness`.

## Documents
- Documents now show AI-content analysis as unavailable until a validated model is installed. A document shown as
  `partial` has not been judged human-written. Show "AI-content check not available" rather than "human-written".

## Policy administration (administrator role only)
- `POST /policies` creates a policy, or a new version of an existing one. A new version requires `reason` (3 to 500 characters).
- Invalid policies return `422` with `error.code = "invalid_policy"`. Show each entry in `error.details`
  (`field`, `module`, `value`, `message`).
- Weakening a mandatory setting is recorded in the audit log. Show a confirmation step in the UI before submitting such a change.
- `POST /policies/{id}/evaluate` (dry run) returns the same result shape as an evaluation, plus `policy_config_checksum`.

## Evidence
- `GET /evidence/{analysis_id}` returns `bundle`, `digest` and `signature`. The bundle includes `policy_integrity` with both
  checksums and whether OPA ran. Show integrity as "signature verified" only when verification succeeds.

## Renamed or new capability names
- New: `document_ai_content_analysis`.
- From V3 (unchanged in V4): `image_ai_classifier`, `video_frame_ai_classifier`, `audio_ai_classifier`,
  `detector_output_stability`. If you match on capability names, use the exact strings from `capabilities_*`.
- Documents: `generator_detection` is `partial` rather than `not_applicable` (see above).

## Heatmaps and overlays
- Heatmaps are stored privately and referenced in `modules.synthesis_localization.artifacts`. There is no endpoint that serves them yet.
- Draw overlays from `findings[].data.regions` (fractions of width and height), `findings[].data.frames` (timestamps) or
  `findings[].data.segments` (audio start and end).
- Label overlays as signal anomalies. Do not describe them as manipulated regions.

## V5 fields for the frontend

- Automated verdict: `decision.verdict`. It never changes after a review.
- Review status and publication authorisation: `publication_state` from the results route and the publication route,
  which share one function. `publication_authorized` is false for every BLOCK.
- Policy integrity: `evidence.policy_integrity` with `rego_bundle_verified`, `local_rego_bundle_checksum`,
  `remote_rego_bundle_checksum` (null in CLI mode and when the server could not be verified), `opa_execution_mode`,
  `opa_version`, `policy_config_checksum`, `rego_bundle_note` and `integrity_complete`.
- Unresolved policy requirements: policy flag `MODULE-001` with `module`, `module_status`, `applicability` (`valid` or
  `invalid_or_missing`) and `unresolved_capabilities`.
- Policy weakening events: audit entries `policy.versioned` with `weakened`, `removed_modules`,
  `removed_capabilities`, `relaxed_settings`, `weakens_defaults` and `compared_against`.
- Document AI: `scores.document_ai_outcome` (`completed`, `failed`, `rejected_uncalibrated`) and `scores.calibrated`.
  A capability is completed only for `completed`.
- Capability completion: a module's `capabilities_completed` and `capabilities_unavailable` lists are unchanged. A
  capability is not satisfied for policy purposes unless it is attempted and completed.
