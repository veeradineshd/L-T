-- Row Level Security. The backend's worker uses the service connection; user requests run as `authenticated`.
CREATE OR REPLACE FUNCTION public.has_role(org uuid, roles text[] DEFAULT NULL) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT EXISTS (SELECT 1 FROM organisation_members m WHERE m.organisation_id = org AND m.user_id = auth.uid()
    AND (roles IS NULL OR m.role = 'administrator' OR m.role = ANY(roles)));
$$;

GRANT USAGE ON SCHEMA public TO authenticated;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated;

ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE organisations ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON profiles, organisations TO authenticated;
CREATE POLICY profiles_read ON profiles FOR SELECT TO authenticated USING (id = auth.uid() OR EXISTS
  (SELECT 1 FROM organisation_members m WHERE m.user_id = profiles.id AND has_role(m.organisation_id)));
CREATE POLICY orgs_read ON organisations FOR SELECT TO authenticated USING (has_role(id));

ALTER TABLE assets ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON assets TO authenticated;
CREATE POLICY assets_read ON assets FOR SELECT TO authenticated USING (has_role(organisation_id));
GRANT INSERT, UPDATE, DELETE ON assets TO authenticated;
CREATE POLICY assets_insert ON assets FOR INSERT TO authenticated WITH CHECK (has_role(organisation_id, ARRAY['analyst','publisher']::text[]));
CREATE POLICY assets_update ON assets FOR UPDATE TO authenticated USING (has_role(organisation_id, ARRAY['analyst','publisher']::text[])) WITH CHECK (has_role(organisation_id, ARRAY['analyst','publisher']::text[]));
CREATE POLICY assets_delete ON assets FOR DELETE TO authenticated USING (has_role(organisation_id, ARRAY['analyst','publisher']::text[]));

ALTER TABLE analysis_jobs ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON analysis_jobs TO authenticated;
CREATE POLICY analysis_jobs_read ON analysis_jobs FOR SELECT TO authenticated USING (has_role(organisation_id));
GRANT INSERT, UPDATE, DELETE ON analysis_jobs TO authenticated;
CREATE POLICY analysis_jobs_insert ON analysis_jobs FOR INSERT TO authenticated WITH CHECK (has_role(organisation_id, ARRAY['analyst']::text[]));
CREATE POLICY analysis_jobs_update ON analysis_jobs FOR UPDATE TO authenticated USING (has_role(organisation_id, ARRAY['analyst']::text[])) WITH CHECK (has_role(organisation_id, ARRAY['analyst']::text[]));
CREATE POLICY analysis_jobs_delete ON analysis_jobs FOR DELETE TO authenticated USING (has_role(organisation_id, ARRAY['analyst']::text[]));

ALTER TABLE module_results ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON module_results TO authenticated;
CREATE POLICY module_results_read ON module_results FOR SELECT TO authenticated USING (has_role(organisation_id));

ALTER TABLE provenance_nodes ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON provenance_nodes TO authenticated;
CREATE POLICY provenance_nodes_read ON provenance_nodes FOR SELECT TO authenticated USING (has_role(organisation_id));
GRANT INSERT, UPDATE, DELETE ON provenance_nodes TO authenticated;
CREATE POLICY provenance_nodes_insert ON provenance_nodes FOR INSERT TO authenticated WITH CHECK (has_role(organisation_id, ARRAY['publisher']::text[]));
CREATE POLICY provenance_nodes_update ON provenance_nodes FOR UPDATE TO authenticated USING (has_role(organisation_id, ARRAY['publisher']::text[])) WITH CHECK (has_role(organisation_id, ARRAY['publisher']::text[]));
CREATE POLICY provenance_nodes_delete ON provenance_nodes FOR DELETE TO authenticated USING (has_role(organisation_id, ARRAY['publisher']::text[]));

