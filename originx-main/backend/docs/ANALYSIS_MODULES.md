# Analysis modules

Each module lives in `app/modules/<name>/service.py` and exposes `analyse(ModuleInput) -> ModuleOutput`
(see `app/modules/base.py`). Capabilities are defined once, in `app/modules/capability_registry.py`, which is
the source of truth for policy validation, verdicts and tests.

## How capabilities are judged (V4)
- A capability is **applicable** to a media kind when the registry lists that kind for it.
- A capability is **satisfied** for a mandatory check only when it is registered for the module and either
  completed, or is not applicable to this media kind.
- An applicable capability that was not attempted is **unresolved**, not passed.
- Only the capabilities named in a policy's `mandatory_capabilities` are required individually. Other gaps stay
  visible in `capability_gaps` and `not_assessed` and do not change the verdict.

Media kinds: `image`, `video`, `audio`, `document`.

## 1. generator_detection
Metadata tool tags, spectral energy (images and video frames), spectral flatness (audio), an optional TorchScript
classifier for images and video frames, and an optional document AI-content adapter.

| Capability | Applies to | Status in V4 |
|---|---|---|
| `metadata_tags` | all | completed when tags were read (tags are editable) |
| `spectral_analysis` | image, video, audio | completed when statistics were computed |
| `image_ai_classifier` | image | unavailable unless `GENERATOR_MODEL_PATH` is set and loads |
| `video_frame_ai_classifier` | video | unavailable unless the same model is configured |
| `audio_ai_classifier` | audio | always unavailable: no audio detector is implemented |
| `document_ai_content_analysis` | document | unavailable unless `DOCUMENT_ADAPTER` names a registered adapter **and** `DOCUMENT_MODEL_PATH` exists |

A document is never treated as "not applicable" to AI-content analysis. Without a validated model it is
`partial` (metadata completed, document analysis unavailable). Keyword matching, file extensions and metadata are
not AI-authorship analysis and are never used as a substitute. Absence of a detector is not evidence of human
authorship.

**Document AI adapter interface** (`app/modules/generator_detection/document_adapter.py`)
- Input: UTF-8 text extracted from the document (PDF only, via pypdf), truncated to 20,000 characters.
  Unsupported types and corrupt files are reported unavailable, never guessed.
- Output: `{"ai_probability": float in [0,1], "uncertainty": float or None, "calibrated": bool}`.
- Each adapter declares `name`, `version` and `validation`, and must be registered in `REGISTERED`.
  No adapter is registered in this version.

## 2. metadata_forensics
Rule-based checks on EXIF, container tags and decoded pixel dimensions.

| Capability | Applies to | Notes |
|---|---|---|
| `exif_checks` | all | Unavailable only when metadata could not be parsed. |
| `timestamp_checks` | all | Modification before capture; future capture time. A missing timestamp is recorded, not failed. |
| `content_consistency_checks` | image, video | EXIF dimensions against decoded pixels. |
| `prnu_camera_attribution` | image, video | Never performed: no reference fingerprints or validated method. |

Metadata can be removed or forged, and these checks do not prove manipulation.

## 3. synthesis_localization
Error level analysis (images), frame differences (video), spectral flatness segments (audio). These are signal
anomalies, not validated manipulation localisation.

| Capability | Applies to | Notes |
|---|---|---|
| `ela_signal_analysis` | image | Region outliers as fractions of width and height. |
| `frame_discontinuity_analysis` | video | Sampled frames only. Scene cuts also appear. |
| `audio_spectral_anomaly_analysis` | audio | Segment outliers. |
| `ml_segmentation` | image, video | Always unavailable: no U-Net, DeepLabV3+ or SegFormer adapter is implemented. |

## 4. rights_radar
SHA-256 exact match, perceptual hash, ORB keypoints with RANSAC for logo or crop matches, colour and layout
descriptors, MFCC audio fingerprints, and FAISS for vector comparison.

| Capability | Applies to | Notes |
|---|---|---|
| `exact_hash` | all | Byte-identical comparison. |
| `perceptual_hash` | image, video | |
| `orb_matching` | image, video | |
| `audio_fingerprint` | audio | |
| `semantic_embedding_clip` | image, video | Always unavailable: no CLIP adapter. |
| `semantic_embedding_dinov2` | image, video | Always unavailable: no DINOv2 adapter. |

Similarity is not infringement, and a match never shows that a reference was used to train a model.

## 5. identity_consent
Haar face detection (image and video sample), energy-based voice activity (audio), and validation of declared
consent records.

