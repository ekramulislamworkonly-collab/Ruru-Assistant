# Ruru Assistant

**Ruru Assistant** is an AI-powered job discovery, resume optimization, and application management platform.

This repository establishes **Phase 1: Project Foundation**, providing a clean monorepo architecture, containerized PostgreSQL & Redis services, a FastAPI backend with SQLAlchemy and structured error handling/logging, and a modern Next.js + Tailwind CSS + shadcn/ui SaaS dashboard shell with dark/light theme support.

> **100% Free & Open-Source Stack:** Ruru Assistant uses **zero paid services or paid APIs**. All current infrastructure (Next.js, React, FastAPI, SQLAlchemy, PostgreSQL, Redis) and upcoming modules (local open-source LLMs via Ollama, free public job feeds/RSS) are designed to run completely free.
>
> **Current Status (Phase 1 – Phase 12 Complete):**
> - **Phase 1:** Monorepo foundation, PostgreSQL & Redis via Docker Compose, health checks, responsive SaaS layout, dark/light themes.
> - **Phase 2:** User registration, login/logout, Argon2 password hashing, HttpOnly JWT cookie authentication, protected routes, user profile management, password change with token rotation, and Alembic migrations.
> - **Phase 3:** Master Resume Management — PDF (`PyMuPDF`) & DOCX (`python-docx`) upload, validation, original file preservation & download, free local AI (Ollama) / deterministic structured JSON extraction across 11 resume categories, verification flags, editable UI, clean preview, and full version history.
> - **Phase 4:** Job Source Management — Extensible adapter registry (`job_website`, `company_career_page`, `telegram`, `rss_feed`, `other`), full CRUD, enable/disable toggles, monitoring intervals, compliant connection testing (Telegram public `t.me/s/` & Bot API, RSS/Atom XML, official JSON APIs without bypassing CAPTCHAs or login gates), last scan/error telemetry, and dedicated `/sources` UI.
> - **Phase 5:** Automated Job Discovery Engine — Background collection via Celery & Redis (with inline scan fallback when Redis is offline), 13-field extraction, URL + fingerprint duplicate detection, cross-source consolidation preserving original references, configurable scanning intervals, retries with per-source fault isolation, scan logs, and `/jobs` discovery dashboard with search, sorting, and filters.
> - **Phase 6:** AI-Powered Job Matching Engine — OpenAI API integration (`openai` SDK, supporting OpenAI or free OpenAI-compatible local Ollama `/v1` + strict rubric fallback), 9-part Pydantic-validated compatibility analysis, strict anti-inflation/missing-info guards, configurable 10-field filtering preferences, duplicate analysis prevention, controlled retries, PostgreSQL storage, and `/matches` Job Match Analysis UI.
> - **Phase 7:** AI Resume Customization Engine — Job-tailored ATS-friendly resume generation (`ats_classic` & `ats_modern`) strictly grounded in the active verified Master Resume (`customized_resumes` + `customized_resume_versions` isolated from `master_resumes`), strict factual consistency enforcement (never inventing skills/experience/certs/achievements or modifying GPA/dates), keyword alignment, per-section regeneration, manual editing & section reordering, version history + restore, and single-column ATS PDF & DOCX export (`/customized-resumes`).
> - **Phase 8:** AI Cover Letter Generator — Personalized cover letter generation from Candidate Profile, Master Resume projects & experience, and Job Details (`cover_letters` + `cover_letter_versions`), tone customization (`professional`, `enthusiastic`, `concise`, `technical`), anti-fabrication guardrails preventing false prior-company employment claims, inline generation/editing/preview/regeneration directly in Job Details (`/jobs`) and `/cover-letters`, plus PDF & DOCX export.
> - **Phase 9:** Browser-Based Job Application Assistance — Playwright Chromium engine & extensible `ApplicationFormAdapter` architecture (`LocalMockPortalAdapter` tested + `ManualFallbackAdapter` for untested external sites), 8-state lifecycle (`Discovered`, `Analyzed`, `Resume Generated`, `Awaiting Approval`, `Ready to Apply`, `Submitted`, `Failed`, `Confirmation Pending`), form field inspection, PDF resume & cover letter upload, pause on unknown screening questions & legal declarations, explicit user approval enforcement, CAPTCHA & auth-wall detection without bypassing, duplicate application prevention, verification tracking, Manual Application fallback kit, and `/applications` Application Assistance UI with Test Mode.
> - **Phase 10:** Application Tracking System — Centralized application management dashboard (`/applications` + live database-driven metrics on `/`), `application_activity_logs` audit history, notes & manual status transitions (`Awaiting Approval`, `Ready to Apply`, `Submitted`, `Under Review`, `Interview Scheduled`, `Rejected`, `Withdrawn`, `Failed`), Searchable Table & Kanban Tracker with Company/Status/Date filtering, exact submitted Customized Resume PDF/DOCX archive download, and duplicate prevention.
> - **Phase 11:** Email Notification System — Free SMTP integration (`smtplib` supporting Gmail SMTP via App Password or any standard SMTP server via `.env`), 8 configurable notification categories (including Daily Job Discovery Summary & Interview Reminders), HTML/text MIME templates containing company, role, match score, location, URL, status, and dates, per-user category toggles (`notification_preferences`), full PostgreSQL delivery audit trail (`notification_logs`), Celery daily summary task, and `/notifications` Notification Center UI.
> - **Phase 12:** Final Testing, Optimization & Deployment — Security hardening (production JWT secret validation, HTTP security headers & HSTS, clean 422 responses), production `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.prod.yml` (PostgreSQL, Redis, FastAPI, Celery Worker & Beat, Next.js, Caddy HTTPS), full 18-point E2E pipeline tests, and complete operational documentation in `docs/`.

