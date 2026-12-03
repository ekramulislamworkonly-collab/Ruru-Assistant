from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class DependencyStatus(BaseModel):
    """Health status for an individual infrastructure dependency."""

    status: Literal["up", "down", "configured"]
    detail: str | None = None


class HealthCheckResponse(BaseModel):
    """Response payload for the backend health-check endpoint."""

    status: Literal["ok", "degraded"]
    service: str
    version: str
    environment: str
    timestamp: datetime
    dependencies: dict[str, DependencyStatus]
