from __future__ import annotations

from datetime import datetime, timezone
from typing import List

from app.core.config import get_settings
from app.core.logging import get_logger
from app.database.connection import SessionLocal
from app.database.models import (
    AnalysisJob,
    Asset,
    ModuleFinding,
    PolicyDefinition,
    PolicyEvaluation,
)
from app.graph.provenance_engine import add_edge, add_node
from app.modules.adversarial_robustness.tester import run_adversarial_robustness
from app.modules.base import ModuleResult
from app.modules.generator_detection.detector import run_generator_detection
from app.modules.identity_consent.verifier import run_identity_consent
from app.modules.memorization_probe.probe import run_memorization_probe
from app.modules.metadata_forensics.analyzer import run_metadata_forensics
from app.modules.policy_compliance.engine import evaluate_policy_rules
from app.modules.rights_radar.radar import run_rights_radar
from app.modules.synthesis_localization.localizer import run_synthesis_localization
from app.services.audit_service import record_audit
from app.services.decision_service import compute_compliance_decision
from app.services.evidence_service import generate_evidence_bundle
from app.services.policy_service import ensure_default_policies
from app.utils.file_validation import safe_resolve_storage_path

logger = get_logger("analysis_worker")


def execute_analysis_job(job_id: str) -> None:
    """Run all 8 compliance modules, policy engine, decision engine, provenance graph, and evidence signing."""
    db = SessionLocal()
    settings = get_settings()
    try:
        job = db.query(AnalysisJob).filter(AnalysisJob.id == job_id).first()
        if not job or job.status == "cancelled":
            return

        asset = db.query(Asset).filter(Asset.id == job.asset_id, Asset.org_id == job.org_id).first()
        if not asset:
            job.status = "failed"
            job.error_message = "Associated asset not found."
            db.commit()
            return

        job.status = "processing"
        job.progress = 10
        job.started_at = datetime.now(timezone.utc)
        db.commit()

        file_path = safe_resolve_storage_path(settings.storage_path, asset.storage_key)

        results: List[ModuleResult] = []

        # Module 1: Generator family detection
        results.append(run_generator_detection(file_path, asset.media_type))
        job.progress = 25
        db.commit()

        # Module 2: Metadata forensics
        meta_res = run_metadata_forensics(file_path, asset.media_type, asset.content_type)
        results.append(meta_res)
        job.progress = 40
        db.commit()

        # Module 3: Synthesis localization
        results.append(run_synthesis_localization(file_path, asset.media_type))
        job.progress = 52
        db.commit()

        # Module 4: Rights Radar
        rights_res = run_rights_radar(db, job.org_id, asset.sha256, asset.phash)
        results.append(rights_res)
        job.progress = 64
        db.commit()

        # Module 5: Identity & Consent
        consent_res = run_identity_consent(db, job.org_id, asset.id, job.intended_use)
        results.append(consent_res)
        job.progress = 74
        db.commit()

        # Module 6: Memorization Probe
        mem_res = run_memorization_probe(rights_res.details)
        results.append(mem_res)
        job.progress = 82
        db.commit()

        # Module 8: Adversarial Robustness
        rob_res = run_adversarial_robustness(file_path, asset.media_type)
        results.append(rob_res)
        job.progress = 88
        db.commit()

        # Persist findings
        for r in results:
            db.add(
                ModuleFinding(
                    org_id=job.org_id,
                    analysis_id=job.id,
                    module_name=r.module_name,
                    status=r.status,
                    severity=r.severity,
                    confidence=r.confidence,
                    model_id=r.model_id,
                    model_version=r.model_version,
                    method=r.method,
                    summary=r.summary,
                    details=r.details,
                )
            )
        db.flush()

        # Module 7: Policy-as-Code Evaluation
        ensure_default_policies(db, job.org_id)
        policy = (
            db.query(PolicyDefinition)
            .filter(
                PolicyDefinition.org_id == job.org_id,
                PolicyDefinition.region == job.region,
                PolicyDefinition.is_active.is_(True),
            )
            .first()
        )
        if not policy:
            policy = (
                db.query(PolicyDefinition)
                .filter(PolicyDefinition.org_id == job.org_id, PolicyDefinition.is_active.is_(True))
                .first()
            )

        facts = {
            "media_type": asset.media_type,
            "intended_use": job.intended_use,
            "metadata_forensics": {"status": meta_res.status},
            "rights_radar": {
                "protected_hits_count": rights_res.details.get("protected_hits_count", 0),
                "exact_matches_count": len(rights_res.details.get("exact_matches", [])),
            },
            "identity_consent": {
                "scope_mismatch_count": len(consent_res.details.get("scope_mismatches", [])),
                "active_count": len(consent_res.details.get("active_consents", [])),
            },
        }

        if policy:
            p_outcome, p_violations, p_warnings, p_engine = evaluate_policy_rules(
                policy.rules, facts, policy.rego_source
            )
            policy_version = f"{policy.code}@{policy.version}"
            policy_checksum = policy.checksum
            db.add(
                PolicyEvaluation(
                    org_id=job.org_id,
                    policy_id=policy.id,
                    analysis_id=job.id,
                    outcome=p_outcome,
                    violations=p_violations,
                    warnings=p_warnings,
                    facts=facts,
                    policy_checksum=policy.checksum,
                    engine=p_engine,
                )
            )
            db.flush()
        else:
            p_outcome, p_violations, p_warnings = "FLAG", [], [{"message": "No active policy found"}]
            policy_version = "none"
            policy_checksum = ""

        # Centralized Decision Engine
        decision = compute_compliance_decision(
            [r.to_dict() for r in results],
            p_outcome,
            p_violations,
            p_warnings,
            policy_version,
        )

        job.decision = decision.decision
        job.decision_reason = decision.reason
        job.decision_details = decision.details
        job.policy_version = decision.policy_version
        job.status = "completed"
        job.progress = 95
        job.completed_at = datetime.now(timezone.utc)
        asset.status = f"analyzed:{decision.decision}"
        db.flush()

        # Provenance Graph nodes & edges
        asset_node = add_node(
            db,
            org_id=job.org_id,
            asset_id=asset.id,
            node_type="asset",
            label=f"Asset: {asset.filename}",
            metadata={"sha256": asset.sha256, "media_type": asset.media_type},
        )
        analysis_node = add_node(
            db,
            org_id=job.org_id,
            asset_id=asset.id,
            node_type="analysis",
            label=f"Analysis ({decision.decision})",
            metadata={"analysis_id": job.id, "policy_version": policy_version},
        )
        add_edge(
            db,
            org_id=job.org_id,
            asset_id=asset.id,
            source_id=asset_node.id,
            target_id=analysis_node.id,
            relationship="ANALYZED_BY",
            evidence_ref=job.id,
        )
        for r in results:
            mn = add_node(
                db,
                org_id=job.org_id,
                asset_id=asset.id,
                node_type="module_finding",
                label=f"{r.module_name}: {r.status}",
                metadata={"severity": r.severity, "method": r.method},
            )
            add_edge(
                db,
                org_id=job.org_id,
                asset_id=asset.id,
                source_id=analysis_node.id,
                target_id=mn.id,
                relationship="PRODUCED_FINDING",
                evidence_ref=job.id,
            )

        # Signed Evidence Bundle
        bundle = generate_evidence_bundle(
            db, org_id=job.org_id, job=job, asset=asset, policy_checksum=policy_checksum
        )
        ev_node = add_node(
            db,
            org_id=job.org_id,
            asset_id=asset.id,
            node_type="evidence",
            label="Signed Evidence Bundle (Ed25519)",
            metadata={"digest_sha256": bundle.digest_sha256},
        )
        add_edge(
            db,
            org_id=job.org_id,
            asset_id=asset.id,
            source_id=analysis_node.id,
            target_id=ev_node.id,
            relationship="ATTESTED_BY",
            evidence_ref=bundle.id,
        )

        record_audit(
            db,
            org_id=job.org_id,
            actor_id=job.created_by,
            action="analysis.completed",
            resource_type="analysis",
            resource_id=job.id,
            details={"decision": decision.decision, "policy_version": policy_version},
        )

        job.progress = 100
        db.commit()
    except Exception as exc:
        logger.exception("Analysis job %s failed", job_id)
        db.rollback()
        try:
            job = db.query(AnalysisJob).filter(AnalysisJob.id == job_id).first()
            if job:
                job.status = "failed"
                job.error_message = str(exc)
                db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()
