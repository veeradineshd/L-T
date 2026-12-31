# API documentation

Generated from OpenAPI and the test run. Long values are shortened.
Full schemas: `/docs` and `docs/openapi.json`.

## Analysis results: the module, verdict and publication contract

`GET /api/v1/analysis/{id}/results` returns `data` with `analysis_id`, `status`, `modules` and `decision`.
`modules` is keyed by module name. The response is typed (`AnalysisResultsOut`, `ModuleResultOut`,
`DecisionOut` in `openapi.json`). Unknown fields are allowed so that existing clients keep working.

### Module result object

| Field | Type | Meaning |
|---|---|---|
| `module` | string | Module key, e.g. `metadata_forensics`. |
| `status` | enum | `completed`, `partial`, `unavailable`, `failed`, `not_applicable`, `demo`. |
| `findings` | array | Each has `code`, `message`, `severity` (`info`, `review`, `high`) and `data`. |
| `scores` | object | Module measurements. Scores are never the verdict. |
| `limitations` | array of string | What this result does not establish. Always show these. |
| `model_name` / `model_version` | string or null / string | Algorithm, model or policy run used. |
| `capabilities_attempted` | array | Every capability the module expected to run for this media type. |
| `capabilities_completed` | array | Capabilities that actually ran successfully. |
| `capabilities_unavailable` | array | Attempted capabilities that could not run. Always disclose these. |
| `coverage` | number or null | completed ÷ attempted, from 0 to 1. `null` when nothing was attempted. |
| `artifacts` | array | Stored outputs, such as heatmaps. There is no download endpoint yet. |

Capability names come from the central registry. Use the exact strings in `capabilities_*`.

### Status rules
- `completed`: every attempted capability ran. Coverage is 1.
- `partial`: some capabilities ran and at least one attempted capability did not. Never display as a pass.
- `unavailable`: nothing the module is for could run.
- `failed`: execution raised an error, or its configuration was invalid. Re-run or correct the policy.
- `not_applicable`: no capability of this module applies to this media type. Neutral, not a pass or a failure.
- `demo`: demonstration output only. Never display as a forensic result.

### Decision object

| Field | Meaning |
|---|---|
| `verdict` | The **automated** verdict: `GO`, `FLAG` or `BLOCK`. Reviews never change it. |
| `automated_verdict` | Same value as `verdict`, provided explicitly for clarity. |
| `review_status` | `none`, `approved`, `rejected` or `changes_requested`. Reflects the latest review. |
| `publication_authorized` | `true` only when publication is permitted (see below). |
| `publication_reason` | Short human-readable reason for `publication_authorized`. |
| `risk_level` | `low` (GO), `medium` (FLAG), `high` (BLOCK). |
| `triggers` | Each has `policy_id`, `effect` (`block` or `flag`), `message` and `action`. |
| `policy_ids` | Sorted trigger ids, e.g. `AI-001`, `MODULE-001`, `SYSTEM-POLICY`. |
| `explanations`, `required_actions` | Text to show to the user. |
| `module_status` | Module name to status. |
| `not_assessed` | Modules that are unavailable, partial, failed, demo or missing. Show these even on GO. |
| `capability_gaps` | Module name to its unavailable capabilities. |
| `missing_modules` | Expected modules with no output. Non-empty always produces FLAG. |

### Publication rules
- BLOCK: never publishable, whatever the review says.
- Latest review `reject` or `request_changes`: not publishable, whatever the verdict.
- GO: publishable.
- FLAG: publishable only when the latest review is `approve`.

### Error responses (V4)
- `422 invalid_policy`: a policy references an unknown module or capability, a capability on the wrong module, an
  ineligible capability, an empty list, or a requirement that would have no effect. `error.details` is a list of
  objects with `field`, `module`, `value` and `message`.
- `422` with `error.message` "A reason is required to change an existing policy": a new version needs `reason`.
- `403 forbidden`: the role does not permit the action. Only administrators create policies; only publishers and
  administrators publish; only reviewers and administrators review.
- `409 conflict` on publish: the gate is closed. `error.details` holds `verdict`, `review` and `reason`.
- `409 conflict` on review: the analysis has no decision in your organisation. This is returned to users outside the
  owning organisation, so the existence of another organisation's analysis is not revealed by a different status.
- `404 not_found`: the analysis, evidence or asset is not in your organisation.

### Policy evidence
`policy_compliance.scores` records: `opa_executed`, `opa_mode` (`cli` or `server`), `opa_version`,
`policy_id`, `policy_version`, `policy_checksum` and `policy_config_checksum` (the same value), `rego_bundle_checksum`,
`rego_bundle_scope`, `rego_bundle_verified_on_server`, `remote_sources_before`, `remote_sources_after`,
`remote_sources_before_available`, `remote_sources_after_available`, `remote_sources_before_match`,
`remote_sources_after_match`, `remote_sources_stable`, `evaluated_at` and `policy_integrity_complete`.
The signed evidence bundle carries these fields under `policy_integrity`.

### Checksum procedure (documented in `app/utils/policy_integrity.py`)
- Configuration checksum: SHA-256 of canonical JSON (sorted keys, compact separators, UTF-8, `null` kept as `null`).
- Rego bundle checksum: for every `*.rego` file under `india`, `eu`, `us` and `organisation`, in that order and by file
  name, record its relative path and SHA-256. The checksum is the SHA-256 of canonical JSON of that list.
- In OPA server mode the source list is inspected before and after evaluation. These values are diagnostic only; they do
  not bind the evaluation to a server-issued revision. `rego_bundle_verified` and `rego_bundle_verified_on_server` stay
  `false`, and `remote_sources_stable` is not a verification claim. When `require_policy_integrity` is true, the result
  contains `POLICY-INT-001` and cannot produce GO.

### Notes on `openapi.json` and this document
- Routes and envelopes are described in `openapi.json`, including the typed results schema.
- Examples below are recorded from the test suite. Dictionaries show up to 40 keys, lists up to 5 items, and strings
  up to 160 characters. Shortened values are marked `…`.
- V4 renames and additions are listed in `CHANGES_v4.md`.

## GET /api/v1/health

Response:
```json
{"success": true, "data": {"status": "ok"}}
```

## GET /api/v1/health/ready

Response:
```json
{"success": true, "data": {"database": true, "opa": true, "exiftool": false, "ai_detector": "unavailable"}}
```

## POST /api/v1/auth/register

Request (application/json):
```json
{"email": "b555fe1c76f74b7b881a507e4a43dd4a@example.com", "password": "long-password", "organisation_name": "Org"}
```
Response:
```json
{"success": true, "data": {"user_id": "fdebfc02-dc12-46e6-88e6-56e65a900b50", "organisation_id": "e781ebe9-2906-4c6f-bacd-969ae9e1e2f3", "session": {"access_token": "a", "token_type": "bearer", "refresh_token": "r", "expires_in": 3600}}}
```

