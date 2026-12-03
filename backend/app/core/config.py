from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Resolve root .env and backend/.env so running from either directory works cleanly.
BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env files."""

    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Ruru Assistant"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_version: str = "0.1.0"
    debug: bool = True
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Server
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    api_v1_prefix: str = "/api/v1"

    # CORS
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default=["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    # Authentication & JWT Security
    jwt_secret_key: str = "ruru-local-dev-secret-key-change-in-production-32bytes"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    auth_cookie_name: str = "ruru_access_token"
    auth_cookie_secure: bool = False
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # Database (PostgreSQL + SQLAlchemy)
    postgres_user: str = "ruru"
    postgres_password: str = "ruru_dev_password"
    postgres_db: str = "ruru_assistant"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    database_url: str | None = None

    db_echo: bool = False
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_auto_fallback_sqlite: bool = True

    # Redis (configured for future Celery phases)
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    redis_url: str | None = None

    # Free / Open-Source Policy
    allow_paid_services: bool = False

    # Master Resume Storage & Free AI Structuring
    resume_storage_dir: str = "storage/resumes"
    max_resume_file_size_mb: int = 10
    ai_provider: Literal["ollama", "local"] = "ollama"
    ai_base_url: str = "http://localhost:11434"
    ai_model: str = "llama3.2"
    ai_timeout_seconds: int = 25

    # Job Source Integration (100% free / official APIs)
    source_test_timeout_seconds: int = 10
    telegram_bot_token: str | None = None

    # AI Job Matching (OpenAI SDK or OpenAI-compatible local endpoint)
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    openai_timeout_seconds: int = 30
    openai_max_retries: int = 3

    # Phase 11: Free Email Notifications (Gmail SMTP or any standard SMTP server)
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    email_from_address: str = "noreply@ruru.local"
    email_from_name: str = "Ruru Assistant"
    email_timeout_seconds: int = 10

    @property
    def resolved_resume_storage_dir(self) -> Path:
        """Return absolute path for original uploaded master resume storage."""
        path = Path(self.resume_storage_dir)
        if not path.is_absolute():
            path = BACKEND_DIR / path
        return path

    @property
    def max_resume_file_size_bytes(self) -> int:
        return self.max_resume_file_size_mb * 1024 * 1024

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                import json

                parsed = json.loads(stripped)
                return [str(origin).strip() for origin in parsed if str(origin).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        """Prevent running production deployments with the default development JWT key."""
        if self.app_env == "production":
            insecure_defaults = {
                "ruru-local-dev-secret-key-change-in-production-32bytes",
                "change-this-dev-secret-key-at-least-32-chars",
            }
            if self.jwt_secret_key in insecure_defaults or len(self.jwt_secret_key) < 32:
                raise ValueError(
                    "Production mode requires a strong custom JWT_SECRET_KEY (>= 32 chars)."
                )
        return self

    @property
    def sqlalchemy_database_url(self) -> str:
        """Return a SQLAlchemy-compatible PostgreSQL URL using the psycopg driver."""
        if self.database_url:
            if self.database_url.startswith("postgres://"):
                return self.database_url.replace("postgres://", "postgresql+psycopg://", 1)
            if self.database_url.startswith("postgresql://"):
                return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
            return self.database_url
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def resolved_redis_url(self) -> str:
        """Return the configured Redis connection URL."""
        if self.redis_url:
            return self.redis_url
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
