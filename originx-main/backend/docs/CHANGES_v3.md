# v3 changes: capability accounting for all eight modules

## What changed
- Every module records capabilities through `ModuleOutput.record()`, and `settle()` derives coverage and status.
  Expected capabilities include everything attempted, completed or unavailable, so none drops out of coverage.
- metadata_forensics: four capabilities (EXIF, timestamps, content consistency, PRNU).
- synthesis_localization: ELA and frame or audio analysis, separated from trained segmentation (always unavailable).
- rights_radar: exact hash, perceptual hash, ORB, audio fingerprint, and CLIP and DINOv2 (always disclosed as unavailable).
- identity_consent: face detection, voice activity, consent validation, identity matching (unavailable).
- memorization_probe: reference similarity, separated from model-training analysis (always unavailable).
- policy_compliance: `config_load` and `opa_evaluation`; scores record `opa_executed`, `opa_mode`,
  `opa_version`, `policy_version` and `policy_checksum`. OPA missing makes the module `unavailable`.
- adversarial_robustness: fingerprint stability, separated from detector output stability (unavailable without a detector).
- generator_detection: media-specific classifier capabilities; audio is explicitly unavailable.

## Gate policy
- New `mandatory_capabilities` setting. For a listed module, only the named capabilities must complete.
  Other gaps stay visible and do not flag the gate.
- Defaults: `metadata_forensics` requires `exif_checks` and `timestamp_checks`; `rights_radar` requires
  `exact_hash` and `perceptual_hash`. Modules in `mandatory_modules` without a capability list must be `completed`.
- AI-001 applies only when generator detection applies to the media. Documents are no longer flagged for AI detection.
- Partial mandatory modules still flag when no capability list is set (for example identity_consent).

## API-visible changes
- Capability names renamed: `ai_classifier` → `image_ai_classifier` / `video_frame_ai_classifier` / `audio_ai_classifier`;
  `detector_robustness` → `detector_output_stability`.
- New fields: `capabilities_*` and `coverage` on every module; `model_name` on every module except identity_consent, and on generator_detection only when a classifier ran; `scores.opa_*` and the policy checksum.
- `decision` is unchanged in shape. Its `not_assessed` and `capability_gaps` are now more complete.
- Routes and schemas in `openapi.json` are unchanged (39 paths).

## Bugs fixed during this work
- `settle()` computed coverage only from attempted capabilities, so an unregistered unavailable capability could raise coverage.
- The policy dry-run endpoint called `evaluate()` expecting a dict after its return type changed; now unpacked.
- The policy dry-run facts lacked the new capability keys; now included.
- OPA-missing policy result was `partial`; it is `unavailable`, since OPA is its primary capability.
- Example generator truncated dictionaries to 8 keys and lists to 1 item, hiding capability fields in the docs. Limits widened.
