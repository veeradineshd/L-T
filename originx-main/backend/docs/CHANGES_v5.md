# OriginX backend V5: changes

V5 corrects three security weaknesses in V4 and tightens the document ML adapter contract. The architecture, the eight
modules, the capability registry, the OPA/Rego engine, the verdict system, evidence signing and the review model are
unchanged. API paths are unchanged. No database migration is required: policy configurations and audit details are
JSON, and V5 adds keys to them.

## 1. Missing applicability can no longer satisfy a mandatory check

Bug in V4: the Rego gate read applicability with a default of an empty list. A registered mandatory capability whose
applicability entry was missing was therefore treated as "not applicable", and a mandatory module could pass with no
flag. The reproduction (AI detection off, generator module mandatory, applicability and completion entries removed)
returned no flags.

Fix:
- `app/modules/capability_registry.py` derives a per-capability state for every registered capability:
  `applicable_and_completed`, `applicable_and_unavailable`, `applicable_and_partial`, `applicable_and_failed`,
  `not_applicable`, `applicability_unknown`, `capability_unregistered`. `not_applicable` is derived only from the
  registry. A capability is completed only when it was attempted and completed.
- `policies/organisation/base.rego` requires the state map and the applicability list to exist, to cover every
  registered capability of the module exactly once, to be consistent with each other, and to be bound to the media
  kind being evaluated. Only `applicable_and_completed` and a registry-confirmed `not_applicable` satisfy the gate.
  Anything else is unresolved.
- MODULE-001 now names the module, its module status, its applicability status, and the unresolved capabilities.
  Additional fields: `module`, `module_status`, `applicability`, `unresolved_capabilities`. The existing `policy_id`,
  `message` and `action` fields are unchanged.
- Dry runs ignore caller-supplied applicability and state fields and recompute them from the supplied module outputs.

## 2. Policy weakening is detected on effective configurations

Bug in V4: `weakened()` compared strict subsets of raw settings, so removing one mandatory module while adding another
was not detected.

Fix: `app/services/policy_weakening.py` compares the effective configuration (defaults, regional file and stored
override, merged as the evaluator merges them). It detects removed modules, removed capabilities, whole-module
requirements narrowed to a subset, booleans switched off, and thresholds made more permissive. Adding a requirement
does not cancel a removal. A first policy is compared with the regional defaults.

A change that weakens anything needs a non-empty reason. The route is administrator-only, as in V4. The audit entry
`policy.versioned` records: both effective configurations and their checksums, the previous and new versions and
checksums, `weakened`, `removed_modules`, `removed_capabilities`, `relaxed_requirements`, `relaxed_settings`,
`capability_labels`, `other_changes`, `compared_against`, `weakens_defaults`, `administrator_id` and `recorded_at`.

## 3. Policy integrity reports only what was verified

Bug in V4: `policy_integrity_complete` was true in server mode, based on a local checksum the server never proved it
ran.

Fix:
- CLI mode: the Rego bytes are copied once into a private snapshot, the checksum is computed from those bytes, OPA
  runs on the snapshot, and the bundle is verified only if the snapshot is unchanged afterwards.
- Server mode: the server's loaded policy sources (`GET /v1/policies`) are compared with the local files by hash.
  Verification passes only when they match exactly. Any fetch failure, malformed list, missing or extra source leaves
  the bundle unverified. A successful evaluation request is never treated as verification.
- New fields in scores and in the signed evidence `policy_integrity`: `policy_config_checksum`,
  `local_rego_bundle_checksum`, `remote_rego_bundle_checksum`, `rego_bundle_verified`, `rego_bundle_note`,
  `opa_execution_mode`, `opa_version`, `policy_version`, `evaluated_at`, `integrity_complete`.
  `rego_bundle_checksum` remains as an alias of the local checksum.
- `rego_bundle_verified_on_server` is true only when the server's sources were verified.
- Evidence signing covers the whole module output, so tampering with any integrity field invalidates the signature.

Limitation: in server mode the verification compares the source text of loaded policies. It does not prove which
engine version or data documents the server used. `opa_version` is `null` in server mode.

## 4. Document ML adapters are validated before registration and on every output

- Registration: an adapter needs a complete `metadata` block (model name, version, source, licence, supported formats,
  input and output specification, training and validation data descriptions, calibration method marked validated,
  measured evaluation metrics in [0, 1], known limitations, and `validation_status` = `validated`). Metadata failures,
  a missing model file, or a load error each return no adapter, with a reason.
- Output: `ai_probability` must be a finite number in [0, 1] and not a boolean; `uncertainty` must be None or finite in
  [0, 1]; `calibrated` is required and must be a boolean; optional `label` and `model_name`/`model_version` are checked.
- Completion: the capability completes only when the output is valid AND `calibrated` is true. Invalid output, an
  uncalibrated output and an adapter exception are all recorded as not completed, with `document_ai_outcome` set to
  `failed` or `rejected_uncalibrated`, and `ai_likelihood` set to None.
- No adapter is registered in V5. The default document capability remains unavailable and the default policy FLAGs.

## Tests changed because their expectations were the bug

- `tests/unit/test_v4_modules.py`: the V4 fake adapter returned `calibrated: False` and expected a completed
  capability. V5 forbids this. The fake now has valid metadata and returns a calibrated result. A separate uncalibrated
  fixture asserts rejection.
- `tests/unit/test_capabilities.py`: a fixture built Rego facts by hand in the V4 shape, without per-capability states.
  It now uses `capability_registry.applicability_facts`, which is what the real pipeline produces.
- `tests/unit/test_rego_gate.py`: the helper uses the same registry-derived facts.

## New tests

- `tests/unit/test_security_v5.py`: Rego gate cases (missing, empty and inconsistent applicability; media mismatch;
  unattempted, unregistered and cross-module capabilities; legitimate registry `not_applicable`; the V5 specification
  scenario), each run on the OPA CLI and on an OPA server. Integrity cases (CLI snapshot, modified snapshot, server
  without identity, mismatched and malformed server lists, signature tampering). Adapter cases (missing model, invalid
  metadata, load failure, NaN, infinity, out-of-range and wrong-type outputs, uncalibrated, raising adapter, valid
  adapter). Publication authorisation.
- `tests/unit/test_policy_weakening_v5.py`: 16 comparison cases, including the removal-plus-addition cases, first
  policy against defaults, and the stricter direction.
- `tests/api/test_security_v5_api.py`: invalid policy 422 and not persisted; update without reason; weakening with and
  without reason; audit content; weakening by a non-administrator (403); replacement capability; dry run with unknown
  media kind; dry run ignoring caller-supplied applicability; separated integrity fields in signed evidence; cross
  organisation evidence access.

## Not changed, and not re-tested in depth

- `tests/integration/test_rls.py` needs a migrated Postgres database (`TEST_DATABASE_URL`). It is skipped and is not
  verified in this release.
- Audit immutability is not changed in code in V5. It depends on the database policies described in SECURITY.md.
