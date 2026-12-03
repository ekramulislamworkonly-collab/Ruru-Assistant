from datetime import datetime, timezone
import logging
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import AppException
from app.db.session import get_db
from app.models.job_source import JobSource
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.job_source import (
    AdapterMetadataResponse,
    JobSourceCreateRequest,
    JobSourceResponse,
    JobSourceTestResponse,
    JobSourceToggleRequest,
    JobSourceUpdateRequest,
    SourceTestResultResponse,
)
from app.services.sources.base import SourceType
from app.services.sources.registry import get_source_adapter, list_source_adapters

logger = logging.getLogger("ruru.job_sources")
router = APIRouter(prefix="/job-sources", tags=["Job Sources"])


def _mask_secret(token: str | None) -> str | None:
    if not token:
        return None
    if len(token) <= 8:
        return "*" * len(token)
    return f"{token[:4]}...{token[-4:]}"


def _to_source_response(source: JobSource) -> JobSourceResponse:
    return JobSourceResponse(
        id=source.id,
        name=source.name,
        url=source.url,
        source_type=source.source_type,  # type: ignore[arg-type]
        monitoring_interval_minutes=source.monitoring_interval_minutes,
        is_enabled=source.is_enabled,
        connection_status=source.connection_status,  # type: ignore[arg-type]
        last_tested_at=source.last_tested_at,
        last_successful_scan_at=source.last_successful_scan_at,
        last_error=source.last_error,
        config=source.config or {},
        has_telegram_bot_token=bool(source.telegram_bot_token),
        telegram_bot_token_masked=_mask_secret(source.telegram_bot_token),
        created_at=source.created_at,
        updated_at=source.updated_at,
    )


def _get_owned_source(db: Session, user_id: uuid.UUID, source_id: uuid.UUID) -> JobSource:
    source = db.scalar(
        select(JobSource).where(JobSource.id == source_id, JobSource.user_id == user_id)
    )
    if source is None:
        raise AppException(
            message="Job source not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="job_source_not_found",
        )
    return source


@router.get(
    "/adapters",
    response_model=list[AdapterMetadataResponse],
    summary="List registered job source adapters",
)
def get_registered_adapters(
    _current_user: User = Depends(get_current_user),
) -> list[AdapterMetadataResponse]:
    """Return metadata and setup instructions for all registered job source adapters."""
    return [
        AdapterMetadataResponse(
            source_type=meta.source_type,
            display_name=meta.display_name,
            description=meta.description,
            preferred_methods=meta.preferred_methods,
            setup_instructions=meta.setup_instructions,
            requires_bot_token=meta.requires_bot_token,
        )
        for meta in list_source_adapters()
    ]


@router.get(
    "",
    response_model=list[JobSourceResponse],
    summary="List user's configured job sources",
)
def list_job_sources(
    source_type: SourceType | None = Query(default=None),
    is_enabled: bool | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobSourceResponse]:
    """Return all job sources configured by the authenticated user."""
    stmt = select(JobSource).where(JobSource.user_id == current_user.id)
    if source_type is not None:
        stmt = stmt.where(JobSource.source_type == source_type)
    if is_enabled is not None:
        stmt = stmt.where(JobSource.is_enabled == is_enabled)

    stmt = stmt.order_by(JobSource.created_at.desc())
    sources = list(db.scalars(stmt))
    return [_to_source_response(src) for src in sources]


