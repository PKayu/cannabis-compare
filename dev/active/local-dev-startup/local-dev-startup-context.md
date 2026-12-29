# Local Development Startup Context

- Created: 2026-09-25
- Last Updated: 2026-09-25
- Status: Complete

## Current State

- Repository instructions identify FastAPI on port 8000.
- `frontend/package.json` defines `npm run dev` as Next.js on port 4002.
- The legacy `scripts/start-dev.bat` prints port 3000 and launches `python run_server.py`, so it is not being used.
- Initial port check found no listener on 8000 or 4002.

## Resolution

- Frontend started with `npm run dev` and responds at `http://localhost:4002`.
- Backend started with Uvicorn on `http://127.0.0.1:8000` using a process-level `DEBUG=false` override because `backend/.env` contains invalid `DEBUG=release`.
- Existing local SQLite DB had only `alembic_version` and `apscheduler_jobs`; `Base.metadata.create_all()` created the 12 application tables required by startup.
- Backend health check passed: `GET /health` returned HTTP 200.
- Startup logs include only a missed scheduled-job notice; no application startup failure remains.

## Final Verification

- Backend is running at `http://127.0.0.1:8000`; `GET /health` returned HTTP 200.
- Frontend is running at `http://localhost:4002`; the root page returned HTTP 200.
- Backend was launched with a process-level `DEBUG=false` override because `backend/.env` contains invalid `DEBUG=release`.
- A temporary diagnostic backend on port 8001 was stopped after the intended port 8000 became available.
