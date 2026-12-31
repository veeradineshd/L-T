# OPA (Open Policy Agent) Setup & Verification

## Installed Binary

- **Executable**: `backend\bin\opa.exe` (and `backend\.venv\Scripts\opa.exe`)
- **Version**: `1.23.3` (`windows/amd64`, `Rego Version: v1`)
- **Backend Configuration**: `OPA_BINARY=./bin/opa.exe` in `backend/.env`

## Rego Policy Files

All policy files live in `backend/policies/`:
- `policies/india/disclosure.rego` & `policy.yaml`
- `policies/eu/disclosure.rego` & `policy.yaml`
- `policies/us/disclosure.rego` & `policy.yaml`
- `policies/organisation/base.rego` & `policy.yaml`

Verify syntax manually:
```powershell
cd backend
.\bin\opa.exe check .\policies\
```

## CLI vs Server-Mode Integrity Limitations

- **CLI evaluation** (default when `OPA_URL` is empty): The backend invokes `opa eval` directly against local policy files and verifies policy file checksums before and after evaluation.
- **Server mode** (`OPA_URL` set): As documented in V6.1 (`docs/V6_1_VERIFICATION_REPORT.md`), OPA server-mode evaluation is **not** bound to an exposed server policy revision; therefore, server-mode policy integrity cannot be cryptographically verified by the backend. Leave `OPA_URL=` empty to use the verified CLI evaluation path.
