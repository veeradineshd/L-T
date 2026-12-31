# Dependency Installation & Persistence

## Python Backend Environment (`backend\.venv`)

- **Interpreter**: Python `3.10.11` (`C:\Users\Admin\AppData\Local\Programs\Python\Python310\python.exe`)
- **Virtual environment**: `E:\Downloads\originx\backend\.venv`
- **Source requirements**: `backend\requirements.txt`
- **Pinned lockfile**: `backend\requirements.lock.txt` (generated via `pip freeze`)

Installed core packages verified via import and test execution:
- `fastapi==0.162.5`, `uvicorn==0.54.0`, `starlette==1.7.0`
- `sqlalchemy==2.0.59`, `alembic==1.20.1`, `psycopg==3.3.11`, `psycopg-binary==3.3.11`
- `pydantic==2.14.4`, `pydantic-settings==2.15.0`, `email-validator==2.4.0`
- `supabase==2.33.0`, `pyjwt==2.15.1`, `cryptography==51.0.1`
- `pillow==12.3.0`, `opencv-python-headless==4.14.0.94`, `numpy==2.2.6`
- `imagehash==5.0.3`, `faiss-cpu==1.16.1`, `scipy==1.15.3`
- `librosa==0.11.0`, `soundfile==0.14.0`, `networkx==3.4.2`
- `pypdf==7.4.2`, `reportlab==5.1.0`, `pyyaml==6.0.5`
- `httpx==0.28.1`, `pytest==9.2.0`

Reproduce on another machine:
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Node.js / React Frontend Environment

- **Node.js**: `v25.8.0`, **npm**: `11.11.0`
- **Lockfile**: `package-lock.json`
- **Packages**: `react@18.3.1`, `react-dom@18.3.1`, `react-router-dom@6.28.0`, `recharts@2.13.0`, `@xyflow/react@12.3.0`, `lucide-react@0.460.0`, `jspdf@4.0.0`, `vite@6.0.0`, `tailwindcss@4.0.0`, `@tailwindcss/vite@4.0.0`, `@vitejs/plugin-react@4.3.0`.

Reproduce:
```powershell
npm ci
```

*Note: Local dependencies are persistent within this workspace (`backend\.venv\` and `node_modules\`) on this machine and are excluded from git/source archives via `.gitignore`.*