---

## Documentation Guides

- [Installation Guide](./docs/INSTALLATION.md)
- [API Documentation](./docs/API.md)
- [Environment Configuration Guide](./docs/ENVIRONMENT.md)
- [Database Setup & Migrations](./docs/DATABASE.md)
- [Production Deployment & HTTPS Guide](./docs/DEPLOYMENT.md)
- [Troubleshooting Guide](./docs/TROUBLESHOOTING.md)

---

## Monorepo Structure

```text
.
├── backend/                  # FastAPI + SQLAlchemy + Pydantic backend
│   ├── app/
│   │   ├── api/
│   │   │   ├── router.py     # API router aggregation
│   │   │   └── v1/
│   │   │       └── health.py # Health-check endpoint (API + DB + Redis status)
│   │   ├── core/
│   │   │   ├── config.py     # Environment variable management (pydantic-settings)
│   │   │   ├── exceptions.py # Global exception handlers & structured error payloads
│   │   │   └── logging.py    # Structured logging with request IDs
│   │   ├── db/
│   │   │   ├── base.py       # SQLAlchemy DeclarativeBase & TimestampMixin
│   │   │   └── session.py    # Engine, SessionLocal, get_db(), connectivity check
│   │   ├── models/           # SQLAlchemy ORM models (Phase 2+)
│   │   ├── schemas/          # Pydantic request/response schemas
│   │   └── main.py           # FastAPI entry point, CORS, middleware, lifespan
│   ├── tests/
│   │   └── test_health.py    # Health-check API tests
│   ├── .env.example
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/                 # Next.js + React + TypeScript + Tailwind + shadcn/ui
│   ├── src/
│   │   ├── app/              # App Router pages (Dashboard, Jobs, Resumes, Sources, Applications, Notifications, Settings)
│   │   ├── components/
│   │   │   ├── dashboard/    # Dashboard-specific status & overview widgets
│   │   │   ├── layout/       # AppShell, Sidebar, Topbar, ThemeToggle
│   │   │   ├── providers/    # ThemeProvider & app-level providers
│   │   │   ├── shared/       # PageHeader, EmptyState, StatusBadge
│   │   │   └── ui/           # Reusable shadcn/ui primitives
│   │   ├── config/           # Navigation & app metadata configuration
│   │   └── lib/              # API client, error utilities, className helpers
│   └── .env.example
├── docker-compose.yml        # PostgreSQL 16 & Redis 7 services
├── .env.example              # Root environment template
└── README.md
```

