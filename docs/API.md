# API Documentation — Ruru Assistant

Base URL: `http://localhost:8000/api/v1` (Interactive OpenAPI/Swagger UI available at `/docs` and `/redoc`).

Authentication uses an `HttpOnly` JWT cookie (`ruru_access_token`) issued by `/auth/register` or `/auth/login`. Private endpoints require a valid authenticated session and strictly scope all data to `current_user.id`.

---

## Health & Meta
- `GET /` — API root metadata (`service`, `version`, `environment`, `health`, `docs`).
- `GET /health` & `GET /api/v1/health` — Live FastAPI, PostgreSQL (`SELECT 1`), and Redis ping check.

## Authentication & User Profile (`/api/v1/auth`, `/api/v1/users`)
- `POST /auth/register` — Create user account (Argon2id hashed password) and issue JWT cookie.
- `POST /auth/login` — Authenticate email + password and issue JWT cookie.
- `POST /auth/logout` — Clear session cookie.
- `GET /users/me` — Fetch authenticated user's profile (`full_name`, `email`, `phone_number`, `location`, `linkedin_url`, `github_url`, `portfolio_url`).
- `PATCH /users/me` — Update profile fields.
- `POST /users/me/change-password` — Verify current password, update Argon2 hash, increment `token_version` (invalidating old sessions), and rotate JWT cookie.

## Master Resume (`/api/v1/master-resume`)
- `GET /master-resume` — Fetch active version, structured JSON (11 sections), verification flags, and version history.
- `POST /master-resume/upload` — Upload PDF (`PyMuPDF`) or DOCX (`python-docx`), extract text, structure into verified JSON (never inventing data), flag uncertain/missing items, and store original file.
- `PUT /master-resume` — Save edited structured JSON & resolved flags as a new immutable version.
- `POST /master-resume/versions/{version_id}/restore` — Restore a previous master resume version as active.
- `GET /master-resume/versions/{version_id}/download` — Download the preserved original uploaded document.

## Job Sources (`/api/v1/job-sources`)
- `GET /job-sources/adapters` — List registered `JobSourceAdapter` types (`job_website`, `company_career_page`, `telegram`, `rss_feed`, `other`) with setup notes.
- `GET /job-sources` — List user's configured sources.
- `POST /job-sources` — Add a new job source (`name`, `url`, `source_type`, `monitoring_interval_minutes`, optional masked `telegram_bot_token`).
- `PUT /job-sources/{source_id}` — Update source settings.
- `PATCH /job-sources/{source_id}/toggle` — Enable or disable monitoring.
- `POST /job-sources/{source_id}/test` — Live compliant connection test (detects & stops on CAPTCHAs/login gates).
- `DELETE /job-sources/{source_id}` — Remove job source.

## Job Discovery (`/api/v1/jobs`)
- `GET /jobs` — Search (`q`), filter (`source_name`, `employment_type`, `location`), sort (`discovered_at`, `title`, `company_name`), and paginate discovered jobs with preserved source references.
- `POST /jobs/scan` — Trigger discovery scan (dispatches to Celery when Redis is up, or runs inline fault-isolated scan per source).
- `GET /jobs/scan-logs` — View recent scan execution & error retry logs.

## AI Job Matching (`/api/v1/matching`)
- `GET /matching/preferences` / `PUT /matching/preferences` — Read or update 10 filtering preferences (titles, industries, locations, remote, entry-level, internship, minimum score, max experience, salary, excluded companies).
- `GET /matching/analyses` — List compatibility analyses with strict `preference_fit` evaluation.
- `POST /matching/run` — Analyze all unanalyzed jobs (or re-analyze with `force_reanalyze=true`) using OpenAI SDK / Ollama `/v1` / rubric fallback without inflating scores.
- `POST /matching/jobs/{job_id}/analyze` — Analyze compatibility for a single discovered job.