## POST /api/v1/auth/login

Request (application/json):
```json
{"email": "b555fe1c76f74b7b881a507e4a43dd4a@example.com", "password": "long-password"}
```
Response:
```json
{"success": true, "data": {"access_token": "a", "token_type": "bearer", "refresh_token": "r", "expires_in": 3600}}
```

## POST /api/v1/auth/refresh

Request (application/json):
```json
{"refresh_token": "string"}
```
Response: no recorded example; see `/docs` for this route's schema or file type.

## POST /api/v1/auth/logout
Revokes refresh tokens. The current access token stays valid until it expires.
Response: no recorded example; see `/docs` for this route's schema or file type.

## POST /api/v1/auth/recover

Request (application/json):
```json
{"email": "b555fe1c76f74b7b881a507e4a43dd4a@example.com"}
```
Response:
```json
{"success": true, "data": {"message": "If the account exists, a recovery email has been sent"}}
```

## GET /api/v1/auth/me

Response:
```json
{"success": true, "data": {"user_id": "bd66b25d-4ad1-46dd-96e6-03552b767d65", "email": null, "full_name": "", "memberships": [{"organisation_id": "6c92d9f1-85c4-4112-b009-da1fb92faf02", "role": "administrator"}]}}
```

## GET /api/v1/users

Response:
```json
{"success": true, "data": [{"id": "8e5f8138-5945-42e3-8a8e-429c8c5b7922", "user_id": "e4d78fba-4770-480e-a61d-d8b3ed661ef1", "role": "administrator"}]}
```

## POST /api/v1/users

Request (application/json):
```json
{"email": "1cfebf33-835b-4e43-95e3-020bb08dc1d2@example.com", "role": "analyst"}
```
Response:
```json
{"success": true, "data": {"id": "4fd5d01d-956d-447b-8571-96d3726c4ab8", "user_id": "1cfebf33-835b-4e43-95e3-020bb08dc1d2", "role": "analyst"}}
```

## PUT /api/v1/users/{member_id}

Request (application/json):
```json
{"role": "reviewer"}
```
Response:
```json
{"success": true, "data": {"id": "4fd5d01d-956d-447b-8571-96d3726c4ab8", "user_id": "1cfebf33-835b-4e43-95e3-020bb08dc1d2", "role": "reviewer"}}
```

## DELETE /api/v1/users/{member_id}

Response:
```json
{"success": true, "data": {"removed": true}}
```

## POST /api/v1/assets/upload

Request (multipart/form-data):
```json
{"file": "string", "parent_asset_id": "string"}
```
Response:
```json
{"success": true, "data": {"id": "3c455db1-9818-4e37-97ec-a4d465dca138", "created_at": "2026-12-31T09:58:23.793819Z", "filename": "a.png", "mime": "image/png", "kind": "image", "size": 2166, "sha256": "0ffbad4bf4436ae24950325e995cb44412caba2ad82802bc3528cabe3cc0a11f", "meta": {"exiftool_available": false, "exif": {}, "info": {}, "width": 384, "height": 384}, "parent_asset_id": null}, "meta": null}
```

## GET /api/v1/assets

Query: kind, q, page, page_size
Response:
```json
{"success": true, "data": [], "meta": {"page": 1, "page_size": 20, "total": 0}}
```

## GET /api/v1/assets/{asset_id}

Response:
```json
{"success": true, "data": {"id": "3c455db1-9818-4e37-97ec-a4d465dca138", "created_at": "2026-12-31T09:58:23.793819", "filename": "a.png", "mime": "image/png", "kind": "image", "size": 2166, "sha256": "0ffbad4bf4436ae24950325e995cb44412caba2ad82802bc3528cabe3cc0a11f", "meta": {"exiftool_available": false, "exif": {}, "info": {}, "width": 384, "height": 384}, "parent_asset_id": null}, "meta": null}
```

## DELETE /api/v1/assets/{asset_id}
Soft delete: the original and its evidence are preserved.
Response:
```json
{"success": true, "data": {"deleted": true}}
```

## GET /api/v1/assets/{asset_id}/download-url

Response:
```json
{"success": true, "data": {"url": null, "expires_in": null, "fallback": "/api/v1/assets/3c455db1-9818-4e37-97ec-a4d465dca138/content"}}
```

## GET /api/v1/assets/{asset_id}/content

Response: no recorded example; see `/docs` for this route's schema or file type.

## POST /api/v1/analysis

Request (application/json):
```json
{"asset_id": "3c455db1-9818-4e37-97ec-a4d465dca138", "declared": {}}
```
Response:
```json
{"success": true, "data": {"id": "100ce38d-2e0d-4dca-af24-24f85db1d5b9", "created_at": "2026-12-31T09:58:23.804904Z", "asset_id": "3c455db1-9818-4e37-97ec-a4d465dca138", "status": "queued", "progress": 0, "attempts": 0, "region": "india", "error": null, "finished_at": null}, "meta": null}
```

## GET /api/v1/analysis

Query: status, asset_id, page, page_size
Response:
```json
{"success": true, "data": [{"id": "100ce38d-2e0d-4dca-af24-24f85db1d5b9", "created_at": "2026-12-31T09:58:23.804904", "asset_id": "3c455db1-9818-4e37-97ec-a4d465dca138", "status": "completed", "progress": 100, "attempts": 1, "region": "india", "error": null, "finished_at": "2026-12-31T09:58:24.126742"}], "meta": {"page": 1, "page_size": 20, "total": 1}}
```

## GET /api/v1/analysis/{analysis_id}

Response:
```json
{"success": true, "data": {"id": "100ce38d-2e0d-4dca-af24-24f85db1d5b9", "created_at": "2026-12-31T09:58:23.804904", "asset_id": "3c455db1-9818-4e37-97ec-a4d465dca138", "status": "completed", "progress": 100, "attempts": 1, "region": "india", "error": null, "finished_at": "2026-12-31T09:58:24.126742"}, "meta": null}
```

## GET /api/v1/analysis/{analysis_id}/status

Response:
```json
{"success": true, "data": {"id": "ae4b307d-2721-40d8-8514-da46a193c5c9", "status": "completed", "progress": 100, "modules": {"generator_detection": "partial", "metadata_forensics": "partial", "synthesis_localization": "partial", "rights_radar": "unavailable", "identity_consent": "completed", "memorization_probe": "unavailable", "adversarial_robustness": "partial", "policy_compliance": "completed"}, "error": null}}
```

