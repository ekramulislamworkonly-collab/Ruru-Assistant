# Troubleshooting Guide — Ruru Assistant

## 1. Windows PowerShell Blocks `npm` Execution Policy
- **Symptom:** Running `npm` in PowerShell prints `running scripts is disabled on this system`.
- **Fix:** Use `npm.cmd` and `npx.cmd` instead of `npm` / `npx` (`npm.cmd run dev`, `npx.cmd tsc --noEmit`).

## 2. PostgreSQL Offline During Local Development
- **Symptom:** `Database connectivity check failed: connection timeout expired` on `localhost:5432`.
- **Cause:** Docker Desktop / PostgreSQL service is not running locally.
- **Behavior:** In `APP_ENV=development` (`DB_AUTO_FALLBACK_SQLITE=true`), FastAPI automatically creates and uses `backend/ruru_dev.db` SQLite so all UI features and tests still run cleanly. Start `docker compose up -d postgres redis` to switch back to PostgreSQL.

## 3. Cannot Sign In / Register Over `127.0.0.1` vs `localhost`
- **Symptom:** Login succeeds (`200`), but subsequent `/users/me` calls return `401`.
- **Fix:** Keep frontend and `NEXT_PUBLIC_API_URL` on matching hostnames (`localhost` <-> `localhost`). `frontend/src/lib/api/client.ts` aligns `localhost` and `127.0.0.1` automatically when calling the API, and `AUTH_COOKIE_SECURE` must be `false` over plain HTTP (`http://localhost`). Set `AUTH_COOKIE_SECURE=true` only over HTTPS.

## 4. Playwright Browser Launch Error (`Executable doesn't exist`)
- **Symptom:** Preparing an application in Phase 9 fails because Chromium isn't installed.
- **Fix:** Run `backend\.venv\Scripts\playwright.exe install chromium` (or `playwright install --with-deps chromium` on Linux).

## 5. Next.js 16 Turbopack Crash on Node 24 (Windows)
- **Fix:** `frontend/next.config.ts` already configures `experimental.turbopackPluginRuntimeStrategy = "forceWorkerThreads"`. Keep this setting intact on Node 24+ on Windows.

## 6. Email Notifications Stay in `not_configured`
- **Symptom:** Notifications appear in `/notifications` History with `delivery_status = not_configured`.
- **Fix:** Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, and `SMTP_PASSWORD` in root `.env` and restart the FastAPI backend + Celery worker. For Gmail, enable 2-Step Verification and generate an **App Password**.

## 7. Celery Worker Shows Tasks Ignored / Inline Execution Used
- **Behavior:** When Redis (`localhost:6379`) is offline, `POST /api/v1/jobs/scan` executes fault-isolated discovery scans inline (`execution_mode="sync"`). Start Redis (`docker compose up -d redis`), a Celery worker, and Celery Beat for background interval execution.
