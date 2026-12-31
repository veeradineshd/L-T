# v2 changes: module status and fail-safe verdicts

## Behaviour changes (read before integrating the frontend)

1. **Default verdict is now FLAG for most uploads.** AI-generation detection is mandatory by default and
   `generator_detection` is in the mandatory module list. With no validated detector configured
   (`GENERATOR_MODEL_PATH` unset), the module is `partial` and the verdict is FLAG with `AI-001` and
   `MODULE-001`. Previously the same upload returned GO. GO now requires a configured detector, or an
   authorised policy that explicitly removes the requirement.
2. **New module status `partial`.** Some capabilities ran and at least one expected capability did not.
   Treat it as "not passed" in the UI.
3. **Identity consent is `partial` when identity matching is needed** (faces, voices or declared
   identities are present) and no matcher is installed. Images with no people and no declarations stay
   `completed`.
4. **Module outputs carry capability fields:** `capabilities_attempted`, `capabilities_completed`,
   `capabilities_unavailable`, `coverage` (0 to 1, or null), `model_name`, `model_version`, `limitations`.
5. **Decision objects carry new fields:** `capability_gaps` (module to unavailable capabilities) and
   `missing_modules`. `not_assessed` now includes `partial` modules.
6. **Documents are `not_applicable`** for generator detection and identity consent (previously
   `completed` with no evidence).

## Verdict rules (enforced in `analysis_service.decide` and `base.rego`)

- BLOCK triggers always produce BLOCK.
- A missing, unavailable, failed or partial policy evaluation produces FLAG, never GO.
- A missing module output produces FLAG (`SYSTEM-MISSING`).
- A failed or demo module produces FLAG.
- A mandatory module that is not `completed` or `not_applicable` produces FLAG (`MODULE-001`).
- Missing AI detection when required produces FLAG (`AI-001`).
- Non-mandatory gaps are listed in `not_assessed` and never counted as passed.
- Scores are never averaged into the verdict.

## Bug fixed during this change

`build_facts` passed module scores through only when a module was `completed`. Once identity consent could
become `partial`, the consent BLOCK rules would have silently stopped working. Partial modules now keep
their scores. `test_revoked_consent_blocks_even_though_identity_module_is_partial` guards this.

## Tests

`tests/unit/test_verdicts.py` covers the status derivation, the verdict matrix, and end-to-end runs of the
real modules through the real OPA CLI. OPA-dependent tests skip if `opa` is not on PATH.

## Not done in this revision

See `KNOWN_LIMITATIONS.md`. ML adapter architecture, the database and RLS audit, worker heartbeat and
cancellation hardening, and the Windows and Docker work from the v2 brief are not part of this change.