ALTER TABLE provenance_edges ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON provenance_edges TO authenticated;
CREATE POLICY provenance_edges_read ON provenance_edges FOR SELECT TO authenticated USING (has_role(organisation_id));
GRANT INSERT, UPDATE, DELETE ON provenance_edges TO authenticated;
CREATE POLICY provenance_edges_insert ON provenance_edges FOR INSERT TO authenticated WITH CHECK (has_role(organisation_id, ARRAY['publisher']::text[]));
CREATE POLICY provenance_edges_update ON provenance_edges FOR UPDATE TO authenticated USING (has_role(organisation_id, ARRAY['publisher']::text[])) WITH CHECK (has_role(organisation_id, ARRAY['publisher']::text[]));
CREATE POLICY provenance_edges_delete ON provenance_edges FOR DELETE TO authenticated USING (has_role(organisation_id, ARRAY['publisher']::text[]));

ALTER TABLE rights_assets ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON rights_assets TO authenticated;
CREATE POLICY rights_assets_read ON rights_assets FOR SELECT TO authenticated USING (has_role(organisation_id));
GRANT INSERT, UPDATE, DELETE ON rights_assets TO authenticated;
CREATE POLICY rights_assets_insert ON rights_assets FOR INSERT TO authenticated WITH CHECK (has_role(organisation_id, ARRAY['analyst']::text[]));
CREATE POLICY rights_assets_update ON rights_assets FOR UPDATE TO authenticated USING (has_role(organisation_id, ARRAY['analyst']::text[])) WITH CHECK (has_role(organisation_id, ARRAY['analyst']::text[]));
CREATE POLICY rights_assets_delete ON rights_assets FOR DELETE TO authenticated USING (has_role(organisation_id, ARRAY['analyst']::text[]));

ALTER TABLE consent_records ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON consent_records TO authenticated;
CREATE POLICY consent_records_read ON consent_records FOR SELECT TO authenticated USING (has_role(organisation_id));
GRANT INSERT, UPDATE, DELETE ON consent_records TO authenticated;
CREATE POLICY consent_records_insert ON consent_records FOR INSERT TO authenticated WITH CHECK (has_role(organisation_id, ARRAY['analyst']::text[]));
CREATE POLICY consent_records_update ON consent_records FOR UPDATE TO authenticated USING (has_role(organisation_id, ARRAY['analyst']::text[])) WITH CHECK (has_role(organisation_id, ARRAY['analyst']::text[]));
CREATE POLICY consent_records_delete ON consent_records FOR DELETE TO authenticated USING (has_role(organisation_id, ARRAY['analyst']::text[]));

ALTER TABLE policy_definitions ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON policy_definitions TO authenticated;
CREATE POLICY policy_definitions_read ON policy_definitions FOR SELECT TO authenticated USING (has_role(organisation_id));
GRANT INSERT, UPDATE, DELETE ON policy_definitions TO authenticated;
CREATE POLICY policy_definitions_insert ON policy_definitions FOR INSERT TO authenticated WITH CHECK (has_role(organisation_id, ARRAY[]::text[]));
CREATE POLICY policy_definitions_update ON policy_definitions FOR UPDATE TO authenticated USING (has_role(organisation_id, ARRAY[]::text[])) WITH CHECK (has_role(organisation_id, ARRAY[]::text[]));
CREATE POLICY policy_definitions_delete ON policy_definitions FOR DELETE TO authenticated USING (has_role(organisation_id, ARRAY[]::text[]));

ALTER TABLE policy_versions ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON policy_versions TO authenticated;
CREATE POLICY policy_versions_read ON policy_versions FOR SELECT TO authenticated USING (has_role(organisation_id));
GRANT INSERT, UPDATE, DELETE ON policy_versions TO authenticated;
CREATE POLICY policy_versions_insert ON policy_versions FOR INSERT TO authenticated WITH CHECK (has_role(organisation_id, ARRAY[]::text[]));
CREATE POLICY policy_versions_update ON policy_versions FOR UPDATE TO authenticated USING (has_role(organisation_id, ARRAY[]::text[])) WITH CHECK (has_role(organisation_id, ARRAY[]::text[]));
CREATE POLICY policy_versions_delete ON policy_versions FOR DELETE TO authenticated USING (has_role(organisation_id, ARRAY[]::text[]));

