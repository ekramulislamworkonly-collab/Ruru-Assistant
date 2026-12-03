import logging
import uuid

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import AppException
from app.db.session import get_db
from app.models.resume import MasterResume, MasterResumeVersion
from app.models.user import User
from app.schemas.resume import (
    MasterResumeStateResponse,
    MasterResumeUpdateRequest,
    MasterResumeVersionDetail,
    MasterResumeVersionSummary,
    StructuredResumeData,
    VerificationFlag,
)
from app.services.resume_ai_parser import parse_resume_to_structured_json
from app.services.resume_extractor import (
    process_and_extract_resume,
    resolve_stored_resume_path,
    save_original_resume_file,
)

logger = logging.getLogger("ruru.master_resume")
router = APIRouter(prefix="/master-resume", tags=["Master Resume"])


def _to_version_detail(version: MasterResumeVersion) -> MasterResumeVersionDetail:
    return MasterResumeVersionDetail(
        id=version.id,
        version_number=version.version_number,
        source_type=version.source_type,
        change_note=version.change_note,
        original_filename=version.original_filename,
        file_format=version.file_format,
        file_size_bytes=version.file_size_bytes,
        parser_provider=version.parser_provider,
        is_active=version.is_active,
        created_at=version.created_at,
        content_type=version.content_type,
        file_sha256=version.file_sha256,
        extracted_text=version.extracted_text,
        structured_data=StructuredResumeData.model_validate(version.structured_data),
        verification_flags=[
            VerificationFlag.model_validate(flag) for flag in (version.verification_flags or [])
        ],
    )


def _build_state_response(db: Session, user_id: uuid.UUID) -> MasterResumeStateResponse:
    master = db.scalar(select(MasterResume).where(MasterResume.user_id == user_id))
    if master is None:
        return MasterResumeStateResponse(
            has_master_resume=False,
            master_resume_id=None,
            active_version=None,
            versions=[],
        )

    versions = list(
        db.scalars(
            select(MasterResumeVersion)
            .where(
                MasterResumeVersion.master_resume_id == master.id,
                MasterResumeVersion.user_id == user_id,
            )
            .order_by(MasterResumeVersion.version_number.desc())
        )
    )

    active = next((v for v in versions if v.id == master.active_version_id), None)
    if active is None:
        active = next((v for v in versions if v.is_active), versions[0] if versions else None)

    return MasterResumeStateResponse(
        has_master_resume=active is not None,
        master_resume_id=master.id,
        active_version=_to_version_detail(active) if active is not None else None,
        versions=[MasterResumeVersionSummary.model_validate(v) for v in versions],
    )


def _get_user_version(
    db: Session,
    user_id: uuid.UUID,
    version_id: uuid.UUID,
) -> MasterResumeVersion:
    version = db.scalar(
        select(MasterResumeVersion).where(
            MasterResumeVersion.id == version_id,
            MasterResumeVersion.user_id == user_id,
        )
    )
    if version is None:
        raise AppException(
            message="Master resume version not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="resume_version_not_found",
        )
    return version


