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