## GET /api/v1/analysis/{analysis_id}/results
Module results and the decision. The decision carries the automated verdict, the latest review status and
whether publication is authorised. The automated verdict is never changed by a review.
Response:
```json
{"success": true, "data": {"analysis_id": "ae4b307d-2721-40d8-8514-da46a193c5c9", "status": "completed", "modules": {"generator_detection": {"module": "generator_detection", "status": "partial", "findings": [], "scores": {"high_frequency_energy_ratio": 0.0219, "ai_likelihood": null}, "limitations": ["Forensic observations are indicators, not proof of origin.", "No validated detector weights are configured; AI generation was not assessed for this media type."], "model_name": null, "model_version": "rules-1.0", "capabilities_attempted": ["image_ai_classifier", "metadata_tags", "spectral_analysis"], "capabilities_completed": ["metadata_tags", "spectral_analysis"], "capabilities_unavailable": ["image_ai_classifier"], "coverage": 0.6667, "artifacts": []}, "metadata_forensics": {"module": "metadata_forensics", "status": "partial", "findings": [{"code": "NO_EXIF", "message": "No EXIF present. This is common and is not evidence of manipulation", "severity": "info", "data": "\u2026"}], "scores": {"contradictions": 0, "camera": {}}, "limitations": ["Metadata can be removed or forged. Metadata checks alone do not prove manipulation.", "No parseable capture or modification timestamps were present.", "PRNU camera attribution not performed: no reference fingerprint or validated method is installed."], "model_name": "rule-based metadata checks", "model_version": "rules-1.0", "capabilities_attempted": ["content_consistency_checks", "exif_checks", "prnu_camera_attribution", "timestamp_checks"], "capabilities_completed": ["content_consistency_checks", "exif_checks", "timestamp_checks"], "capabilities_unavailable": ["prnu_camera_attribution"], "coverage": 0.75, "artifacts": []}, "synthesis_localization": {"module": "synthesis_localization", "status": "partial", "findings": [], "scores": {}, "limitations": ["Highlighted areas are statistical anomalies. Ordinary edits, text and compression also cause them.", "These signal methods do not establish synthesis or manipulation.", "Trained segmentation (U-Net, DeepLabV3+, SegFormer) is not available: no validated model adapter is installed."], "model_name": "ELA / frame-difference / spectral-flatness heuristics", "model_version": "signal-1.0", "capabilities_attempted": ["ela_signal_analysis", "ml_segmentation"], "capabilities_completed": ["ela_signal_analysis"], "capabilities_unavailable": ["ml_segmentation"], "coverage": 0.5, "artifacts": [{"type": "ela_heatmap", "mime": "image/png", "path": "d23aaefe-fb0d-4e96-95d9-b1406ed830d9/ae4b307d-2721-40d8-8514-da46a193c5c9/1-ela.png"}]}, "rights_radar": {"module": "rights_radar", "status": "unavailable", "findings": [], "scores": {"rights_vault_state": "no_references", "references_total": 0, "references_compared": 0, "references_invalid": 0, "references_failed": 0, "comparisons_completed": 0, "comparisons_failed": 0, "methods_executed": [], "methods_failed": [], "matches_strong": 0, "matches_possible": 0, "reference_outcomes": [], "max_similarity": 0.0}, "limitations": ["Similarity does not establish legal infringement. Style and composition scores are coarse.", "CLIP semantic similarity not performed: no validated CLIP adapter or model is installed.", "DINOv2 semantic similarity not performed: no validated DINOv2 adapter or model is installed.", "The Rights Vault is empty: no reference was compared."], "model_name": "SHA-256 / pHash / ORB / MFCC fingerprints", "model_version": "fingerprint-1.0", "capabilities_attempted": ["exact_hash", "orb_matching", "perceptual_hash", "semantic_embedding_clip", "semantic_embedding_dinov2"], "capabilities_completed": [], "capabilities_unavailable": ["exact_hash", "orb_matching", "perceptual_hash", "semantic_embedding_clip", "semantic_embedding_dinov2"], "coverage": 0.0, "artifacts": []}, "identity_consent": {"module": "identity_consent", "status": "completed", "findings": [], "scores": {"faces_detected": 0, "voice_activity_seconds": 0.0, "consents": [], "undeclared_identities": 0}, "limitations": ["No biometric identity matching is performed; identities come from uploader declarations.", "Face detection misses profiles and small or covered faces.", "Face detection is a Haar cascade: it misses profiles and small or covered faces."], "model_name": null, "model_version": "rules-1.0", "capabilities_attempted": ["consent_validation", "face_detection"], "capabilities_completed": ["consent_validation", "face_detection"], "capabilities_unavailable": [], "coverage": 1.0, "artifacts": []}, "memorization_probe": {"module": "memorization_probe", "status": "unavailable", "findings": [], "scores": {"near_copy_candidates": 0, "reference_similarity_checked": false, "training_membership_evidence": false}, "limitations": ["Only the organisation's reference assets are searched.", "A near copy does not show that a work was in any model's training data.", "No model under test was supplied, so memorization in a model was not analysed.", "Model-training memorization analysis not performed: no model under test or training-data access.", "Reference similarity was not checked (Rights Vault state: no_references)."], "model_name": "reference-work similarity (rights_radar results)", "model_version": "reference-1.0", "capabilities_attempted": ["model_training_memorization_analysis", "reference_similarity_check"], "capabilities_completed": [], "capabilities_unavailable": ["model_training_memorization_analysis", "reference_similarity_check"], "coverage": 0.0, "artifacts": []}, "adversarial_robustness": {"module": "adversarial_robustness", "status": "partial", "findings": [{"code": "ROBUSTNESS_WEAKNESS", "message": "Fingerprint or detector output is unstable under some transformations", "severity": "info", "data": "\u2026"}], "scores": {"comparisons": ["\u2026", "\u2026", "\u2026", "\u2026", "\u2026"], "false_positive_rate": null, "false_negative_rate": null, "robustness": 0.9375, "fingerprint_robustness": 0.9375, "detector_output_stability": null}, "limitations": ["Measures stability on this one file. It is not an accuracy or robustness guarantee.", "False positive and negative rates need a labelled dataset and are not reported per upload.", "Detector output stability not measured: no AI detector is loaded, so its predictions were not tested under transforms."], "model_name": "pHash fingerprint stability", "model_version": "robustness-1.0", "capabilities_attempted": ["detector_output_stability", "fingerprint_stability"], "capabilities_completed": ["fingerprint_stability"], "capabilities_unavailable": ["detector_output_stability"], "coverage": 0.5, "artifacts": []}, "policy_compliance": {"module": "policy_compliance", "status": "completed", "findings": [{"code": "AI-001", "message": "AI generation could not be assessed for this media type", "severity": "review", "data": "\u2026"}, {"code": "MODULE-001", "message": "Mandatory check did not complete: generator_detection", "severity": "review", "data": "\u2026"}, {"code": "MODULE-001", "message": "Mandatory check did not complete: identity_consent", "severity": "review", "data": "\u2026"}, {"code": "MODULE-001", "message": "Mandatory check did not complete: rights_radar", "severity": "review", "data": "\u2026"}], "scores": {"blocks": 0, "flags": 4, "opa_executed": true, "opa_mode": "cli", "opa_version": "1.23.3", "region": "india", "policy_version": "built-in", "policy_id": null, "evaluated_at": "2026-12-31T09:58:24.428766+00:00", "policy_config_checksum": "53c6ec251e7ffbdada6e4736c520331b58bb0ff3315386d4b79066612055d0b9", "policy_checksum": "53c6ec251e7ffbdada6e4736c520331b58bb0ff3315386d4b79066612055d0b9", "rego_bundle_scope": ["india", "eu", "us", "organisation"], "local_rego_bundle_checksum": "2a420f85229a07972210c26667ee380fd0d78452623b54360a43951965593f5c", "rego_bundle_checksum": "2a420f85229a07972210c26667ee380fd0d78452623b54360a43951965593f5c", "remote_rego_bundle_checksum": null, "rego_bundle_verified": true, "rego_bundle_verified_on_server": false, "rego_bundle_note": "OPA executed the snapshot of the local Rego files, unchanged", "policy_integrity_complete": true}, "limitations": ["Sample policies are illustrative and are not legal advice."], "model_name": "Open Policy Agent (Rego)", "model_version": "cli:1.23.3", "capabilities_attempted": ["config_load", "config_validation", "opa_evaluation"], "capabilities_completed": ["config_load", "config_validation", "opa_evaluation"], "capabilities_unavailable": [], "coverage": 1.0, "artifacts": [{"type": "policy_input", "data": "\u2026"}]}}, "decision": {"id": "98f0f7e7-a857-487b-8017-7eafeab5a62b", "verdict": "FLAG", "automated_verdict": "FLAG", "review_status": "none", "publication_authorized": false, "publication_reason": "FLAG needs reviewer approval", "risk_level": "medium", "triggers": [{"policy_id": "AI-001", "effect": "flag", "message": "AI generation could not be assessed for this media type", "action": "Review the origin manually"}, {"policy_id": "MODULE-001", "effect": "flag", "message": "Mandatory check did not complete: generator_detection", "action": "Re-run or check manually"}, {"policy_id": "MODULE-001", "effect": "flag", "message": "Mandatory check did not complete: identity_consent", "action": "Re-run or check manually"}, {"policy_id": "MODULE-001", "effect": "flag", "message": "Mandatory check did not complete: rights_radar", "action": "Re-run or check manually"}], "policy_ids": ["AI-001", "MODULE-001"], "explanations": ["AI-001: AI generation could not be assessed for this media type", "MODULE-001: Mandatory check did not complete: generator_detection", "MODULE-001: Mandatory check did not complete: identity_consent", "MODULE-001: Mandatory check did not complete: rights_radar"], "required_actions": ["Re-run or check manually", "Review the origin manually"], "module_status": {"generator_detection": "partial", "metadata_forensics": "partial", "synthesis_localization": "partial", "rights_radar": "unavailable", "identity_consent": "completed", "memorization_probe": "unavailable", "adversarial_robustness": "partial", "policy_compliance": "completed"}, "not_assessed": ["adversarial_robustness", "generator_detection", "memorization_probe", "metadata_forensics", "rights_radar"], "capability_gaps": {"generator_detection": ["image_ai_classifier"], "metadata_forensics": ["prnu_camera_attribution"], "synthesis_localization": ["ml_segmentation"], "rights_radar": ["exact_hash", "orb_matching", "perceptual_hash", "semantic_embedding_clip", "semantic_embedding_dinov2"], "memorization_probe": ["model_training_memorization_analysis", "reference_similarity_check"], "adversarial_robustness": ["detector_output_stability"]}, "missing_modules": [], "latest_review_id": null}}, "meta": null}
```