## AI Customized Resumes (`/api/v1/customized-resumes`)
- `GET /customized-resumes` — List all job-specific customized resumes.
- `GET /customized-resumes/by-job/{job_id}` — Fetch tailored resume workspace state & versions for a job.
- `POST /customized-resumes/generate` — Generate ATS-friendly tailored resume (`ats_classic` / `ats_modern`) enforcing `enforce_factual_consistency` against active Master Resume.
- `POST /customized-resumes/{resume_id}/regenerate-section` — Regenerate one section (`professional_summary`, `skills`, `work_experience`, `internships`, `projects`) preserving manual edits.
- `PUT /customized-resumes/{resume_id}` — Save manual edits & section ordering (with factual consistency checks).
- `POST /customized-resumes/{resume_id}/versions/{version_id}/restore` — Restore a tailored version.
- `GET /customized-resumes/versions/{version_id}/download?format=pdf|docx` — Export single-column ATS PDF or DOCX.

## AI Cover Letters (`/api/v1/cover-letters`)
- `GET /cover-letters` — List generated cover letters.
- `GET /cover-letters/by-job/{job_id}` — Workspace detail for a job.
- `POST /cover-letters/generate` — Generate cover letter (`professional`, `enthusiastic`, `concise`, `technical`) grounded in profile & Master Resume without false prior-company employment claims.
- `POST /cover-letters/{id}/regenerate` — Regenerate with updated tone or emphasis.
- `PUT /cover-letters/{id}` — Save manual edits (guarded by `enforce_cover_letter_safety`).
- `POST /cover-letters/{id}/versions/{version_id}/restore` — Restore version.
- `GET /cover-letters/versions/{version_id}/download?format=pdf|docx` — Export PDF or DOCX.

## Browser Applications & Tracking (`/api/v1/applications`, `/api/v1/mock-portal`)
- `GET /applications/adapters` — List application adapters (`local_mock_portal` tested vs `manual_fallback`).
- `GET /applications/stats` — Live PostgreSQL metrics for Overview Dashboard & ATS Tracker.
- `GET /applications/pipeline` — Full discovered job pipeline stage overview.
- `GET /applications` — Search (`q`) and filter (`company`, `status`, `date_from`, `date_to`) tracked applications.
- `GET /applications/{id}` — Fetch full tracked application details.
- `POST /applications/prepare` — Open URL in Playwright (or Mock Portal Test Mode), inspect form fields, attach tailored documents, pause at unknown questions & legal declarations (`Awaiting Approval`). Blocks duplicates (`409`).
- `POST /applications/{id}/approve` — Submit user answers + explicit legal declaration sign-offs (`Ready to Apply`).
- `POST /applications/{id}/submit` — Submit via Playwright ONLY after approval (`403` otherwise); verify confirmation -> `Submitted` / `Confirmation Pending` / `Failed`.
- `POST /applications/{id}/manual-submit` — Record manual portal submission & confirmation reference.
- `POST /applications/{id}/confirm` — Verify and finalize `Confirmation Pending` into `Submitted`.
- `PATCH /applications/{id}/status` — Manually transition status (`Awaiting Approval`, `Ready to Apply`, `Submitted`, `Under Review`, `Interview Scheduled`, `Rejected`, `Withdrawn`, `Failed`).
- `PATCH /applications/{id}/notes` — Update notes.
- `GET /applications/{id}/activity` — View chronological `ApplicationActivityLog` history.
- `GET /applications/{id}/resume/download?format=pdf|docx` — Download the exact `CustomizedResumeVersion` submitted with that application.
- `GET /mock-portal/apply/{scenario}` & `POST /mock-portal/submit` — Local HTML test-mode ATS portal.

## Email Notifications (`/api/v1/notifications`)
- `GET /notifications/preferences` & `PUT /notifications/preferences` — Read or update global + 8-category toggles & recipient email.
- `GET /notifications/history` — Audit delivery logs (`sent`, `failed`, `skipped_disabled`, `not_configured`).
- `POST /notifications/test` — Send a test notification email via configured SMTP.
- `POST /notifications/daily-summary` — Trigger Daily Job Discovery Summary digest email.
- `POST /notifications/interview-reminder` — Send an interview reminder linked to an application.
