from datetime import datetime, timezone

from fastapi import APIRouter, Response, status

from app.core.config import get_settings
from app.db import session as db_session
from app.db.session import check_database_connection
from app.schemas.health import DependencyStatus, HealthCheckResponse

router = APIRouter(tags=["Health"])


def build_health_response(response: Response) -> HealthCheckResponse:
    """Inspect core dependencies and build a standardized health payload."""
    settings = get_settings()
    db_ok, db_error = check_database_connection()

    overall_status = "ok" if db_ok else "degraded"
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    db_detail = (
        "Local SQLite dev fallback active (PostgreSQL offline)"
        if db_ok and db_session.is_sqlite_fallback
        else ("PostgreSQL connection verified" if db_ok else (db_error or "Connection failed"))
    )

    return HealthCheckResponse(
        status=overall_status,
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(timezone.utc),
        dependencies={
            "database": DependencyStatus(
                status="up" if db_ok else "down",
                detail=db_detail,
            ),
            "redis": DependencyStatus(
                status="configured",
                detail=(
                    "Configured via REDIS_URL"
                    if settings.redis_url
                    else f"Configured at {settings.redis_host}:{settings.redis_port}"
                ),
            ),
        },
    )


@router.get(
    "/health",
    response_model=HealthCheckResponse,
    summary="Health check",
    description="Returns API health, environment metadata, and PostgreSQL connectivity status.",
)
def health_check(response: Response) -> HealthCheckResponse:
    """Return service and PostgreSQL connectivity health."""
    return build_health_response(response)
