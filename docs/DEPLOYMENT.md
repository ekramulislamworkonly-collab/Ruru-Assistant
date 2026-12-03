# Production Deployment Guide — Ruru Assistant

Choose between **Option A (Free Cloud: Vercel + Render + Neon + Upstash — Zero Credit Card)** or **Option B (Self-Hosted Docker Compose + Caddy HTTPS)**.

---

## Option A: Free Cloud Stack (Vercel + Render Free + Neon + Upstash, \$0/mo)

### Step 1: Push Your Code to GitHub
Push this repository to a private or public GitHub repository.

### Step 2: Create Free PostgreSQL on Neon
1. Sign up at [neon.tech](https://neon.tech) (no credit card required) and create a project.
2. Copy the **Pooled connection string** (`postgresql://...`).

### Step 3: Create Free Redis on Upstash
1. Sign up at [upstash.com](https://upstash.com) (no credit card required) and create a Redis database.
2. Copy the `rediss://...` Redis URL.

### Step 4: Deploy Backend (FastAPI + Playwright) on Render
This repo includes `render.yaml` cleanly configured for Render's Free Docker Web Service:
1. Sign up at [render.com](https://render.com) -> **New** -> **Blueprint**.
2. Connect your GitHub repository — Render reads `render.yaml` automatically (`backend/Dockerfile`, Playwright Chromium, auto `alembic upgrade head`, single low-memory worker).
3. Fill in the prompted secrets:
   - `DATABASE_URL` -> your **Neon** PostgreSQL string
   - `REDIS_URL` -> your **Upstash** `rediss://...` string
   - `CORS_ORIGINS` -> temporarily `https://localhost`, then update to your Vercel URL once Step 5 finishes!
   - Optional free Gmail SMTP (`SMTP_HOST=smtp.gmail.com`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `EMAIL_FROM_ADDRESS`)
4. Copy your deployed Render URL (e.g., `https://ruru-assistant-api.onrender.com`).

### Step 5: Deploy Frontend (Next.js) on Vercel
1. Sign up at [vercel.com](https://vercel.com) -> **Add New Project** -> select your GitHub repository.
2. Set **Root Directory** to `frontend`.
3. Add Environment Variable:
   - `NEXT_PUBLIC_API_URL` = `https://ruru-assistant-api.onrender.com` *(exact Render URL, no trailing slash)*
   - `NEXT_PUBLIC_APP_NAME` = `Ruru Assistant`
4. Click **Deploy** and copy your live Vercel domain (e.g., `https://ruru-assistant.vercel.app`).

### Step 6: Connect Vercel <-> Render CORS
1. Go back to your Render service -> **Environment** -> set `CORS_ORIGINS` = `https://ruru-assistant.vercel.app` (no trailing slash).
2. Confirm `AUTH_COOKIE_SECURE=true` and `AUTH_COOKIE_SAMESITE=none` (already defaulted in `render.yaml`) so authenticated cookies work across Vercel and Render over HTTPS.

*(Optional: Use a free ping service like cron-job.org to hit `https://ruru-assistant-api.onrender.com/api/v1/health` every 10 minutes if you want to avoid 30–50s free-tier cold starts during active job searches.)*

---

## Option B: All-in-One Docker Compose + Caddy HTTPS (Oracle Cloud Always Free VM or Any VPS)

Ruru Assistant includes a full container stack in `docker-compose.prod.yml`:
1. **PostgreSQL 16** (`postgres`) — persistent volume `ruru_prod_postgres_data`
2. **Redis 7** (`redis`) — AOF persistence `ruru_prod_redis_data`
3. **FastAPI + Playwright** (`backend`) — runs `alembic upgrade head` automatically via `docker-entrypoint.sh` when `RUN_MIGRATIONS=true`, serves uvicorn with HTTP security headers & HSTS
4. **Celery Worker** (`celery-worker`) — executes scheduled job source scans and retries
5. **Celery Beat** (`celery-beat`) — persistent background scheduler (`dispatch_due_source_scans` every 60s + `send_daily_summaries_task` every 24h)
6. **Next.js 16 Production Server** (`frontend`) — optimized multi-stage build
7. **Caddy 2 HTTPS Reverse Proxy** (`caddy`) — automatic free TLS certificates via Let's Encrypt (`deploy/Caddyfile`)

```bash
cp .env.example .env
# Edit POSTGRES_PASSWORD, JWT_SECRET_KEY (openssl rand -hex 32), RURU_DOMAIN, PUBLIC_ORIGIN, CORS_ORIGINS
docker compose -f docker-compose.prod.yml up -d --build
```
