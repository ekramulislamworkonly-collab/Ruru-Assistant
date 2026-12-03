import logging
import re
from typing import Literal
import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import AppException
from app.db.session import get_db
from app.models.cover_letter import CoverLetter, CoverLetterVersion
from app.models.job import Job
from app.models.resume import MasterResume, MasterResumeVersion
from app.models.user import User
from app.schemas.cover_letter import (
    CoverLetterDetailResponse,
    CoverLetterJobInfo,
    CoverLetterListItem,
    CoverLetterUpdateRequest,
    CoverLetterVersionDetail,
    CoverLetterVersionSummary,
    GenerateCoverLetterRequest,
    RegenerateCoverLetterRequest,
)
from app.schemas.resume import StructuredResumeData
from app.services.cover_letter.document_builder import (
    render_cover_letter_docx,
    render_cover_letter_pdf,
)
from app.services.cover_letter.engine import (
    build_candidate_header,
    enforce_cover_letter_safety,
    generate_cover_letter,
)

logger = logging.getLogger("ruru.cover_letters")
router = APIRouter(prefix="/cover-letters", tags=["Cover Letters"])


def _safe_filename(text: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", (text or "cover-letter").strip()).strip("-.")
    return slug[:60] or "cover-letter"


def _to_job_info(job: Job) -> CoverLetterJobInfo:
    return CoverLetterJobInfo(
        id=job.id,
        title=job.title,
        company_name=job.company_name,
        location=job.location,
        employment_type=job.employment_type,
        application_url=job.application_url,
    )


def _to_version_summary(version: CoverLetterVersion) -> CoverLetterVersionSummary:
    return CoverLetterVersionSummary(
        id=version.id,
        cover_letter_id=version.cover_letter_id,
        job_id=version.job_id,
        master_resume_version_id=version.master_resume_version_id,
        version_number=version.version_number,
        source_type=version.source_type,
        tone=version.tone,
        change_note=version.change_note,
        generation_provider=version.generation_provider,
        model_name=version.model_name,
        is_active=version.is_active,
        created_at=version.created_at,
    )


def _to_version_detail(version: CoverLetterVersion) -> CoverLetterVersionDetail:
    return CoverLetterVersionDetail(
        id=version.id,
        cover_letter_id=version.cover_letter_id,
        job_id=version.job_id,
        master_resume_version_id=version.master_resume_version_id,
        version_number=version.version_number,
        source_type=version.source_type,
        tone=version.tone,
        change_note=version.change_note,
        generation_provider=version.generation_provider,
        model_name=version.model_name,
        is_active=version.is_active,
        created_at=version.created_at,
        subject_line=version.subject_line,
        salutation=version.salutation,
        body_paragraphs=list(version.body_paragraphs or []),
        closing=version.closing,
        signature=version.signature,
        highlighted_projects=list(version.highlighted_projects or []),
        highlighted_experience=list(version.highlighted_experience or []),
        safety_notes=list(version.safety_notes or []),
    )


def _get_active_master_version(db: Session, user_id: uuid.UUID) -> MasterResumeVersion:
    master = db.scalar(select(MasterResume).where(MasterResume.user_id == user_id))
    if master is None:
        raise AppException(
            status_code=400,
            code="MASTER_RESUME_REQUIRED",
            message="Please upload and save your Master Resume before generating cover letters.",
        )

    version: MasterResumeVersion | None = None
    if master.active_version_id is not None:
        version = db.scalar(
            select(MasterResumeVersion).where(
                MasterResumeVersion.id == master.active_version_id,
                MasterResumeVersion.user_id == user_id,
            )
        )
    if version is None:
        version = db.scalar(
            select(MasterResumeVersion)
            .where(
                MasterResumeVersion.master_resume_id == master.id,
                MasterResumeVersion.user_id == user_id,
            )
            .order_by(MasterResumeVersion.version_number.desc())
        )
    if version is None:
        raise AppException(
            status_code=400,
            code="MASTER_RESUME_REQUIRED",
            message="Please upload and save your Master Resume before generating cover letters.",
        )
    return version


def _get_optional_active_master(db: Session, user_id: uuid.UUID) -> MasterResumeVersion | None:
    try:
        return _get_active_master_version(db, user_id)
    except AppException:
        return None


def _get_job_or_404(db: Session, user_id: uuid.UUID, job_id: uuid.UUID) -> Job:
    job = db.scalar(select(Job).where(Job.id == job_id, Job.user_id == user_id))
    if job is None:
        raise AppException(
            status_code=404,
            code="JOB_NOT_FOUND",
            message="Discovered job listing not found.",
        )
    return job


def _get_owned_cover_letter(
    db: Session,
    user_id: uuid.UUID,
    cover_letter_id: uuid.UUID,
) -> CoverLetter:
    container = db.scalar(
        select(CoverLetter).where(
            CoverLetter.id == cover_letter_id,
            CoverLetter.user_id == user_id,
        )
    )
    if container is None:
        raise AppException(
            status_code=404,
            code="COVER_LETTER_NOT_FOUND",
            message="Cover letter not found.",
        )
    return container


def _get_versions_desc(
    db: Session,
    user_id: uuid.UUID,
    cover_letter_id: uuid.UUID,
) -> list[CoverLetterVersion]:
    return list(
        db.scalars(
            select(CoverLetterVersion)
            .where(
                CoverLetterVersion.cover_letter_id == cover_letter_id,
                CoverLetterVersion.user_id == user_id,
            )
            .order_by(CoverLetterVersion.version_number.desc())
        )
    )


def _resolve_active_version(
    container: CoverLetter,
    versions: list[CoverLetterVersion],
) -> CoverLetterVersion | None:
    active = next((v for v in versions if v.id == container.active_version_id), None)
    if active is None:
        active = next((v for v in versions if v.is_active), versions[0] if versions else None)
    return active


def _build_detail_response(
    db: Session,
    user: User,
    job: Job,
    container: CoverLetter | None,
    master_version: MasterResumeVersion | None = None,
) -> CoverLetterDetailResponse:
    master_data = (
        StructuredResumeData.model_validate(master_version.structured_data)
        if master_version
        else StructuredResumeData()
    )
    candidate = build_candidate_header(user, master_data)

    if container is None:
        return CoverLetterDetailResponse(
            has_cover_letter=False,
            cover_letter_id=None,
            master_resume_version_id=master_version.id if master_version else None,
            candidate=candidate,
            job=_to_job_info(job),
            active_version=None,
            versions=[],
        )

    versions = _get_versions_desc(db, user.id, container.id)
    active = _resolve_active_version(container, versions)
    return CoverLetterDetailResponse(
        has_cover_letter=active is not None,
        cover_letter_id=container.id,
        master_resume_version_id=container.master_resume_version_id,
        candidate=candidate,
        job=_to_job_info(job),
        active_version=_to_version_detail(active) if active else None,
        versions=[_to_version_summary(v) for v in versions],
    )


@router.get("", response_model=list[CoverLetterListItem])
def list_cover_letters(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CoverLetterListItem]:
    containers = list(
        db.scalars(
            select(CoverLetter)
            .where(CoverLetter.user_id == current_user.id)
            .order_by(CoverLetter.updated_at.desc())
        )
    )
    items: list[CoverLetterListItem] = []
    for container in containers:
        job = db.scalar(select(Job).where(Job.id == container.job_id, Job.user_id == current_user.id))
        if job is None:
            continue
        versions = _get_versions_desc(db, current_user.id, container.id)
        active = _resolve_active_version(container, versions)
        if active is None:
            continue
        items.append(
            CoverLetterListItem(
                cover_letter_id=container.id,
                job=_to_job_info(job),
                master_resume_version_id=container.master_resume_version_id,
                active_version=_to_version_summary(active),
            )
        )
    return items


@router.get("/by-job/{job_id}", response_model=CoverLetterDetailResponse)
def get_cover_letter_by_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CoverLetterDetailResponse:
    job = _get_job_or_404(db, current_user.id, job_id)
    container = db.scalar(
        select(CoverLetter).where(
            CoverLetter.user_id == current_user.id,
            CoverLetter.job_id == job_id,
        )
    )
    master_version = _get_optional_active_master(db, current_user.id)
    return _build_detail_response(db, current_user, job, container, master_version)


@router.post("/generate", response_model=CoverLetterDetailResponse)
def create_cover_letter(
    payload: GenerateCoverLetterRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CoverLetterDetailResponse:
    master_version = _get_active_master_version(db, current_user.id)
    job = _get_job_or_404(db, current_user.id, payload.job_id)

    master_data = StructuredResumeData.model_validate(master_version.structured_data)
    result = generate_cover_letter(
        user=current_user,
        master=master_data,
        job=job,
        tone=payload.tone,
        instructions=payload.instructions,
    )

    container = db.scalar(
        select(CoverLetter).where(
            CoverLetter.user_id == current_user.id,
            CoverLetter.job_id == job.id,
        )
    )
    if container is None:
        container = CoverLetter(
            user_id=current_user.id,
            job_id=job.id,
            master_resume_version_id=master_version.id,
        )
        db.add(container)
        db.flush()
        next_version_number = 1
    else:
        container.master_resume_version_id = master_version.id
        max_ver = db.scalar(
            select(func.max(CoverLetterVersion.version_number)).where(
                CoverLetterVersion.cover_letter_id == container.id
            )
        )
        next_version_number = (max_ver or 0) + 1
        db.execute(
            update(CoverLetterVersion)
            .where(CoverLetterVersion.cover_letter_id == container.id)
            .values(is_active=False)
        )

    new_version = CoverLetterVersion(
        cover_letter_id=container.id,
        user_id=current_user.id,
        job_id=job.id,
        master_resume_version_id=master_version.id,
        version_number=next_version_number,
        source_type="ai_generated",
        tone=payload.tone,
        change_note=f"Generated {payload.tone} cover letter for {job.title}",
        subject_line=result.subject_line,
        salutation=result.salutation,
        body_paragraphs=result.body_paragraphs,
        closing=result.closing,
        signature=result.signature,
        highlighted_projects=result.highlighted_projects,
        highlighted_experience=result.highlighted_experience,
        safety_notes=result.safety_notes,
        generation_provider=result.provider,
        model_name=result.model_name,
        is_active=True,
    )
    db.add(new_version)
    db.flush()

    container.active_version_id = new_version.id
    db.commit()
    db.refresh(container)

    return _build_detail_response(db, current_user, job, container, master_version)


@router.post("/{cover_letter_id}/regenerate", response_model=CoverLetterDetailResponse)
def regenerate_existing_cover_letter(
    cover_letter_id: uuid.UUID,
    payload: RegenerateCoverLetterRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CoverLetterDetailResponse:
    container = _get_owned_cover_letter(db, current_user.id, cover_letter_id)
    job = _get_job_or_404(db, current_user.id, container.job_id)
    master_version = _get_active_master_version(db, current_user.id)

    master_data = StructuredResumeData.model_validate(master_version.structured_data)
    result = generate_cover_letter(
        user=current_user,
        master=master_data,
        job=job,
        tone=payload.tone,
        instructions=payload.instructions,
    )

    versions = _get_versions_desc(db, current_user.id, container.id)
    next_version_number = (versions[0].version_number if versions else 0) + 1
    db.execute(
        update(CoverLetterVersion)
        .where(CoverLetterVersion.cover_letter_id == container.id)
        .values(is_active=False)
    )

    new_version = CoverLetterVersion(
        cover_letter_id=container.id,
        user_id=current_user.id,
        job_id=job.id,
        master_resume_version_id=master_version.id,
        version_number=next_version_number,
        source_type="ai_regenerated",
        tone=payload.tone,
        change_note=f"Regenerated with {payload.tone} tone",
        subject_line=result.subject_line,
        salutation=result.salutation,
        body_paragraphs=result.body_paragraphs,
        closing=result.closing,
        signature=result.signature,
        highlighted_projects=result.highlighted_projects,
        highlighted_experience=result.highlighted_experience,
        safety_notes=result.safety_notes,
        generation_provider=result.provider,
        model_name=result.model_name,
        is_active=True,
    )
    db.add(new_version)
    db.flush()

    container.master_resume_version_id = master_version.id
    container.active_version_id = new_version.id
    db.commit()
    db.refresh(container)

    return _build_detail_response(db, current_user, job, container, master_version)


@router.put("/{cover_letter_id}", response_model=CoverLetterDetailResponse)
def update_cover_letter(
    cover_letter_id: uuid.UUID,
    payload: CoverLetterUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CoverLetterDetailResponse:
    container = _get_owned_cover_letter(db, current_user.id, cover_letter_id)
    job = _get_job_or_404(db, current_user.id, container.job_id)

    master_version = db.scalar(
        select(MasterResumeVersion).where(
            MasterResumeVersion.id == container.master_resume_version_id,
            MasterResumeVersion.user_id == current_user.id,
        )
    ) or _get_active_master_version(db, current_user.id)

    master_data = StructuredResumeData.model_validate(master_version.structured_data)
    (
        safe_subject,
        safe_salutation,
        safe_paragraphs,
        safe_closing,
        safe_signature,
        safety_notes,
    ) = enforce_cover_letter_safety(
        master=master_data,
        company_name=job.company_name,
        subject_line=payload.subject_line,
        salutation=payload.salutation,
        body_paragraphs=payload.body_paragraphs,
        closing=payload.closing,
        signature=payload.signature,
    )
    if not safe_paragraphs:
        raise AppException(
            status_code=422,
            code="UNVERIFIED_CONTENT",
            message=f"Cover letter body cannot be empty or consist only of unverified claims at {job.company_name}.",
        )

    versions = _get_versions_desc(db, current_user.id, container.id)
    active = _resolve_active_version(container, versions)
    next_version_number = (versions[0].version_number if versions else 0) + 1
    db.execute(
        update(CoverLetterVersion)
        .where(CoverLetterVersion.cover_letter_id == container.id)
        .values(is_active=False)
    )

    new_version = CoverLetterVersion(
        cover_letter_id=container.id,
        user_id=current_user.id,
        job_id=job.id,
        master_resume_version_id=master_version.id,
        version_number=next_version_number,
        source_type="manual_edit",
        tone=payload.tone,
        change_note=payload.change_note or "Manual edit to cover letter",
        subject_line=safe_subject,
        salutation=safe_salutation,
        body_paragraphs=safe_paragraphs,
        closing=safe_closing,
        signature=safe_signature,
        highlighted_projects=list(active.highlighted_projects) if active else [],
        highlighted_experience=list(active.highlighted_experience) if active else [],
        safety_notes=safety_notes,
        generation_provider="manual",
        model_name="user-edited",
        is_active=True,
    )
    db.add(new_version)
    db.flush()

    container.active_version_id = new_version.id
    db.commit()
    db.refresh(container)

    return _build_detail_response(db, current_user, job, container, master_version)


@router.post("/{cover_letter_id}/versions/{version_id}/restore", response_model=CoverLetterDetailResponse)
def restore_cover_letter_version(
    cover_letter_id: uuid.UUID,
    version_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CoverLetterDetailResponse:
    container = _get_owned_cover_letter(db, current_user.id, cover_letter_id)
    job = _get_job_or_404(db, current_user.id, container.job_id)

    target = db.scalar(
        select(CoverLetterVersion).where(
            CoverLetterVersion.id == version_id,
            CoverLetterVersion.cover_letter_id == container.id,
            CoverLetterVersion.user_id == current_user.id,
        )
    )
    if target is None:
        raise AppException(
            status_code=404,
            code="VERSION_NOT_FOUND",
            message="Requested cover letter version was not found.",
        )

    db.execute(
        update(CoverLetterVersion)
        .where(CoverLetterVersion.cover_letter_id == container.id)
        .values(is_active=False)
    )
    target.is_active = True
    container.active_version_id = target.id
    db.commit()
    db.refresh(container)

    master_version = _get_optional_active_master(db, current_user.id)
    return _build_detail_response(db, current_user, job, container, master_version)


@router.get("/versions/{version_id}/download")
def download_cover_letter_version(
    version_id: uuid.UUID,
    format: Literal["pdf", "docx"] = Query(default="pdf"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    version = db.scalar(
        select(CoverLetterVersion).where(
            CoverLetterVersion.id == version_id,
            CoverLetterVersion.user_id == current_user.id,
        )
    )
    if version is None:
        raise AppException(
            status_code=404,
            code="VERSION_NOT_FOUND",
            message="Cover letter version not found.",
        )

    job = _get_job_or_404(db, current_user.id, version.job_id)
    master_version = db.scalar(
        select(MasterResumeVersion).where(
            MasterResumeVersion.id == version.master_resume_version_id,
            MasterResumeVersion.user_id == current_user.id,
        )
    )
    master_data = (
        StructuredResumeData.model_validate(master_version.structured_data)
        if master_version
        else StructuredResumeData()
    )
    candidate = build_candidate_header(current_user, master_data)

    company_slug = _safe_filename(job.company_name)
    title_slug = _safe_filename(job.title)
    base_name = f"Ruru-Cover-Letter-{company_slug}-{title_slug}-v{version.version_number}"

    if format == "docx":
        content = render_cover_letter_docx(
            candidate=candidate,
            company_name=job.company_name,
            job_title=job.title,
            subject_line=version.subject_line,
            salutation=version.salutation,
            body_paragraphs=list(version.body_paragraphs or []),
            closing=version.closing,
            signature=version.signature,
        )
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{base_name}.docx"'},
        )

    content = render_cover_letter_pdf(
        candidate=candidate,
        company_name=job.company_name,
        job_title=job.title,
        subject_line=version.subject_line,
        salutation=version.salutation,
        body_paragraphs=list(version.body_paragraphs or []),
        closing=version.closing,
        signature=version.signature,
    )
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{base_name}.pdf"'},
    )
