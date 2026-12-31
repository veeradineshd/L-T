# API Integration Reference

All frontend requests go through `src/api.js` targeting `VITE_API_BASE_URL` (`http://localhost:8000/api/v1`), attaching `Authorization: Bearer <access_token>` and `X-Organisation-Id: <org_id>`, with automatic `POST /auth/refresh` on `401` and `ox:expired` session cleanup.

| Frontend Feature | Backend Endpoint(s) |
|---|---|
| Login / Register / Logout / Recover / Profile | `POST /auth/login`, `POST /auth/register`, `POST /auth/logout`, `POST /auth/recover`, `GET /auth/me` |
| Backend & Capability Health | `GET /health`, `GET /health/ready` |
| Dashboard Totals, Verdicts & Module Status | `GET /analysis`, `GET /assets`, `GET /analysis/{id}/results`, `GET /health/ready` |
| Media Upload (with XHR progress) & Analysis | `POST /assets/upload`, `POST /analysis`, `GET /analysis/{id}/status`, `POST /analysis/{id}/cancel` |
| Report, Modules, Evidence Verify & Download | `GET /analysis/{id}/results`, `GET /evidence/{id}`, `POST /evidence/{id}/verify`, `GET /evidence/{id}/download` |
| Reviews & Publication Gate | `GET /reviews`, `POST /reviews`, `POST /provenance/{asset_id}/publish` |
| Rights Vault | `GET /rights`, `POST /rights`, `PUT /rights/{id}`, `DELETE /rights/{id}` |
| Consent Manager | `GET /consent`, `POST /consent`, `PUT /consent/{id}`, `POST /consent/{id}/revoke` |
| Policy Management & Dry-Run | `GET /policies`, `GET /policies/{id}`, `POST /policies`, `POST /policies/{id}/evaluate` |
| Provenance Graph & Lineage | `GET /provenance/{asset_id}`, `GET /provenance/{asset_id}/history` |
| Organisation Members (Admin) | `GET /users`, `POST /users`, `PUT /users/{id}`, `DELETE /users/{id}` |

## Reliability & Error Handling

- Network errors, `401` expired sessions, `413` oversized files, `415`/`422` validation errors, `403` role restrictions, and `503` unconfigured Supabase states display explicit UI errors and never convert failures into `GO` verdicts or infinite spinners.
