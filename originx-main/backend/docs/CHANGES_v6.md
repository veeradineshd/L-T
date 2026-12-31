# OriginX backend V6: changes and scope

## Scope of this release

V6 implements **Part A** of the V6 remediation brief (the known V5 issues 1 to 5). It does **not** implement Parts B
to G of that brief. In particular, the reaudit of the eight modules (Part B), the review and publication transition
tests (Part C), database and RLS work (Part D), authentication, worker and job-lifecycle work (Part D), the Windows and
Docker verification (Part E), the complete documentation refresh (Part G), and the audit-immutability work are **not
done** in this release. Those items are listed as open in KNOWN_LIMITATIONS.md. Do not treat V6 as a completed release
candidate under the full brief.

## Part A1: Rights Radar and the Memorization Probe

Defect (V5): `exact_hash`, `perceptual_hash` and `orb_matching` were recorded as completed for every image, whatever the
vault contained. An empty vault therefore produced a clean rights check. `references_checked` counted invalid records.
The Memorization Probe read the Rights Radar status and marked `reference_similarity_check` completed.

Correction (`app/modules/rights_radar/service.py`):
- A capability completes only when a comparison of that method ran against at least one usable reference and no
  comparison of that method failed. Hashing a query, computing a descriptor or loading the vault is not a comparison.
- Exact hashing runs against every valid reference. A mismatch is a real no-match result, not an absence of comparison.
- Vault states, recorded in `scores.rights_vault_state`: `no_references`, `references_unavailable`, `comparison_failed`,
  `partially_compared_with_failures`, `compared_strong_match`, `compared_possible_match`, `compared_no_match`.
- `scores` records `references_total`, `references_compared`, `references_invalid`, `references_failed`,
  `comparisons_completed`, `comparisons_failed`, `methods_executed`, `methods_failed`, and `reference_outcomes` (one
  entry per reference, with the methods that executed and the outcome). A failed comparison is never a no-match.
- A no-match result carries an explicit limitation: it does not show the content is copyright-safe.

Correction (`app/modules/memorization_probe/service.py`): `reference_similarity_check` completes only when the Rights
Radar result shows at least one completed comparison and a compared vault state. `training_membership_evidence` is always
`false`. A reference match is never presented as evidence of training-data membership.

**Behaviour change:** an organisation with an empty Rights Vault now has `rights_radar` unresolved for image, video,
document and audio media. Under the default policy this produces FLAG (MODULE-001). This is the intended fail-closed
behaviour. It is also a visible change for any deployment that has not loaded references.

## Part A2: whole-module mandatory requirements

Defect (V5): the whole-module Rego branch accepted `module_status == "completed"` when the applicability picture was
well formed, even if an applicable required capability was unavailable. An empty capability list also passed.

Correction:
- A whole-module requirement means: every **mandatory-eligible** capability of the module that applies to the media kind
  must be `applicable_and_completed` or a registry-confirmed `not_applicable`. The registry supplies the list as the
  `mandatory_eligible` fact, so Python and Rego use the same definition.
- A completed module status alone is not sufficient.
- A named (listed) requirement with an empty list is rejected by validation and, independently, by Rego.
- Legitimate media-specific exclusions remain: `not_applicable` comes only from the registry.

**Consequence for the default policy:** `identity_consent` is mandatory as a whole module by default. Its
mandatory-eligible capabilities include `identity_matching`, which applies to every image, video and audio item and is
not implemented. The default policy flags media when an identity candidate is detected or declared because matching is unavailable.
V6.1 adds a narrow registry-derived exclusion after a completed negative screen for images (zero detected faces) or
audio (zero detected voice-activity seconds) when no identity was declared. Video remains unresolved because its audio
track is not analysed. These are heuristic screening conditions, not proof that no face or voice is present.

## Part A3: malformed and unsafe policy values

Defects (V5): a null `mandatory_modules` raised an unhandled `TypeError`. YAML strings were coerced (`'false'` became
`false`, `'0.5'` became `0.5`). An explicit null was silently replaced by the default. Booleans were accepted as
thresholds. NaN and infinity were accepted by the validator.

Corrections:
- `validate_policy` type-checks every field, never raises, and returns structured errors. Booleans are not numbers, numbers
  are not booleans, NaN and infinity are rejected, explicit nulls are errors, and duplicates are rejected.
