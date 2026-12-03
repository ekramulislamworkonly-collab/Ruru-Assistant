from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.sources.base import ConnectionStatus, SourceType


class AdapterMetadataResponse(BaseModel):
    """Describes a registered source adapter for the frontend."""

    source_type: SourceType
    display_name: str
    description: str
    preferred_methods: list[str]
    setup_instructions: list[str]
    requires_bot_token: bool = False


class JobSourceCreateRequest(BaseModel):
    """Payload to create a new job source."""

    name: str = Field(min_length=2, max_length=150)
    url: str = Field(min_length=3, max_length=1000)
    source_type: SourceType
    monitoring_interval_minutes: int = Field(default=60, ge=5, le=10080)
    is_enabled: bool = True
    config: dict[str, Any] = Field(default_factory=dict)
    telegram_bot_token: str | None = Field(default=None, max_length=255)

    @field_validator("name", "url")
    @classmethod
    def strip_required(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank.")
        return stripped


class JobSourceUpdateRequest(BaseModel):
    """Payload to update an existing job source."""

    name: str | None = Field(default=None, min_length=2, max_length=150)
    url: str | None = Field(default=None, min_length=3, max_length=1000)
    source_type: SourceType | None = None
    monitoring_interval_minutes: int | None = Field(default=None, ge=5, le=10080)
    is_enabled: bool | None = None
    config: dict[str, Any] | None = None
    telegram_bot_token: str | None = Field(default=None, max_length=255)
    clear_telegram_bot_token: bool = False

    @field_validator("name", "url")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank.")
        return stripped


class JobSourceToggleRequest(BaseModel):
    """Optional explicit enabled flag for toggling a source."""

    is_enabled: bool | None = None


class JobSourceResponse(BaseModel):
    """Safe API representation of a user's configured job source."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    url: str
    source_type: SourceType
    monitoring_interval_minutes: int
    is_enabled: bool
    connection_status: ConnectionStatus
    last_tested_at: datetime | None = None
    last_successful_scan_at: datetime | None = None
    last_error: str | None = None
    config: dict[str, Any]
    has_telegram_bot_token: bool
    telegram_bot_token_masked: str | None = None
    created_at: datetime
    updated_at: datetime


class SourceTestResultResponse(BaseModel):
    """Result returned by testing a job source adapter."""

    ok: bool
    status: str
    message: str
    http_status: int | None = None
    detected_format: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class JobSourceTestResponse(BaseModel):
    """Combined updated source and connection test outcome."""

    source: JobSourceResponse
    test_result: SourceTestResultResponse