## POST /api/v1/analysis/{analysis_id}/cancel

Response:
```json
{"success": true, "data": {"id": "158fca42-1768-4716-b60b-66bf39a584dd", "created_at": "2026-12-31T09:58:26.456614", "asset_id": "089ee0cb-3c83-4ce8-a41a-a5dda73d6896", "status": "cancelled", "progress": 0, "attempts": 0, "region": "india", "error": null, "finished_at": "2026-12-31T09:58:26.468703Z"}, "meta": null}
```

## GET /api/v1/provenance/{asset_id}

Query: relation, depth
Response:
```json
{"success": true, "data": {"nodes": [{"id": "c483a5b5-47a2-499e-b8b0-4a5bd4b16001", "type": "default", "position": {"x": 0, "y": 0}, "data": {"label": "a.png", "nodeType": "original_asset", "refKey": "3195ea42-0749-4342-ba77-6cbafd39e1cb", "sha256": "65585c5946948a21b3ed77c4899c73ce41e1c49dfa11b15798a1ac0308405338"}}, {"id": "adfa8597-5825-46ab-9a42-6d69073ed8be", "type": "default", "position": {"x": 260, "y": 0}, "data": {"label": "Studio A", "nodeType": "creator", "refKey": "Studio A", "source": "declared by uploader"}}, {"id": "2f0d3b26-a362-4f9f-b789-70b21792ced7", "type": "default", "position": {"x": 260, "y": 130}, "data": {"label": "Evidence record", "nodeType": "evidence", "refKey": "7d5de231-1b1f-40ed-b413-4ead44b77f40"}}, {"id": "b6a9dd62-3348-42f6-a4f6-20494e5ab2a7", "type": "default", "position": {"x": 260, "y": 260}, "data": {"label": "FLAG", "nodeType": "compliance_decision", "refKey": "98f0f7e7-a857-487b-8017-7eafeab5a62b"}}], "edges": [{"id": "364abc4c-f450-4f8d-be42-a645f0d84fc5", "source": "c483a5b5-47a2-499e-b8b0-4a5bd4b16001", "target": "adfa8597-5825-46ab-9a42-6d69073ed8be", "label": "CREATED_BY", "data": {"relation": "CREATED_BY", "created_at": "2026-12-31T09:58:24.434844", "analysis_id": "ae4b307d-2721-40d8-8514-da46a193c5c9"}}, {"id": "e790b8b5-3769-4729-b1bf-3877622e63a2", "source": "c483a5b5-47a2-499e-b8b0-4a5bd4b16001", "target": "2f0d3b26-a362-4f9f-b789-70b21792ced7", "label": "VERIFIED_BY", "data": {"relation": "VERIFIED_BY", "created_at": "2026-12-31T09:58:24.435995", "analysis_id": "ae4b307d-2721-40d8-8514-da46a193c5c9"}}, {"id": "aed10e66-5a2f-49ac-8874-2a4a23f981db", "source": "c483a5b5-47a2-499e-b8b0-4a5bd4b16001", "target": "b6a9dd62-3348-42f6-a4f6-20494e5ab2a7", "label": "VERIFIED_BY", "data": {"relation": "VERIFIED_BY", "created_at": "2026-12-31T09:58:24.437001", "analysis_id": "ae4b307d-2721-40d8-8514-da46a193c5c9"}}]}, "meta": null}
```