| Capability | Applies to | Notes |
|---|---|---|
| `face_detection` | image, video | Detects faces. It does not recognise anyone. |
| `voice_activity_detection` | audio | Detects activity. It does not recognise speakers. |
| `consent_validation` | image, video, audio | Checks status, scope, expiry and revocation of declared records. |
| `identity_matching` | Image/audio: required when an identity candidate is detected or declared; a completed negative screen may establish not-applicable. Video: remains applicable because its audio track is not analysed. | Always unavailable: no validated matcher. |

What the checks do not establish:
- Counting faces is not face recognition. Detecting voice activity is not speaker recognition.
- A consent record supplied by an uploader does not prove that the person in the media is the consenting person.
- A face or voice that has no declared consent is recorded as undeclared.

When no identity is present or declared, identity matching is not needed and the module can complete. When one is
present, unresolved matching makes the module `partial`. The default policy requires the whole module, so that gap
produces FLAG.

Biometric templates are not computed or stored. Retention, deletion and encryption of biometric data are not
implemented in code; see `SECURITY.md` and `KNOWN_LIMITATIONS.md`.

## 6. memorization_probe
A near-copy check against the organisation's Rights Vault, using the results of `rights_radar`. Partial rights
results are accepted because they still carry similarity data.

| Capability | Applies to | Notes |
|---|---|---|
| `reference_similarity_check` | all | Completed when the Rights Vault comparison ran. |
| `model_training_memorization_analysis` | all | Always unavailable: needs a model under test and access to training data. |

A near copy does not show that a work was in any model's training data. The module reports `partial` whenever the
reference check runs.

## 7. policy_compliance
Open Policy Agent (Rego) evaluates the collected facts against the effective policy.

| Capability | Notes |
|---|---|
| `config_load` | Loads the effective configuration (built-in defaults, regional file, or an active stored policy). |
| `config_validation` | Validates the configuration against the registry. Invalid configuration makes the module `failed`. |
| `opa_evaluation` | Completed only when OPA returned a result. Without OPA the module is `unavailable`. |

Scores record OPA execution, mode and version, the policy id and version, the configuration checksum, the Rego bundle
checksum and whether integrity is complete. See `API_PREAMBLE.md` for the checksum procedure.

**Rego gate.** Every mandatory check goes through the Rego rules, which read facts that Python builds from the registry:
`registry` (what exists for each module) and `applicable` (what applies to this media kind). A capability is
satisfied only when it is registered for the module and either completed or not applicable. Unknown, cross-module,
unattempted, partial, failed, demo and unavailable capabilities are never satisfied. If the applicability facts are
missing, the AI check fails closed.

Sample policies in `policies/india`, `policies/eu` and `policies/us` are illustrative and are not legal advice.

## 8. adversarial_robustness
Six image transforms: metadata strip, 10% crop, JPEG quality 40, 50% resize, screenshot-like brightness and
recompression, and a watermark overlay.

| Capability | Applies to | Notes |
|---|---|---|
| `fingerprint_stability` | image | Perceptual hash consistency under transforms. Always measured for images. |
| `detector_output_stability` | image | Only when a generator detector is loaded. Otherwise unavailable. |

These are stability measurements on one file, not accuracy, precision, recall or false-positive rates. Those need
labelled data and are reported as `null`. The `robustness` score is fingerprint stability only.

## Model adapters
- `TorchAdapter` (image and video classification) is the only implemented ML adapter.
- Reserved, with no adapter: `SEGMENTATION_MODEL_PATH`, `CLIP_MODEL_PATH`, `DINO_MODEL_PATH`. A set path enables nothing.
- Document AI: `DOCUMENT_ADAPTER` must name a registered adapter, and `DOCUMENT_MODEL_PATH` must exist. Neither enables anything alone.
- `DEMO_MODE=true` returns hash-derived values marked `demo`. These force FLAG, never GO, and production refuses to start with demo mode.

All thresholds are heuristic starting values, and none has been calibrated on a labelled dataset.

## V5: document AI adapter contract (generator_detection / document_ai_content_analysis)

An adapter is used only when it is registered, its metadata validates (complete model identity, licence, supported
formats, input and output specification, calibration validated on labelled data, measured metrics, known limitations,
`validation_status` = `validated`), its model file exists and it loads. Every output must satisfy the output contract,
and the capability completes only when `calibrated` is true. No adapter is registered in this release, so the
capability is unavailable and the default document policy FLAGs. Keyword matching is never used as a substitute.
