# AI Model & Weights Setup

## Current Availability

Dependencies (e.g., `opencv-python-headless`, `imagehash`, `faiss-cpu`, `librosa`) are installed, **but no trained AI detection model weights are included in V6.1 or downloaded by this setup**.

- **Persistent Model Directory**: `backend/models/` (configured outside temporary directories).
- **Generator Family Detector (`GENERATOR_MODEL_PATH`)**: **Unavailable** until you supply validated TorchScript weights and install `torch>=2.4` in `backend\.venv`.
- **Reserved Adapter Paths** (`SEGMENTATION_MODEL_PATH`, `CLIP_MODEL_PATH`, `DINO_MODEL_PATH`, `DOCUMENT_ADAPTER`, `DOCUMENT_MODEL_PATH`): Empty by default. Setting a path without a registered, validated adapter in code does not enable AI detection.

## Fail-Closed Behaviour

Because `DEMO_MODE=false` and `GENERATOR_MODEL_PATH` is empty:
- `/api/v1/health/ready` truthfully reports `"ai_detector": "unavailable"`.
- Analysis jobs run all available forensic/metadata/rights/consent/policy checks and report missing AI detection capabilities honestly (resulting in `FLAG` under default regional policies rather than a fake `GO`).
