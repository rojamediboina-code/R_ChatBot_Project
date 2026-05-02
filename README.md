# Amzur AI Chat - Project Scaffold

This repository contains the initial scaffold for:
- Backend: FastAPI (Python)
- Frontend: React + TypeScript + Tailwind CSS (Vite)

No feature code has been implemented yet.

## Project Structure

- backend/: FastAPI backend scaffold
- frontend/: React + TS + Tailwind frontend scaffold
- docs/: project instructions and architecture notes

## Prerequisites

- Python 3.11+
- Node.js 20+
- npm

## Backend Setup

1. Open a terminal in the repository root.
2. Create and activate a virtual environment in backend:

```powershell
py -3.12 -m venv backend/.venv
. .\backend\.venv\Scripts\Activate.ps1
```

3. Install dependencies:

```powershell
# If your terminal is at the repository root:
pip install -r backend/requirements.txt

# If your terminal is already in backend/:
# pip install -r requirements.txt
```

4. Configure environment variables:

```powershell
Copy-Item backend/.env.example backend/.env
```

5. Update backend/.env with your values.

6. Run backend API:

```powershell
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Backend health check:
- http://localhost:8000/health

## Frontend Setup

1. Open a second terminal in repository root.
2. Install frontend dependencies:

```powershell
cd frontend
npm install
```

3. Configure frontend environment variables:

```powershell
Copy-Item .env.example .env
```

4. Start frontend dev server:

```powershell
npm run dev
```

Frontend app:
- http://localhost:5173
- Dev server is pinned to port 5173 (strict) to keep OAuth origins stable.

## Environment Notes

- Frontend API base URL is configured via:
  - VITE_API_BASE_URL (default: http://localhost:8000)
- Frontend Google OAuth settings are configured via:
  - VITE_GOOGLE_CLIENT_ID
  - VITE_GOOGLE_ALLOWED_ORIGINS (default: http://localhost:5173,http://127.0.0.1:5173)
- Backend CORS origins are configured via:
  - CORS_ORIGINS (example: http://localhost:5173)

### Google OAuth Notes

If Google sign-in shows `Error 401: invalid_client` with `no registered origin`,
add your frontend origin to the OAuth web client in Google Cloud Console:

- Authorized JavaScript origins:
  - http://localhost:5173
  - http://127.0.0.1:5173 (only if you access the app with 127.0.0.1)

Google Identity Services (`window.google.accounts.id`) validates browser origin, not backend CORS.

## Quick Start (Two Terminals)

Terminal 1 (backend):

```powershell
. .\backend\.venv\Scripts\Activate.ps1
cd backend
uvicorn app.main:app --reload --port 8000
```

Terminal 2 (frontend):

```powershell
cd frontend
npm install
npm run dev
```