## GET /api/v1/provenance/{asset_id}/lineage

Response:
```json
{"success": true, "data": {"ancestors": [], "descendants": []}, "meta": null}
```

## GET /api/v1/provenance/{asset_id}/history

Response:
```json
{"success": true, "data": [{"source": "fdfd90ad-f03e-4171-a860-6b6c628b01c1", "target": "6769cc49-8338-45b7-8c42-1c044aae7a07", "relation": "VERIFIED_BY", "created_at": "2026-12-31T09:58:24.124990", "analysis_id": "100ce38d-2e0d-4dca-af24-24f85db1d5b9"}, {"source": "fdfd90ad-f03e-4171-a860-6b6c628b01c1", "target": "0c84aae1-bc74-41ca-92be-75d9a679a0af", "relation": "VERIFIED_BY", "created_at": "2026-12-31T09:58:24.126259", "analysis_id": "100ce38d-2e0d-4dca-af24-24f85db1d5b9"}]}
```

## GET /api/v1/provenance/{asset_id}/export

Response:
```json
{"success": true, "data": {"asset_id": "3195ea42-0749-4342-ba77-6cbafd39e1cb", "nodes": [{"id": "c483a5b5-47a2-499e-b8b0-4a5bd4b16001", "type": "default", "position": {"x": 0, "y": 0}, "data": {"label": "a.png", "nodeType": "original_asset", "refKey": "3195ea42-0749-4342-ba77-6cbafd39e1cb", "sha256": "65585c5946948a21b3ed77c4899c73ce41e1c49dfa11b15798a1ac0308405338"}}, {"id": "adfa8597-5825-46ab-9a42-6d69073ed8be", "type": "default", "position": {"x": 260, "y": 0}, "data": {"label": "Studio A", "nodeType": "creator", "refKey": "Studio A", "source": "declared by uploader"}}, {"id": "2f0d3b26-a362-4f9f-b789-70b21792ced7", "type": "default", "position": {"x": 260, "y": 130}, "data": {"label": "Evidence record", "nodeType": "evidence", "refKey": "7d5de231-1b1f-40ed-b413-4ead44b77f40"}}, {"id": "b6a9dd62-3348-42f6-a4f6-20494e5ab2a7", "type": "default", "position": {"x": 260, "y": 260}, "data": {"label": "FLAG", "nodeType": "compliance_decision", "refKey": "98f0f7e7-a857-487b-8017-7eafeab5a62b"}}], "edges": [{"id": "364abc4c-f450-4f8d-be42-a645f0d84fc5", "source": "c483a5b5-47a2-499e-b8b0-4a5bd4b16001", "target": "adfa8597-5825-46ab-9a42-6d69073ed8be", "label": "CREATED_BY", "data": {"relation": "CREATED_BY", "created_at": "2026-12-31T09:58:24.434844", "analysis_id": "ae4b307d-2721-40d8-8514-da46a193c5c9"}}, {"id": "e790b8b5-3769-4729-b1bf-3877622e63a2", "source": "c483a5b5-47a2-499e-b8b0-4a5bd4b16001", "target": "2f0d3b26-a362-4f9f-b789-70b21792ced7", "label": "VERIFIED_BY", "data": {"relation": "VERIFIED_BY", "created_at": "2026-12-31T09:58:24.435995", "analysis_id": "ae4b307d-2721-40d8-8514-da46a193c5c9"}}, {"id": "aed10e66-5a2f-49ac-8874-2a4a23f981db", "source": "c483a5b5-47a2-499e-b8b0-4a5bd4b16001", "target": "b6a9dd62-3348-42f6-a4f6-20494e5ab2a7", "label": "VERIFIED_BY", "data": {"relation": "VERIFIED_BY", "created_at": "2026-12-31T09:58:24.437001", "analysis_id": "ae4b307d-2721-40d8-8514-da46a193c5c9"}}]}}
```

## POST /api/v1/provenance/{asset_id}/publish
The pre-publication gate: GO, or FLAG approved by a reviewer. BLOCK is never publishable.
The decision is the same one the results endpoint reports (publication_state).
Response:
```json
{"success": true, "data": {"published": true, "decision_id": "98f0f7e7-a857-487b-8017-7eafeab5a62b"}}
```

## POST /api/v1/rights

Request (multipart/form-data):
```json
{"title": "string", "owner": "string", "licence_status": "all_rights_reserved", "file": "string"}
```
Response:
```json
{"success": true, "data": {"id": "d36ffec8-572f-4b80-95e0-d69cbdb218ad", "created_at": "2026-12-31T09:58:23.736250Z", "title": "T", "owner": "O", "licence_status": "all_rights_reserved", "sha256": null, "active": true}, "meta": null}
```

## GET /api/v1/rights

Query: q, page, page_size
Response:
```json
{"success": true, "data": [{"id": "d36ffec8-572f-4b80-95e0-d69cbdb218ad", "created_at": "2026-12-31T09:58:23.736250", "title": "T", "owner": "O", "licence_status": "all_rights_reserved", "sha256": null, "active": true}], "meta": {"page": 1, "page_size": 20, "total": 1}}
```

## GET /api/v1/rights/{right_id}

Response:
```json
{"success": true, "data": {"id": "d36ffec8-572f-4b80-95e0-d69cbdb218ad", "created_at": "2026-12-31T09:58:23.736250", "title": "T", "owner": "O", "licence_status": "all_rights_reserved", "sha256": null, "active": true}, "meta": null}
```

## PUT /api/v1/rights/{right_id}

Request (application/json):
```json
{"title": "T2", "owner": "O", "licence_status": "licensed"}
```
Response:
```json
{"success": true, "data": {"id": "d36ffec8-572f-4b80-95e0-d69cbdb218ad", "created_at": "2026-12-31T09:58:23.736250", "title": "T2", "owner": "O", "licence_status": "licensed", "sha256": null, "active": true}, "meta": null}
```

## DELETE /api/v1/rights/{right_id}

Response:
```json
{"success": true, "data": {"deleted": true}}
```

