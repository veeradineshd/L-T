# V4 changes: policy security, capability validation and document analysis

## Capability registry (new)
- `app/modules/capability_registry.py` defines 31 capabilities across the eight modules. Each has a module, description,
  media kinds, implemented flag, model requirement, mandatory eligibility, expected status and limitation.
- The registry is used by policy validation (create, update, dry-run and stored policies), by the Rego facts, by verdicts
  and by tests. Duplicate ids and unknown media kinds are rejected when the registry loads.
- A test confirms that every capability a module emits is registered for that module.

## Policy validation (new)
- Unknown modules and capabilities, capabilities on the wrong module, ineligible capabilities, empty lists, and
  capability requirements without their module in `mandatory_modules` are rejected with HTTP 422 `invalid_policy`.
- Validation runs on the effective configuration, merged with defaults. It also runs on stored and legacy policies
  before they are evaluated. An invalid stored policy makes the analysis FLAG (module `failed`), never GO.
- The dry-run endpoint uses the same validation and the same registry-derived facts as real evaluation.

## Gate correction
- A mandatory capability is satisfied only when it is registered for the module and either completed or not applicable to
  the media kind. V3 treated unattempted capabilities as satisfied; that bypass is fixed and has regression tests.
- AI-001 applies per media kind through the registry. Image AI detection does not satisfy documents, video or audio.
- Documents report `document_ai_content_analysis` as unavailable, not "not applicable".

## Document AI-content analysis (new)
- Capability `document_ai_content_analysis`, with an adapter interface and a registry of validated adapters. None is
  registered in this version, so the capability is always unavailable. Keyword matching is never used.
- Default policy makes it mandatory for documents, so an unvalidated document is FLAG.

## Identity and review
- Identity capabilities are described as detection, not recognition. A consent record is not proof of identity.
- Review: the automated verdict is never rewritten. `results` returns `automated_verdict`, `review_status`,
  `publication_authorized` and `publication_reason`. Publication uses one function (`publication_state`) for both the
  results and the publish routes. BLOCK is never publishable, and a latest review of reject or request_changes closes the
  gate.

## Policy integrity (new)
- Configuration checksum (canonical JSON) and Rego bundle checksum (ordered relative paths and file hashes) are recorded on
  every evaluation and stored in the signed evidence bundle under `policy_integrity`.
- The OPA CLI and the checksum use the same file list.
- Policy changes require a reason. The audit entry records old and new configuration, versions, checksums and any weakened
  mandatory setting.

## Typed results (compatible)
- `AnalysisResultsOut`, `ModuleResultOut` and `DecisionOut` are added to the OpenAPI schema. Unknown fields are allowed.
- Routes are unchanged (39 paths). Existing fields are kept.

## Bugs fixed during this work (verified against V3 behaviour)
- The Rego gate treated a capability as satisfied when it was not in the attempted list. That included names that do not
  exist, so an invalid policy such as `metadata_forensics: [made_up_capability]` passed. Fixed: a capability must be
  registered for the module and either completed or not applicable. Regression tests cover this.
- Policy configuration accepted arbitrary capability names and empty lists without error. Now rejected with 422.
- A mandatory-capability entry for a module that was not mandatory was silently ignored. Now rejected.
- AI-001 depended on a single score rather than on the capability for the media kind. It now uses the registry per media kind.
- Documents reported generator status `not_applicable`, which is a neutral status. The document AI capability is now
  reported as unavailable and named by the gate.
- A policy change could remove a requirement without any record. Changes now require a reason, and the audit entry records
  the old and new configuration and any weakened mandatory setting.
- Unknown module statuses were not flagged by `decide()`. They are now rejected by the status model and flagged by the verdict.
- A stored invalid policy could be evaluated. It now produces FLAG with the module `failed`.
- The publish route and the results route computed publication separately. They now share one function.

## Frontend-visible changes
- Module capability names: `document_ai_content_analysis` is new. The existing V3 names are unchanged.
- Documents no longer return `not_applicable` from generator detection. They return `partial` with the document capability unavailable.
- `decision` includes `automated_verdict`, `review_status`, `publication_authorized` and `publication_reason`.
- Policy creation requires `reason` for a new version. Invalid policies return 422 `invalid_policy` with details.
- Publish returns 409 with `details.reason` when the gate is closed.