ALTER TABLE compliance_decisions ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON compliance_decisions TO authenticated;
CREATE POLICY compliance_decisions_read ON compliance_decisions FOR SELECT TO authenticated USING (has_role(organisation_id));

ALTER TABLE evidence_records ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON evidence_records TO authenticated;
CREATE POLICY evidence_records_read ON evidence_records FOR SELECT TO authenticated USING (has_role(organisation_id));

ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON audit_logs TO authenticated;
CREATE POLICY audit_logs_read ON audit_logs FOR SELECT TO authenticated USING (has_role(organisation_id));

ALTER TABLE review_records ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON review_records TO authenticated;
CREATE POLICY review_records_read ON review_records FOR SELECT TO authenticated USING (has_role(organisation_id));
GRANT INSERT, UPDATE, DELETE ON review_records TO authenticated;
CREATE POLICY review_records_insert ON review_records FOR INSERT TO authenticated WITH CHECK (has_role(organisation_id, ARRAY['reviewer']::text[]));
CREATE POLICY review_records_update ON review_records FOR UPDATE TO authenticated USING (has_role(organisation_id, ARRAY['reviewer']::text[])) WITH CHECK (has_role(organisation_id, ARRAY['reviewer']::text[]));
CREATE POLICY review_records_delete ON review_records FOR DELETE TO authenticated USING (has_role(organisation_id, ARRAY['reviewer']::text[]));

ALTER TABLE integration_configs ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON integration_configs TO authenticated;
CREATE POLICY integration_configs_read ON integration_configs FOR SELECT TO authenticated USING (has_role(organisation_id));
GRANT INSERT, UPDATE, DELETE ON integration_configs TO authenticated;
CREATE POLICY integration_configs_insert ON integration_configs FOR INSERT TO authenticated WITH CHECK (has_role(organisation_id, ARRAY[]::text[]));
CREATE POLICY integration_configs_update ON integration_configs FOR UPDATE TO authenticated USING (has_role(organisation_id, ARRAY[]::text[])) WITH CHECK (has_role(organisation_id, ARRAY[]::text[]));
CREATE POLICY integration_configs_delete ON integration_configs FOR DELETE TO authenticated USING (has_role(organisation_id, ARRAY[]::text[]));

ALTER TABLE organisation_members ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON organisation_members TO authenticated;
CREATE POLICY organisation_members_read ON organisation_members FOR SELECT TO authenticated USING (has_role(organisation_id));
GRANT INSERT, UPDATE, DELETE ON organisation_members TO authenticated;
CREATE POLICY organisation_members_insert ON organisation_members FOR INSERT TO authenticated WITH CHECK (has_role(organisation_id, ARRAY[]::text[]));
CREATE POLICY organisation_members_update ON organisation_members FOR UPDATE TO authenticated USING (has_role(organisation_id, ARRAY[]::text[])) WITH CHECK (has_role(organisation_id, ARRAY[]::text[]));
CREATE POLICY organisation_members_delete ON organisation_members FOR DELETE TO authenticated USING (has_role(organisation_id, ARRAY[]::text[]));

GRANT INSERT ON audit_logs TO authenticated;
CREATE POLICY audit_logs_insert ON audit_logs FOR INSERT TO authenticated
  WITH CHECK (has_role(organisation_id) AND actor_id = auth.uid());

CREATE OR REPLACE FUNCTION public.forbid_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$;
CREATE TRIGGER audit_logs_append_only BEFORE UPDATE OR DELETE ON audit_logs FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER evidence_records_append_only BEFORE UPDATE OR DELETE ON evidence_records FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER compliance_decisions_append_only BEFORE UPDATE OR DELETE ON compliance_decisions FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER review_records_append_only BEFORE UPDATE OR DELETE ON review_records FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER policy_versions_append_only BEFORE UPDATE OR DELETE ON policy_versions FOR EACH ROW EXECUTE FUNCTION forbid_change();
