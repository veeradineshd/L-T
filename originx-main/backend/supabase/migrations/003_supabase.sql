-- Supabase-only objects: private buckets and Realtime. No storage policies are created,
-- so clients cannot read buckets directly; the backend issues short-lived signed URLs.
INSERT INTO storage.buckets (id, name, public) VALUES
  ('originx-media', 'originx-media', false), ('originx-evidence', 'originx-evidence', false)
ON CONFLICT (id) DO UPDATE SET public = false;

ALTER PUBLICATION supabase_realtime ADD TABLE analysis_jobs, module_results;