- `PolicyConfig` uses strict types with `allow_inf_nan=False` and forbids unknown keys.
- The parser rejects explicit nulls, non-mapping documents and malformed YAML with structured HTTP 422 errors that name
  the field. Malformed YAML was previously a 400 with no field detail.
- Malformed policies are never persisted.

**Contract change:** a policy with an unknown key, or with malformed YAML, returns **422** (was 400 in V4 for unknown keys).
The `tests/api/test_flow.py` expectation was updated to 422 and now asserts the field name.

## Part A4: OPA server-mode integrity

Investigation: OPA loaded from files exposes no policy revision or bundle revision. `GET /v1/policies` returns the source
text of each policy, and nothing that binds an evaluation to a particular policy state. A content checksum of the loaded
sources is a description of content, not an identifier the server issued.

Correction:
- CLI mode is unchanged in principle: the Rego bytes are copied into a private snapshot, OPA runs on the snapshot, and the
  bundle is verified only if the snapshot is unchanged afterwards.
- Server mode: the loaded sources are inspected before and after the evaluation. The result is recorded as
  `remote_sources_before`, `remote_sources_after` and `remote_sources_stable`. The bundle is **never** reported as
  verified in server mode, because no exact revision can be established. The note explains why.
- New setting `require_policy_integrity` (default `true`). When the bundle is not verified, `analyse` adds a review
  finding `POLICY-INT-001`, so the verdict cannot be GO. Turning this off is a weakening and is audited.
- Consequence: a deployment that evaluates through an OPA server produces FLAG until it either uses the CLI path or records
  an authorised waiver of `require_policy_integrity`. This is intentional.

**Not verified:** the OPA engine version and data documents on the server, the server's runtime security, and any
reload or revision mechanism that OPA may offer when run with bundles. These are not established by V6.

## Part A5: document AI adapter validation

Defect (V5): the validator checked that fields existed and accepted self-declared `validated` and `calibrated` flags.

Corrections (`app/modules/generator_detection/document_adapter.py`):
- Every metadata field is type-checked, and the adapter's name and version must match its metadata.
- `validation_report` is required: an id, a file name (not a path), and a 64-hex SHA-256. At registration the file must
  exist beside the model file and its SHA-256 must match. Mismatch, absence or a path in the file name is a rejection.
- `validation_data` requires a description, an integer `n_samples` of at least 1, and a `report_id` equal to the report id.
- `calibration` must name its method and a `report_id` equal to the report id. A bare `validated: true` is not enough.
- `evaluation_metrics` must use named metrics (accuracy, precision, recall, f1, auroc, ece, brier) with finite values in
  [0, 1]. Booleans are rejected.
- Outputs: `uncertainty` must be present as a key (None is allowed explicitly). Booleans are never accepted as scores.
- A structural failure short-circuits the report check. This was a defect found by the regression suite: the report check
  ran on malformed metadata and raised a `TypeError` that would have crashed the analysis path.

No adapter is registered in V6. The default document capability remains unavailable and the default policy FLAGs.

## Tests

- `tests/unit/test_rights_vault_v6.py` (11): vault states, invalid and unsupported references, failed comparisons,
  partial failure, per-reference evidence, memorization gating.
- `tests/unit/test_security_v5.py`: extended with whole-module requirements (both sides of the rule), empty named lists,
  malformed policy values, server-mode integrity semantics (inspection unavailable, mismatch, missing sources, malformed
  listing, server error, reload between before and after, evaluation error, unverified server mode produces FLAG), CLI
  snapshot change during evaluation, and the adapter contract (report checksum, path traversal, metadata, output).
- `tests/api/test_security_v5_api.py`: malformed policy creation (parametrised) returns 422 and is not persisted.

Totals are reported in the release summary, not here.

## Changed expectations (these were the defects, not the behaviour to keep)

- `tests/unit/test_verdicts.py`: `run_pipeline` gained `vault=True`. The authorised-override test now uses a real vault,
  and `NO_AI_OVERRIDE` names `identity_consent: [consent_validation]` explicitly.
- `tests/unit/test_capabilities.py`: the rights and memorization tests use a populated vault. Their V5 expectations
  (completed comparisons against an empty vault) were the defect.
- `tests/unit/test_security_v5.py`: the V5 server-mode tests asserted `verified: True` for a matching server. V6 does not
  permit that, and they were rewritten.
- `tests/api/test_flow.py`: 400 becomes 422 for malformed policies.
- `tests/unit/test_v4_modules.py`: adapter fixtures carry a validation report beside the model.