## POST /api/v1/consent

Request (application/json):
```json
{"person_name": "P", "consent_type": "voice", "valid_from": "2026-01-01T00:00:00Z", "valid_until": "2028-01-01T00:00:00Z"}
```
Response:
```json
{"success": true, "data": {"id": "fc9f8050-01a8-4736-9daf-1a9802acb35c", "person_name": "P", "consent_type": "voice", "scope": [], "valid_from": "2026-01-01T00:00:00Z", "valid_until": "2028-01-01T00:00:00Z", "revoked_at": null, "notes": "", "status": "active"}, "meta": null}
```

## GET /api/v1/consent

Query: page, page_size
Response:
```json
{"success": true, "data": [{"id": "fc9f8050-01a8-4736-9daf-1a9802acb35c", "person_name": "P", "consent_type": "voice", "scope": [], "valid_from": "2026-01-01T00:00:00", "valid_until": "2028-01-01T00:00:00", "revoked_at": null, "notes": "", "status": "active"}], "meta": {"page": 1, "page_size": 20, "total": 1}}
```

## GET /api/v1/consent/{consent_id}

Response:
```json
{"success": true, "data": {"id": "fc9f8050-01a8-4736-9daf-1a9802acb35c", "person_name": "P", "consent_type": "voice", "scope": [], "valid_from": "2026-01-01T00:00:00", "valid_until": "2028-01-01T00:00:00", "revoked_at": null, "notes": "", "status": "active"}, "meta": null}
```

## PUT /api/v1/consent/{consent_id}

Request (application/json):
```json
{"person_name": "Q", "consent_type": "voice", "valid_from": "2026-01-01T00:00:00Z", "valid_until": "2028-01-01T00:00:00Z"}
```
Response:
```json
{"success": true, "data": {"id": "fc9f8050-01a8-4736-9daf-1a9802acb35c", "person_name": "Q", "consent_type": "voice", "scope": [], "valid_from": "2026-01-01T00:00:00Z", "valid_until": "2028-01-01T00:00:00Z", "revoked_at": null, "notes": "", "status": "active"}, "meta": null}
```

## POST /api/v1/consent/{consent_id}/revoke

Response:
```json
{"success": true, "data": {"id": "5017673e-3b74-46e6-94c0-5c2f9a85f6ee", "person_name": "A Person", "consent_type": "face", "scope": ["ads"], "valid_from": "2020-01-01T00:00:00", "valid_until": "2099-01-01T00:00:00", "revoked_at": "2026-12-31T09:58:24.832644Z", "notes": "", "status": "revoked"}, "meta": null}
```

## POST /api/v1/policies
Creates a policy, or a new version of the policy with the same name and region.

Only administrators reach this route. Changes are compared as effective configurations. A change that weakens
any mandatory requirement needs a reason, and the audit entry records both effective configurations, the
removed and relaxed items, the versions and checksums, the administrator and the timestamp. A first policy is
compared against the regional defaults.
Request (application/json):
```json
{"name": "Strict", "region": "eu", "config_yaml": "block_similarity: 0.8"}
```
Response:
```json
{"success": true, "data": {"id": "1e25bc91-b70d-4436-9b51-bccb2f028f82", "version": 1, "checksum": "4eee4b9234a237b746d73623df91ac1b55185cd0fbe4ee4b0f64c21a8a2eb10f", "config": {"block_similarity": 0.8}, "weakened": []}}
```

## GET /api/v1/policies

Query: region
Response:
```json
{"success": true, "data": [{"id": "1e25bc91-b70d-4436-9b51-bccb2f028f82", "created_at": "2026-12-31T09:58:26.482849", "name": "Strict", "region": "eu", "active": true}], "meta": null}
```

## GET /api/v1/policies/{policy_id}

Response:
```json
{"success": true, "data": {"id": "1e25bc91-b70d-4436-9b51-bccb2f028f82", "name": "Strict", "region": "eu", "version": 1, "config": {"block_similarity": 0.8}, "checksum": "4eee4b9234a237b746d73623df91ac1b55185cd0fbe4ee4b0f64c21a8a2eb10f"}}
```

## POST /api/v1/policies/{policy_id}/evaluate
Dry run. Uses the same validation and the same registry-derived applicability facts as a real evaluation.

Caller-supplied applicability fields are ignored and recomputed from the supplied module outputs.
For conditional identity applicability in dry runs, `facts.module_scores.identity_consent` may include the simulated `faces_detected`, `voice_activity_seconds` and `consents` values. These are hypothetical dry-run inputs only; they are not verified analysis results and cannot authorise publication. The server derives applicability from these fields and does not forward the raw module scores to OPA.
Request (application/json):
```json
{"facts": {"ai_tool_tag": true}}
```
Response:
```json
{"success": true, "data": {"blocks": [], "flags": [{"action": "Add an AI-content label", "message": "Content appears tool-generated and no AI disclosure was declared", "policy_id": "EU-AI-LABEL"}, {"action": "Re-run or check manually", "applicability": "invalid_or_missing", "message": "Mandatory check did not complete: generator_detection", "module": "generator_detection", "module_status": "missing", "policy_id": "MODULE-001", "unresolved_capabilities": ["audio_ai_classifier", "document_ai_content_analysis", "image_ai_classifier", "video_frame_ai_classifier"]}, {"action": "Re-run or check manually", "applicability": "invalid_or_missing", "message": "Mandatory check did not complete: identity_consent", "module": "identity_consent", "module_status": "missing", "policy_id": "MODULE-001", "unresolved_capabilities": []}, {"action": "Re-run or check manually", "applicability": "invalid_or_missing", "message": "Mandatory check did not complete: metadata_forensics", "module": "metadata_forensics", "module_status": "missing", "policy_id": "MODULE-001", "unresolved_capabilities": ["exif_checks", "timestamp_checks"]}, {"action": "Re-run or check manually", "applicability": "invalid_or_missing", "message": "Mandatory check did not complete: rights_radar", "module": "rights_radar", "module_status": "missing", "policy_id": "MODULE-001", "unresolved_capabilities": ["exact_hash", "perceptual_hash"]}], "policy_config_checksum": "e3024c9910777b57ac4b2c0d5cf7fec4114966c9eea271b8ed3eebcbc57df86d"}}
```

## GET /api/v1/evidence/{analysis_id}

