"""Execution order matters: memorization uses rights results and policy uses everything before it."""
from app.modules import (adversarial_robustness, generator_detection, identity_consent, memorization_probe,
                         metadata_forensics, policy_compliance, rights_radar, synthesis_localization)

PIPELINE = [(m.NAME, m.analyse) for m in (
    generator_detection, metadata_forensics, synthesis_localization, rights_radar, identity_consent,
    memorization_probe, adversarial_robustness, policy_compliance)]