@router.post(
    "",
    response_model=JobSourceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a new job source",
)
def create_job_source(
    payload: JobSourceCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobSourceResponse:
    """Validate via the registered adapter and persist a new job source."""
    adapter = get_source_adapter(payload.source_type)
    normalized_url = adapter.validate_url(payload.url)
    cleaned_token = payload.telegram_bot_token.strip() if payload.telegram_bot_token else None
    validated_config = adapter.validate_config(
        normalized_url,
        payload.config,
        bot_token=cleaned_token,
    )

    source = JobSource(
        user_id=current_user.id,
        name=payload.name,
        url=normalized_url,
        source_type=payload.source_type,
        monitoring_interval_minutes=payload.monitoring_interval_minutes,
        is_enabled=payload.is_enabled,
        connection_status="untested" if payload.is_enabled else "disabled",
        config=validated_config,
        telegram_bot_token=cleaned_token or None,
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    logger.info("Created job source id=%s type=%s for user=%s", source.id, source.source_type, current_user.id)
    return _to_source_response(source)


@router.get(
    "/{source_id}",
    response_model=JobSourceResponse,
    summary="Get a configured job source",
)
def get_job_source(
    source_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobSourceResponse:
    """Return a single job source owned by the authenticated user."""
    source = _get_owned_source(db, current_user.id, source_id)
    return _to_source_response(source)


@router.patch(
    "/{source_id}",
    response_model=JobSourceResponse,
    summary="Update a job source configuration",
)
def update_job_source(
    source_id: uuid.UUID,
    payload: JobSourceUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobSourceResponse:
    """Update job source settings and revalidate via its adapter."""
    source = _get_owned_source(db, current_user.id, source_id)
    update_data = payload.model_dump(exclude_unset=True)

    next_type = update_data.get("source_type", source.source_type)
    next_url = update_data.get("url", source.url)
    next_config = update_data.get("config", source.config)

    if payload.clear_telegram_bot_token:
        source.telegram_bot_token = None
    elif "telegram_bot_token" in update_data and payload.telegram_bot_token:
        source.telegram_bot_token = payload.telegram_bot_token.strip() or None

    adapter = get_source_adapter(next_type)
    normalized_url = adapter.validate_url(next_url)
    validated_config = adapter.validate_config(
        normalized_url,
        next_config,
        bot_token=source.telegram_bot_token,
    )

    if "name" in update_data and update_data["name"] is not None:
        source.name = update_data["name"]
    if "monitoring_interval_minutes" in update_data and update_data["monitoring_interval_minutes"] is not None:
        source.monitoring_interval_minutes = update_data["monitoring_interval_minutes"]
    if "is_enabled" in update_data and update_data["is_enabled"] is not None:
        source.is_enabled = update_data["is_enabled"]
        if not source.is_enabled:
            source.connection_status = "disabled"
        elif source.connection_status == "disabled":
            source.connection_status = "untested"

    url_or_type_changed = (normalized_url != source.url) or (next_type != source.source_type)
    source.source_type = next_type
    source.url = normalized_url
    source.config = validated_config
    if url_or_type_changed and source.is_enabled:
        source.connection_status = "untested"
        source.last_error = None

    db.add(source)
    db.commit()
    db.refresh(source)
    logger.info("Updated job source id=%s for user=%s", source.id, current_user.id)
    return _to_source_response(source)


@router.post(
    "/{source_id}/toggle",
    response_model=JobSourceResponse,
    summary="Enable or disable a job source",
)
def toggle_job_source(
    source_id: uuid.UUID,
    payload: JobSourceToggleRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobSourceResponse:
    """Enable or disable a job source."""
    source = _get_owned_source(db, current_user.id, source_id)
    target_enabled = (
        payload.is_enabled
        if payload is not None and payload.is_enabled is not None
        else (not source.is_enabled)
    )
    source.is_enabled = target_enabled
    if not target_enabled:
        source.connection_status = "disabled"
    elif source.connection_status == "disabled":
        source.connection_status = "untested"

    db.add(source)
    db.commit()
    db.refresh(source)
    return _to_source_response(source)


@router.post(
    "/{source_id}/test",
    response_model=JobSourceTestResponse,
    summary="Test connection to a configured job source",
)
def test_job_source(
    source_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobSourceTestResponse:
    """Run an on-demand compliant connection test using the registered source adapter."""
    source = _get_owned_source(db, current_user.id, source_id)
    adapter = get_source_adapter(source.source_type)

    result = adapter.test_connection(
        url=source.url,
        config=source.config or {},
        bot_token=source.telegram_bot_token,
    )

    now = datetime.now(timezone.utc)
    source.last_tested_at = now
    if source.is_enabled:
        source.connection_status = result.status
    else:
        source.connection_status = "disabled"

    if result.ok:
        source.last_successful_scan_at = now
        source.last_error = None
    else:
        source.last_error = result.message

    db.add(source)
    db.commit()
    db.refresh(source)
    logger.info(
        "Tested job source id=%s type=%s ok=%s status=%s",
        source.id,
        source.source_type,
        result.ok,
        result.status,
    )

    return JobSourceTestResponse(
        source=_to_source_response(source),
        test_result=SourceTestResultResponse(
            ok=result.ok,
            status=result.status,
            message=result.message,
            http_status=result.http_status,
            detected_format=result.detected_format,
            details=result.details,
        ),
    )


@router.delete(
    "/{source_id}",
    response_model=MessageResponse,
    summary="Remove a configured job source",
)
def delete_job_source(
    source_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Delete a job source owned by the authenticated user."""
    source = _get_owned_source(db, current_user.id, source_id)
    db.delete(source)
    db.commit()
    logger.info("Deleted job source id=%s for user=%s", source_id, current_user.id)
    return MessageResponse(message="Job source removed successfully.")
