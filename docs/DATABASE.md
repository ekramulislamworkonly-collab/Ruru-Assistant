# Database Setup & Migration Guide

Ruru Assistant uses **PostgreSQL 16** with **SQLAlchemy 2.0** and **Alembic** migrations.

## Schema Migrations (`0001` – `0010`)
1. `0001_create_users_table` — `users` (Argon2 credentials & profile fields)
2. `0002_create_master_resumes` — `master_resumes`, `master_resume_versions`
3. `0003_create_job_sources` — `job_sources`
4. `0004_create_job_discovery` — `jobs`, `job_source_links`, `job_scan_logs`
5. `0005_create_job_matching` — `job_matching_preferences`, `job_match_analyses`
6. `0006_create_customized_resumes` — `customized_resumes`, `customized_resume_versions`
7. `0007_create_cover_letters` — `cover_letters`, `cover_letter_versions`
8. `0008_create_job_applications` — `job_applications`
9. `0009_create_application_tracking` — `job_applications.notes`, `match_score_snapshot`, `application_activity_logs`
10. `0010_create_email_notifications` — `notification_preferences`, `notification_logs`

---

## Apply Migrations

Ensure PostgreSQL is running (`docker compose up -d postgres`), then:

```bash
cd backend
alembic upgrade head
```

Verify current schema version:

```bash
alembic current
```

Inspect generated SQL without modifying any database:

```bash
alembic upgrade head --sql
```

---

## Local SQLite Fallback (Development Only)
If PostgreSQL is unreachable and `APP_ENV=development` with `DB_AUTO_FALLBACK_SQLITE=true`, `backend/app/db/session.py` creates tables in `backend/ruru_dev.db`. Always set `DB_AUTO_FALLBACK_SQLITE=false` in production so missing Postgres errors surface immediately.

## PostgreSQL Backup & Restore

```bash
# Backup
docker exec ruru-prod-postgres pg_dump -U ruru -d ruru_assistant > ruru_backup.sql

# Restore
cat ruru_backup.sql | docker exec -i ruru-prod-postgres psql -U ruru -d ruru_assistant
```
