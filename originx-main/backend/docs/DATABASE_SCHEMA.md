# Database schema
UUID primary keys, `created_at`/`updated_at` on all tables, `organisation_id` on organisation-owned tables.
Full DDL: `supabase/migrations/001_schema.sql`; policies: `002_rls.sql`.

- **organisations**: name
- **profiles**: email, full_name
- **assets**: uploaded_by → profiles.id, filename, storage_path, mime, kind, size, sha256, meta, parent_asset_id → assets.id, deleted_at, organisation_id → organisations.id
- **audit_logs**: actor_id, action, target_type, target_id, details, entry_hash, organisation_id → organisations.id
- **consent_records**: person_name, consent_type, scope, valid_from, valid_until, revoked_at, notes, organisation_id → organisations.id
- **integration_configs**: name, kind, config, enabled, organisation_id → organisations.id
- **organisation_members**: user_id → profiles.id, role, organisation_id → organisations.id
- **policy_definitions**: name, region, active, organisation_id → organisations.id
- **provenance_nodes**: node_type, ref_key, label, data, organisation_id → organisations.id
- **rights_assets**: title, owner, licence_status, storage_path, sha256, fingerprint, active, organisation_id → organisations.id
- **analysis_jobs**: asset_id → assets.id, requested_by → profiles.id, status, progress, attempts, cancel_requested, region, context, idempotency_key, error, heartbeat_at, finished_at, organisation_id → organisations.id
- **policy_versions**: policy_id → policy_definitions.id, version, config, checksum, created_by → profiles.id, organisation_id → organisations.id
- **compliance_decisions**: job_id → analysis_jobs.id, asset_id → assets.id, verdict, risk_level, details, organisation_id → organisations.id
- **evidence_records**: job_id → analysis_jobs.id, bundle, digest, signature, public_key, organisation_id → organisations.id
- **module_results**: job_id → analysis_jobs.id, module, status, output, organisation_id → organisations.id
- **provenance_edges**: source_id → provenance_nodes.id, target_id → provenance_nodes.id, relation, job_id → analysis_jobs.id, organisation_id → organisations.id
- **review_records**: decision_id → compliance_decisions.id, reviewer_id → profiles.id, outcome, comments, organisation_id → organisations.id
