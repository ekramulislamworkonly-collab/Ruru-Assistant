# Environment Configuration Guide

Configure environment variables in root `.env` (loaded automatically by FastAPI, Alembic, Celery, and Docker Compose) and `frontend/.env.local`.

---

## Core & Security
| Variable | Default | Description |
|---|---|---|
| `APP_ENV` | `development` | `development`, `staging`, `production`, or `test`. Production rejects insecure default `JWT_SECRET_KEY`. |
| `DEBUG` | `true` | Keep `false` in production. |
| `JWT_SECRET_KEY` | dev key | **Required custom >= 32-char secret in production** (`openssl rand -hex 32`). |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Session JWT lifetime in minutes. |
| `AUTH_COOKIE_SECURE` | `false` | Set `true` behind HTTPS in production. |
| `AUTH_COOKIE_SAMESITE` | `lax` | Cookie SameSite policy (`lax` recommended). |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed browser origins (set to `https://your-domain.com` in production). |

## Database & Redis
| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://ruru:ruru_dev_password@localhost:5432/ruru_assistant` | Primary PostgreSQL connection URL. |
| `DB_AUTO_FALLBACK_SQLITE` | `true` | Falls back to `backend/ruru_dev.db` in development if PostgreSQL is unreachable. Set `false` in production. |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis broker/backend URL for Celery workers & Beat scheduler. |

## AI Providers (Free Local Ollama or OpenAI API)
| Variable | Default | Description |
|---|---|---|
| `AI_PROVIDER` | `ollama` | `ollama` (local free LLM) or `local` (deterministic offline mode). |
| `AI_BASE_URL` | `http://localhost:11434` | Ollama API base URL. |
| `AI_MODEL` | `llama3.2` | Local Ollama model name. |
| `OPENAI_API_KEY` | empty | Optional OpenAI API key. When empty, matching/customization/cover letters use local Ollama or deterministic strict fallback. |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible `/v1` endpoint. |
| `OPENAI_MODEL` | `gpt-4o-mini` | Chat model for matching, tailoring, and cover letters. |
| `OPENAI_MAX_RETRIES` | `3` | Controlled retries on rate limits / transient network failures. |

## Free Email Notifications (SMTP / Gmail App Password)
| Variable | Default | Description |
|---|---|---|
| `SMTP_HOST` | empty | e.g., `smtp.gmail.com` or local MailHog/SMTP relay. When blank, notifications record cleanly as `not_configured`. |
| `SMTP_PORT` | `587` | `587` for STARTTLS (`SMTP_USE_TLS=true`) or `465` for SSL (`SMTP_USE_SSL=true`). |
| `SMTP_USERNAME` | empty | Your Gmail address or SMTP username. |
| `SMTP_PASSWORD` | empty | Gmail **App Password** (16 characters from Google Account Security; never your main password). |
| `SMTP_USE_TLS` | `true` | Enable STARTTLS encryption. |
| `SMTP_USE_SSL` | `false` | Enable implicit TLS/SSL on port 465. |
| `EMAIL_FROM_ADDRESS` | `noreply@ruru.local` | Sender address header. |
| `EMAIL_FROM_NAME` | `Ruru Assistant` | Sender display name. |

## Frontend & Production HTTPS
| Variable | Default | Description |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Public API URL used by browser requests. In production behind Caddy HTTPS, set to `https://your-domain.com`. |
| `RURU_DOMAIN` | `localhost` | Domain served by Caddy reverse proxy (`deploy/Caddyfile`). |
| `ACME_EMAIL` | `admin@example.com` | Email for free Let's Encrypt HTTPS certificates. |
