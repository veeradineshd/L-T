# Supabase setup
1. Create a project. Copy the project URL, the anon/publishable key and the service-role/secret key.
2. Copy the Postgres connection string (session pooler) into `DATABASE_URL`.
3. Create the schema, either with `alembic upgrade head`, or by running in the SQL editor, in order:
   `supabase/migrations/001_schema.sql`, `002_rls.sql`, `003_supabase.sql`. Use one method, not both.
4. Confirm that the buckets `originx-media` and `originx-evidence` exist and are **private**.
5. Authentication > Providers: enable Email. Set the site URL and the password reset redirect URL.
6. Signing keys: asymmetric (ES256/RS256) keys are verified through JWKS. For legacy HS256, set `SUPABASE_JWT_SECRET`.
7. Register the first user with `POST /api/v1/auth/register`; they become administrator of a new organisation.

Never put the service-role/secret key or `DATABASE_URL` in the frontend.