@router.get(
    "",
    response_model=MasterResumeStateResponse,
    summary="Get active master resume and version history",
)
def get_master_resume(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MasterResumeStateResponse:
    """Return the authenticated user's active master resume and version history."""
    return _build_state_response(db, current_user.id)


@router.post(
    "/upload",
    response_model=MasterResumeStateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload or replace master resume (PDF or DOCX)",
)
async def upload_master_resume(
    file: UploadFile = File(...),
    change_note: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MasterResumeStateResponse:
    """Validate, store original document, extract text, parse into structured JSON, and version."""
    file_bytes = await file.read()
    extracted = process_and_extract_resume(file.filename, file_bytes)
    parsed = parse_resume_to_structured_json(extracted.extracted_text)

    master = db.scalar(select(MasterResume).where(MasterResume.user_id == current_user.id))
    is_replacement = master is not None
    if master is None:
        master = MasterResume(user_id=current_user.id)
        db.add(master)
        db.flush()

    max_ver = db.scalar(
        select(func.max(MasterResumeVersion.version_number)).where(
            MasterResumeVersion.master_resume_id == master.id
        )
    )
    next_version = (max_ver or 0) + 1

    version_id = uuid.uuid4()
    storage_path = save_original_resume_file(
        user_id=current_user.id,
        version_id=version_id,
        safe_filename=extracted.safe_filename,
        file_bytes=extracted.file_bytes,
    )

    db.execute(
        update(MasterResumeVersion)
        .where(MasterResumeVersion.master_resume_id == master.id)
        .values(is_active=False)
    )

    default_note = (
        f"Replaced master resume with {extracted.original_filename}"
        if is_replacement
        else f"Uploaded master resume ({extracted.original_filename})"
    )

    version = MasterResumeVersion(
        id=version_id,
        master_resume_id=master.id,
        user_id=current_user.id,
        version_number=next_version,
        source_type="upload",
        change_note=(change_note.strip()[:255] if change_note and change_note.strip() else default_note),
        original_filename=extracted.original_filename,
        file_format=extracted.file_format,
        content_type=extracted.content_type,
        file_size_bytes=extracted.file_size_bytes,
        file_sha256=extracted.file_sha256,
        storage_path=storage_path,
        extracted_text=extracted.extracted_text,
        structured_data=parsed.structured_data.model_dump(mode="json"),
        verification_flags=[flag.model_dump(mode="json") for flag in parsed.verification_flags],
        parser_provider=parsed.parser_provider,
        is_active=True,
    )
    db.add(version)
    master.active_version_id = version.id
    db.add(master)
    db.commit()

    logger.info(
        "Uploaded master resume v%s (%s) for user id=%s via %s",
        next_version,
        extracted.file_format,
        current_user.id,
        parsed.parser_provider,
    )
    return _build_state_response(db, current_user.id)


@router.put(
    "",
    response_model=MasterResumeStateResponse,
    summary="Save edits to master resume structured sections",
)
def update_master_resume(
    payload: MasterResumeUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MasterResumeStateResponse:
    """Create a new versioned snapshot from edited master resume sections."""
    master = db.scalar(select(MasterResume).where(MasterResume.user_id == current_user.id))
    if master is None or master.active_version_id is None:
        raise AppException(
            message="Please upload a master resume before saving section edits.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="master_resume_not_found",
        )

    current_active = _get_user_version(db, current_user.id, master.active_version_id)

    max_ver = db.scalar(
        select(func.max(MasterResumeVersion.version_number)).where(
            MasterResumeVersion.master_resume_id == master.id
        )
    )
    next_version = (max_ver or 0) + 1

    db.execute(
        update(MasterResumeVersion)
        .where(MasterResumeVersion.master_resume_id == master.id)
        .values(is_active=False)
    )

    new_version = MasterResumeVersion(
        id=uuid.uuid4(),
        master_resume_id=master.id,
        user_id=current_user.id,
        version_number=next_version,
        source_type="manual_edit",
        change_note=(payload.change_note or "Edited master resume sections").strip()[:255],
        original_filename=current_active.original_filename,
        file_format=current_active.file_format,
        content_type=current_active.content_type,
        file_size_bytes=current_active.file_size_bytes,
        file_sha256=current_active.file_sha256,
        storage_path=current_active.storage_path,
        extracted_text=current_active.extracted_text,
        structured_data=payload.structured_data.model_dump(mode="json"),
        verification_flags=[flag.model_dump(mode="json") for flag in payload.verification_flags],
        parser_provider="manual",
        is_active=True,
    )
    db.add(new_version)
    master.active_version_id = new_version.id
    db.add(master)
    db.commit()

    logger.info(
        "Saved edited master resume v%s for user id=%s",
        next_version,
        current_user.id,
    )
    return _build_state_response(db, current_user.id)


@router.get(
    "/versions",
    response_model=list[MasterResumeVersionSummary],
    summary="List master resume version history",
)
def list_master_resume_versions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MasterResumeVersionSummary]:
    """Return all saved versions for the authenticated user's master resume."""
    versions = list(
        db.scalars(
            select(MasterResumeVersion)
            .where(MasterResumeVersion.user_id == current_user.id)
            .order_by(MasterResumeVersion.version_number.desc())
        )
    )
    return [MasterResumeVersionSummary.model_validate(v) for v in versions]


@router.get(
    "/versions/{version_id}",
    response_model=MasterResumeVersionDetail,
    summary="Inspect a specific master resume version",
)
def get_master_resume_version(
    version_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MasterResumeVersionDetail:
    """Return full details for a single version owned by the current user."""
    version = _get_user_version(db, current_user.id, version_id)
    return _to_version_detail(version)


@router.post(
    "/versions/{version_id}/restore",
    response_model=MasterResumeStateResponse,
    summary="Restore a previous master resume version",
)
def restore_master_resume_version(
    version_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MasterResumeStateResponse:
    """Restore an older version snapshot as the new active version."""
    source_version = _get_user_version(db, current_user.id, version_id)
    master = db.scalar(select(MasterResume).where(MasterResume.user_id == current_user.id))
    if master is None:
        raise AppException(
            message="Master resume record not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="master_resume_not_found",
        )

    max_ver = db.scalar(
        select(func.max(MasterResumeVersion.version_number)).where(
            MasterResumeVersion.master_resume_id == master.id
        )
    )
    next_version = (max_ver or 0) + 1

    db.execute(
        update(MasterResumeVersion)
        .where(MasterResumeVersion.master_resume_id == master.id)
        .values(is_active=False)
    )

    restored = MasterResumeVersion(
        id=uuid.uuid4(),
        master_resume_id=master.id,
        user_id=current_user.id,
        version_number=next_version,
        source_type="restore",
        change_note=f"Restored from v{source_version.version_number}",
        original_filename=source_version.original_filename,
        file_format=source_version.file_format,
        content_type=source_version.content_type,
        file_size_bytes=source_version.file_size_bytes,
        file_sha256=source_version.file_sha256,
        storage_path=source_version.storage_path,
        extracted_text=source_version.extracted_text,
        structured_data=source_version.structured_data,
        verification_flags=source_version.verification_flags,
        parser_provider=source_version.parser_provider,
        is_active=True,
    )
    db.add(restored)
    master.active_version_id = restored.id
    db.add(master)
    db.commit()

    logger.info(
        "Restored master resume v%s from v%s for user id=%s",
        next_version,
        source_version.version_number,
        current_user.id,
    )
    return _build_state_response(db, current_user.id)


@router.get(
    "/versions/{version_id}/download",
    summary="Download original uploaded resume file for a version",
)
def download_master_resume_file(
    version_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Download the preserved original PDF or DOCX file for a version owned by the user."""
    version = _get_user_version(db, current_user.id, version_id)
    file_path = resolve_stored_resume_path(version.storage_path)
    return FileResponse(
        path=file_path,
        media_type=version.content_type,
        filename=version.original_filename,
    )