Response:
```json
{"success": true, "data": {"bundle": {"analysis_id": "ae4b307d-2721-40d8-8514-da46a193c5c9", "created_at": "2026-12-31T09:58:24.431457+00:00", "asset": {"id": "3195ea42-0749-4342-ba77-6cbafd39e1cb", "filename": "a.png", "sha256": "65585c5946948a21b3ed77c4899c73ce41e1c49dfa11b15798a1ac0308405338", "size": 2166, "mime": "image/png"}, "declared": {"creator": "Studio A", "ai_tool": null, "ai_disclosed": false, "usage": null, "consent_ids": []}, "modules": {"generator_detection": {"module": "generator_detection", "status": "partial", "findings": [], "scores": {"high_frequency_energy_ratio": 0.0219, "ai_likelihood": null}, "limitations": ["Forensic observations are indicators, not proof of origin.", "No validated detector weights are configured; AI generation was not assessed for this media type."], "model_version": "rules-1.0", "model_name": null, "artifacts": [], "capabilities_attempted": ["image_ai_classifier", "metadata_tags", "spectral_analysis"], "capabilities_completed": ["metadata_tags", "spectral_analysis"], "capabilities_unavailable": ["image_ai_classifier"], "coverage": 0.6667}, "metadata_forensics": {"module": "metadata_forensics", "status": "partial", "findings": ["\u2026"], "scores": {"contradictions": 0, "camera": "\u2026"}, "limitations": ["Metadata can be removed or forged. Metadata checks alone do not prove manipulation.", "No parseable capture or modification timestamps were present.", "PRNU camera attribution not performed: no reference fingerprint or validated method is installed."], "model_version": "rules-1.0", "model_name": "rule-based metadata checks", "artifacts": [], "capabilities_attempted": ["content_consistency_checks", "exif_checks", "prnu_camera_attribution", "timestamp_checks"], "capabilities_completed": ["content_consistency_checks", "exif_checks", "timestamp_checks"], "capabilities_unavailable": ["prnu_camera_attribution"], "coverage": 0.75}, "synthesis_localization": {"module": "synthesis_localization", "status": "partial", "findings": [], "scores": {}, "limitations": ["Highlighted areas are statistical anomalies. Ordinary edits, text and compression also cause them.", "These signal methods do not establish synthesis or manipulation.", "Trained segmentation (U-Net, DeepLabV3+, SegFormer) is not available: no validated model adapter is installed."], "model_version": "signal-1.0", "model_name": "ELA / frame-difference / spectral-flatness heuristics", "artifacts": ["\u2026"], "capabilities_attempted": ["ela_signal_analysis", "ml_segmentation"], "capabilities_completed": ["ela_signal_analysis"], "capabilities_unavailable": ["ml_segmentation"], "coverage": 0.5}, "rights_radar": {"module": "rights_radar", "status": "unavailable", "findings": [], "scores": {"rights_vault_state": "no_references", "references_total": 0, "references_compared": 0, "references_invalid": 0, "references_failed": 0, "comparisons_completed": 0, "comparisons_failed": 0, "methods_executed": [], "methods_failed": [], "matches_strong": 0, "matches_possible": 0, "reference_outcomes": [], "max_similarity": 0.0}, "limitations": ["Similarity does not establish legal infringement. Style and composition scores are coarse.", "CLIP semantic similarity not performed: no validated CLIP adapter or model is installed.", "DINOv2 semantic similarity not performed: no validated DINOv2 adapter or model is installed.", "The Rights Vault is empty: no reference was compared."], "model_version": "fingerprint-1.0", "model_name": "SHA-256 / pHash / ORB / MFCC fingerprints", "artifacts": [], "capabilities_attempted": ["exact_hash", "orb_matching", "perceptual_hash", "semantic_embedding_clip", "semantic_embedding_dinov2"], "capabilities_completed": [], "capabilities_unavailable": ["exact_hash", "orb_matching", "perceptual_hash", "semantic_embedding_clip", "semantic_embedding_dinov2"], "coverage": 0.0}, "identity_consent": {"module": "identity_consent", "status": "completed", "findings": [], "scores": {"faces_detected": 0, "voice_activity_seconds": 0.0, "consents": [], "undeclared_identities": 0}, "limitations": ["No biometric identity matching is performed; identities come from uploader declarations.", "Face detection misses profiles and small or covered faces.", "Face detection is a Haar cascade: it misses profiles and small or covered faces."], "model_version": "rules-1.0", "model_name": null, "artifacts": [], "capabilities_attempted": ["consent_validation", "face_detection"], "capabilities_completed": ["consent_validation", "face_detection"], "capabilities_unavailable": [], "coverage": 1.0}, "memorization_probe": {"module": "memorization_probe", "status": "unavailable", "findings": [], "scores": {"near_copy_candidates": 0, "reference_similarity_checked": false, "training_membership_evidence": false}, "limitations": ["Only the organisation's reference assets are searched.", "A near copy does not show that a work was in any model's training data.", "No model under test was supplied, so memorization in a model was not analysed.", "Model-training memorization analysis not performed: no model under test or training-data access.", "Reference similarity was not checked (Rights Vault state: no_references)."], "model_version": "reference-1.0", "model_name": "reference-work similarity (rights_radar results)", "artifacts": [], "capabilities_attempted": ["model_training_memorization_analysis", "reference_similarity_check"], "capabilities_completed": [], "capabilities_unavailable": ["model_training_memorization_analysis", "reference_similarity_check"], "coverage": 0.0}, "adversarial_robustness": {"module": "adversarial_robustness", "status": "partial", "findings": ["\u2026"], "scores": {"comparisons": ["\u2026", "\u2026", "\u2026", "\u2026", "\u2026"], "false_positive_rate": null, "false_negative_rate": null, "robustness": 0.9375, "fingerprint_robustness": 0.9375, "detector_output_stability": null}, "limitations": ["Measures stability on this one file. It is not an accuracy or robustness guarantee.", "False positive and negative rates need a labelled dataset and are not reported per upload.", "Detector output stability not measured: no AI detector is loaded, so its predictions were not tested under transforms."], "model_version": "robustness-1.0", "model_name": "pHash fingerprint stability", "artifacts": [], "capabilities_attempted": ["detector_output_stability", "fingerprint_stability"], "capabilities_completed": ["fingerprint_stability"], "capabilities_unavailable": ["detector_output_stability"], "coverage": 0.5}, "policy_compliance": {"module": "policy_compliance", "status": "completed", "findings": ["\u2026", "\u2026", "\u2026", "\u2026"], "scores": {"blocks": 0, "flags": 4, "opa_executed": true, "opa_mode": "cli", "opa_version": "1.23.3", "region": "india", "policy_version": "built-in", "policy_id": null, "evaluated_at": "2026-12-31T09:58:24.428766+00:00", "policy_config_checksum": "53c6ec251e7ffbdada6e4736c520331b58bb0ff3315386d4b79066612055d0b9", "policy_checksum": "53c6ec251e7ffbdada6e4736c520331b58bb0ff3315386d4b79066612055d0b9", "rego_bundle_scope": ["india", "eu", "us", "organisation"], "local_rego_bundle_checksum": "2a420f85229a07972210c26667ee380fd0d78452623b54360a43951965593f5c", "rego_bundle_checksum": "2a420f85229a07972210c26667ee380fd0d78452623b54360a43951965593f5c", "remote_rego_bundle_checksum": null, "rego_bundle_verified": true, "rego_bundle_verified_on_server": false, "rego_bundle_note": "OPA executed the snapshot of the local Rego files, unchanged", "policy_integrity_complete": true}, "limitations": ["Sample policies are illustrative and are not legal advice."], "model_version": "cli:1.23.3", "model_name": "Open Policy Agent (Rego)", "artifacts": ["\u2026"], "capabilities_attempted": ["config_load", "config_validation", "opa_evaluation"], "capabilities_completed": ["config_load", "config_validation", "opa_evaluation"], "capabilities_unavailable": [], "coverage": 1.0}}, "decision": {"verdict": "FLAG", "risk_level": "medium", "triggers": [{"policy_id": "AI-001", "effect": "flag", "message": "AI generation could not be assessed for this media type", "action": "Review the origin manually"}, {"policy_id": "MODULE-001", "effect": "flag", "message": "Mandatory check did not complete: generator_detection", "action": "Re-run or check manually"}, {"policy_id": "MODULE-001", "effect": "flag", "message": "Mandatory check did not complete: identity_consent", "action": "Re-run or check manually"}, {"policy_id": "MODULE-001", "effect": "flag", "message": "Mandatory check did not complete: rights_radar", "action": "Re-run or check manually"}], "policy_ids": ["AI-001", "MODULE-001"], "explanations": ["AI-001: AI generation could not be assessed for this media type", "MODULE-001: Mandatory check did not complete: generator_detection", "MODULE-001: Mandatory check did not complete: identity_consent", "MODULE-001: Mandatory check did not complete: rights_radar"], "required_actions": ["Re-run or check manually", "Review the origin manually"], "module_status": {"generator_detection": "partial", "metadata_forensics": "partial", "synthesis_localization": "partial", "rights_radar": "unavailable", "identity_consent": "completed", "memorization_probe": "unavailable", "adversarial_robustness": "partial", "policy_compliance": "completed"}, "not_assessed": ["adversarial_robustness", "generator_detection", "memorization_probe", "metadata_forensics", "rights_radar"], "capability_gaps": {"generator_detection": ["image_ai_classifier"], "metadata_forensics": ["prnu_camera_attribution"], "synthesis_localization": ["ml_segmentation"], "rights_radar": ["exact_hash", "orb_matching", "perceptual_hash", "semantic_embedding_clip", "semantic_embedding_dinov2"], "memorization_probe": ["model_training_memorization_analysis", "reference_similarity_check"], "adversarial_robustness": ["detector_output_stability"]}, "missing_modules": []}, "policy_version": "built-in", "policy_integrity": {"policy_config_checksum": "53c6ec251e7ffbdada6e4736c520331b58bb0ff3315386d4b79066612055d0b9", "local_rego_bundle_checksum": "2a420f85229a07972210c26667ee380fd0d78452623b54360a43951965593f5c", "remote_rego_bundle_checksum": null, "rego_bundle_checksum": "2a420f85229a07972210c26667ee380fd0d78452623b54360a43951965593f5c", "rego_bundle_scope": ["india", "eu", "us", "organisation"], "rego_bundle_verified": true, "rego_bundle_note": "OPA executed the snapshot of the local Rego files, unchanged", "policy_id": null, "policy_version": "built-in", "region": "india", "opa_executed": true, "opa_execution_mode": "cli", "opa_mode": "cli", "opa_version": "1.23.3", "rego_bundle_verified_on_server": false, "evaluated_at": "2026-12-31T09:58:24.428766+00:00", "integrity_complete": true}, "model_versions": {"generator_detection": "rules-1.0", "metadata_forensics": "rules-1.0", "synthesis_localization": "signal-1.0", "rights_radar": "fingerprint-1.0", "identity_consent": "rules-1.0", "memorization_probe": "reference-1.0", "adversarial_robustness": "robustness-1.0", "policy_compliance": "cli:1.23.3"}}, "digest": "2b71f1eafd90a1ea7296ecb02b55b0852a4485b29df746879aa1e9c2f79fa8af", "signature": "W14O25+K543Zd2bkplNghT6R99yExwOvR3Q5WicTiAv9MkAhcfJ4SAb5ataVNHsPCB4OmorCKkrTJdlCRTYFBQ==", "public_key": "z16mFGKHb2mpCpHPLHGgh62Z4zpCGyeZ2xX1SI23wI0="}}
```