---

## Prerequisites

- **Node.js** 20+ and **npm** 10+
- **Python** 3.11+
- **Docker** and **Docker Compose** (for PostgreSQL and Redis)

---

## Quick Start

### One-Click Launcher (Windows)

Double-click [`Start-Ruru.bat`](Start-Ruru.bat) in the project root (or run `.\Start-Ruru.bat` from a terminal). It automatically:
1. Creates `.env` and `frontend/.env.local` from templates if missing.
2. Starts PostgreSQL and Redis via `docker compose up -d` (if Docker is running).
3. Starts the FastAPI backend on `http://localhost:8000` (using Windows Python `.venv`, or WSL Ubuntu as fallback).
4. Starts the Next.js frontend on `http://localhost:3000` and opens your browser.
5. Stops both servers cleanly when you press any key in the launcher window.

### Manual Setup

#### 1. Configure Environment Variables

Copy the environment templates:

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env.local
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
Copy-Item frontend\.env.example frontend\.env.local
```

Review `.env` and adjust credentials or ports if needed. Default values match `docker-compose.yml`:
- PostgreSQL: `localhost:5432` (`ruru` / `ruru_dev_password` / `ruru_assistant`)
- Redis: `localhost:6379`
- Backend API: `http://localhost:8000`
- Frontend App: `http://localhost:3000`

### 2. Start PostgreSQL and Redis

```bash
docker compose up -d
```

Verify both containers are healthy:

```bash
docker compose ps
```

### 3. Start the FastAPI Backend

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment:
- **macOS/Linux:** `source .venv/bin/activate`
- **Windows PowerShell:** `.\.venv\Scripts\Activate.ps1`

Install dependencies, run migrations (when PostgreSQL is running), and start the development server:

```bash
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Verify the backend is running:
- Swagger UI: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/api/v1/health` (or `http://localhost:8000/health`)

Run backend unit tests:

```bash
pytest
```

### 4. Start Celery Worker & Beat Scheduler (Optional — Requires Redis)

To run automated interval-based background job discovery scans:

```bash
cd backend
celery -A app.workers.celery_app worker --loglevel=info
```

In another terminal, start Celery Beat:

```bash
cd backend
celery -A app.workers.celery_app beat --loglevel=info
```

*(Note: Manual **Scan Sources Now** triggers in the Job Discovery UI also run cleanly without Redis running.)*

### 5. Start the Next.js Frontend

In a new terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` in your browser. The **Dashboard** view automatically queries `GET /api/v1/health` on the FastAPI backend and displays live API, PostgreSQL, and Redis configuration statuses.

---

## Implemented Phase 1 Features

- **Monorepo Layout:** Isolated `frontend/` and `backend/` workspaces with root container orchestration.
- **Database & Cache Infrastructure:** Docker Compose configuration for PostgreSQL 16 and Redis 7 with persistent volumes and health checks.
- **FastAPI Backend:**
  - `pydantic-settings` environment variable loading from root `.env` or `backend/.env`.
  - SQLAlchemy 2.0 engine, session dependency (`get_db`), and declarative `Base` with `TimestampMixin`.
  - Live PostgreSQL connection verification (`SELECT 1`) in `/api/v1/health` and `/health`.
  - Configurable `CORSMiddleware`.
  - Request ID middleware and structured logging (console in development, JSON in production).
  - Global exception handlers returning consistent error payloads.
- **Next.js Frontend:**
  - App Router with TypeScript, Tailwind CSS, and shadcn/ui component architecture.
  - Responsive SaaS layout with fixed desktop sidebar, mobile drawer navigation, and top bar.
  - Dark & light theme switching (`next-themes`).
  - Navigation views for **Dashboard**, **Job Discovery**, **Resume Builder**, **Job Sources**, **Application Tracker**, **Notifications**, and **Settings**.
  - Typed API client with structured error handling and live backend health widget.
