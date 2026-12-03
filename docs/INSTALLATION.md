# Installation Guide — Ruru Assistant

## Prerequisites
- **Python:** 3.11+
- **Node.js:** 20+ (Next.js 16 + Turbopack; `next.config.ts` enables `turbopackPluginRuntimeStrategy: "forceWorkerThreads"` for Node 24+ on Windows)
- **PostgreSQL 16 & Redis 7** (via Docker Compose or native services; in `development` mode, FastAPI automatically falls back to local `backend/ruru_dev.db` SQLite if PostgreSQL is offline)
- **Git** & optional **Docker Desktop / Docker Engine + Compose v2**

---

## 1. Clone & Configure Environment

```bash
cp .env.example .env
cp .env.example backend/.env
```

Create `frontend/.env.local`:

```env
NEXT_PUBLIC_APP_NAME=Ruru Assistant
NEXT_PUBLIC_API_URL=http://localhost:8000
```

See [ENVIRONMENT.md](./ENVIRONMENT.md) for all optional AI, Telegram, and SMTP settings.

---

## 2. Backend Setup (Python + Playwright)

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment:
- **Windows PowerShell:** `.\.venv\Scripts\Activate.ps1`
- **macOS / Linux:** `source .venv/bin/activate`

Install dependencies and Chromium for Phase 9 Playwright browser automation:

```bash
pip install --upgrade pip
pip install -e ".[dev]"
playwright install chromium
```

*(On Linux headless servers, also install system libraries via `playwright install-deps chromium`.)*

---

## 3. Infrastructure & Database Migrations

If Docker is available:

```bash
docker compose up -d postgres redis
cd backend
alembic upgrade head
```

*(If running in local `development` mode without PostgreSQL, tables initialize automatically in `backend/ruru_dev.db` on FastAPI startup.)*

---

## 4. Frontend Setup (Next.js)

```bash
cd frontend
npm install
```

---

## 5. One-Click Start (Windows) or Manual Run

- **Windows Launcher:** Double-click `Start-Ruru.bat` or run `Start-Ruru.bat --smoke-test`
- **Manual Backend:** `cd backend && uvicorn app.main:app --reload --port 8000`
- **Manual Celery Worker & Beat (with Redis):**
  - `cd backend && celery -A app.workers.celery_app worker --loglevel=info`
  - `cd backend && celery -A app.workers.celery_app beat --loglevel=info`
- **Manual Frontend:** `cd frontend && npm run dev`

Visit `http://localhost:3000`.