## GET /api/v1/evidence/{analysis_id}/download

Query: format
Response: no recorded example; see `/docs` for this route's schema or file type.

## POST /api/v1/evidence/{analysis_id}/verify

Response:
```json
{"success": true, "data": {"digest_matches": true, "signature_valid": true, "signed_by_current_server_key": true, "asset_integrity": true, "notice": "Signature verification shows this record has not changed since signing. It does not prove the findings are correct and does not guarantee legal admissibility."}, "meta": null}
```

## POST /api/v1/reviews
Adds a review. The original decision and evidence are never changed.
Request (application/json):
```json
{"analysis_id": "ae4b307d-2721-40d8-8514-da46a193c5c9", "outcome": "approve", "comments": "Checked manually; AI check not configured"}
```
Response:
```json
{"success": true, "data": {"id": "e92a29e0-b535-4f89-86e4-20620ab1c074", "decision_id": "98f0f7e7-a857-487b-8017-7eafeab5a62b", "outcome": "approve", "comments": "Checked manually; AI check not configured", "reviewer_id": "5c75058d-ae86-4105-817d-f9e7d49ee9c3", "created_at": "2026-12-31T09:58:24.615337+00:00"}}
```

## GET /api/v1/reviews

Response:
```json
{"success": true, "data": []}
```

## GET /api/v1/integrations

Response:
```json
{"success": true, "data": [{"id": "2e36a69b-0b3b-45f8-9abb-793a01f53c9a", "name": "n", "kind": "cms", "config": {}, "enabled": true}]}
```

## POST /api/v1/integrations
Stores configuration only. No outbound delivery is implemented yet.
Request (application/json):
```json
{"name": "n", "kind": "cms", "config": {}}
```
Response:
```json
{"success": true, "data": {"id": "2e36a69b-0b3b-45f8-9abb-793a01f53c9a", "name": "n", "kind": "cms", "config": {}, "enabled": true}}
```

## DELETE /api/v1/integrations/{integration_id}

Response:
```json
{"success": true, "data": {"deleted": true}}
```
