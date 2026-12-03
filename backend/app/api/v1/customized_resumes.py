import logging
import re
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import AppException
from app.db.session import get_db
from app.models.customized_resume import CustomizedResume, CustomizedResumeVersion
from app.models.job import Job
from app.models.resume import MasterResume, MasterResumeVersion
from app.models.user import User
from app.schemas.customized_resume import (
    CustomizedResumeDetailResponse,
    CustomizedResumeJobInfo,
    CustomizedResumeListItem,
    CustomizedResumeUpdateRequest,
    CustomizedResumeVersionDetail,
    CustomizedResumeVersionSummary,
    GenerateCustomizedResumeRequest,
    RegenerateSectionRequest,
)
from app.schemas.resume import StructuredResumeData
from app.services.customization.document_builder import (
    DEFAULT_SECTION_ORDER,
    render_resume_docx,
    render_resume_pdf,
)
from app.services.customization.engine import (
    customize_resume_for_job,
    enforce_factual_consistency,
    extract_target_keywords,
    regenerate_resume_section,
)
from app.services.notifications.mailer import notify_job_event

logger = logging.getLogger("ruru.customized_resumes")
router = APIRouter(prefix="/customized-resumes", tags=["Customized Resumes"])


def _safe_filename(text: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", (text or "resume").strip()).strip("-.")
    return (slug[:60] or "resume")


def _to_job_info(job: Job) -> CustomizedResumeJobInfo:
    return CustomizedResumeJobInfo(
        id=job.id,
        title=job.title,
        company_name=job.company_name,
        location=job.location,
        employment_type=job.employment_type,
        application_url=job.application_url,
    )


def _to_version_summary(version: CustomizedResumeVersion) -> CustomizedResumeVersionSummary:
    return CustomizedResumeVersionSummary(
        id=version.id,
        customized_resume_id=version.customized_resume_id,
        job_id=version.job_id,
        master_resume_version_id=version.master_resume_version_id,
        version_number=version.version_number,
        source_type=version.source_type,
        change_note=version.change_note,
        template_name=version.template_name,
        generation_provider=version.generation_provider,
        model_name=version.model_name,
        is_active=version.is_active,
        created_at=version.created_at,
    )


def _to_version_detail(version: CustomizedResumeVersion) -> CustomizedResumeVersionDetail:
    return CustomizedResumeVersionDetail(
        id=version.id,
        customized_resume_id=version.customized_resume_id,
        job_id=version.job_id,
        master_resume_version_id=version.master_resume_version_id,
        version_number=version.version_number,
        source_type=version.source_type,
        change_note=version.change_note,
        template_name=version.template_name,
        generation_provider=version.generation_provider,
        model_name=version.model_name,
        is_active=version.is_active,
        created_at=version.created_at,
        section_order=list(version.section_order or DEFAULT_SECTION_ORDER),
        target_keywords=list(version.target_keywords or []),
        matched_keywords=list(version.matched_keywords or []),
        ats_notes=list(version.ats_notes or []),
        structured_data=StructuredResumeData.model_validate(version.structured_data),
    )


def _get_active_master_version(db: Session, user_id: uuid.UUID) -> MasterResumeVersion:
    master = db.scalar(select(MasterResume).where(MasterResume.user_id == user_id))
    if master is None:
        raise AppException(
            status_code=400,
            code="MASTER_RESUME_REQUIRED",
            message="Please upload and save your Master Resume before generating customized resumes.",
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
            message="Please upload and save your Master Resume before generating customized resumes.",
        )
    return version


def _get_job_or_404(db: Session, user_id: uuid.UUID, job_id: uuid.UUID) -> Job:
    job = db.scalar(select(Job).where(Job.id == job_id, Job.user_id == user_id))
    if job is None:
        raise AppException(
            status_code=404,
            code="JOB_NOT_FOUND",
            message="Discovered job listing not found.",
        )
    return job


def _get_owned_customized_resume(
    db: Session,
    user_id: uuid.UUID,
    resume_id: uuid.UUID,
) -> CustomizedResume:
    container = db.scalar(
        select(CustomizedResume).where(
            CustomizedResume.id == resume_id,
            CustomizedResume.user_id == user_id,
        )
    )
    if container is None:
        raise AppException(
            status_code=404,
            code="CUSTOMIZED_RESUME_NOT_FOUND",
            message="Customized resume not found.",
        )
    return container


def _get_versions_desc(
    db: Session,
    user_id: uuid.UUID,
    customized_resume_id: uuid.UUID,
) -> list[CustomizedResumeVersion]:
    return list(
        db.scalars(
            select(CustomizedResumeVersion)
            .where(
                CustomizedResumeVersion.customized_resume_id == customized_resume_id,
                CustomizedResumeVersion.user_id == user_id,
            )
            .order_by(CustomizedResumeVersion.version_number.desc())
        )
    )


def _resolve_active_version(
    container: CustomizedResume,
    versions: list[CustomizedResumeVersion],
) -> CustomizedResumeVersion | None:
    active = next((v for v in versions if v.id == container.active_version_id), None)
    if active is None:
        active = next((v for v in versions if v.is_active), versions[0] if versions else None)
    return active


def _build_detail_response(
    db: Session,
    user_id: uuid.UUID,
    job: Job,
    container: CustomizedResume | None,
) -> CustomizedResumeDetailResponse:
    if container is None:
        return CustomizedResumeDetailResponse(
            has_customized_resume=False,
            customized_resume_id=None,
            master_resume_version_id=None,
            job=_to_job_info(job),
            active_version=None,
            versions=[],
        )

    versions = _get_versions_desc(db, user_id, container.id)
    active = _resolve_active_version(container, versions)
    return CustomizedResumeDetailResponse(
        has_customized_resume=active is not None,
        customized_resume_id=container.id,
        master_resume_version_id=container.master_resume_version_id,
        job=_to_job_info(job),
        active_version=_to_version_detail(active) if active else None,
        versions=[_to_version_summary(v) for v in versions],
    )


def _compute_matched_keywords(data: StructuredResumeData, target_keywords: list[str]) -> list[str]:
    blob = " ".join(
        [
            data.professional_summary or "",
            *data.programming_languages,
            *data.frameworks,
            *data.technical_skills,
            *(p.description or "" for p in data.projects),
            *(" ".join(p.tech_stack) for p in data.projects),
            *(exp.description or "" for exp in data.work_experience),
            *(exp.description or "" for exp in data.internships),
        ]
    ).lower()
    matched: list[str] = []
    for kw in target_keywords:
        if re.search(rf"(?<![a-z0-9]){re.escape(kw.lower())}(?![a-z0-9])", blob):
            matched.append(kw)
    return matched


@router.get("", response_model=list[CustomizedResumeListItem])
def list_customized_resumes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CustomizedResumeListItem]:
    containers = list(
        db.scalars(
            select(CustomizedResume)
            .where(CustomizedResume.user_id == current_user.id)
            .order_by(CustomizedResume.updated_at.desc())
        )
    )
    items: list[CustomizedResumeListItem] = []
    for container in containers:
        job = db.scalar(select(Job).where(Job.id == container.job_id))
        if job is None:
            continue
        versions = _get_versions_desc(db, current_user.id, container.id)
        active = _resolve_active_version(container, versions)
        if active is None:
            continue
        items.append(
            CustomizedResumeListItem(
                customized_resume_id=container.id,
                job=_to_job_info(job),
                master_resume_version_id=container.master_resume_version_id,
                active_version=_to_version_summary(active),
            )
        )
    return items


@router.get("/by-job/{job_id}", response_model=CustomizedResumeDetailResponse)
def get_customized_resume_by_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CustomizedResumeDetailResponse:
    job = _get_job_or_404(db, current_user.id, job_id)
    container = db.scalar(
        select(CustomizedResume).where(
            CustomizedResume.user_id == current_user.id,
            CustomizedResume.job_id == job_id,
        )
    )
    return _build_detail_response(db, current_user.id, job, container)


@router.post("/generate", response_model=CustomizedResumeDetailResponse)
def generate_customized_resume(
    payload: GenerateCustomizedResumeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CustomizedResumeDetailResponse:
    master_version = _get_active_master_version(db, current_user.id)
    job = _get_job_or_404(db, current_user.id, payload.job_id)

    master_data = StructuredResumeData.model_validate(master_version.structured_data)
    result = customize_resume_for_job(master_data, job, template_name=payload.template_name)

    container = db.scalar(
        select(CustomizedResume).where(
            CustomizedResume.user_id == current_user.id,
            CustomizedResume.job_id == job.id,
        )
    )
    if container is None:
        container = CustomizedResume(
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
            select(func.max(CustomizedResumeVersion.version_number)).where(
                CustomizedResumeVersion.customized_resume_id == container.id
            )
        )
        next_version_number = (max_ver or 0) + 1
        db.execute(
            update(CustomizedResumeVersion)
            .where(CustomizedResumeVersion.customized_resume_id == container.id)
            .values(is_active=False)
        )

    new_version = CustomizedResumeVersion(
        customized_resume_id=container.id,
        user_id=current_user.id,
        job_id=job.id,
        master_resume_version_id=master_version.id,
        version_number=next_version_number,
        source_type="ai_generated",
        change_note=(
            payload.change_note
            or f"Generated {payload.template_name} resume for {job.title} from Master v{master_version.version_number}"
        ),
        template_name=payload.template_name,
        section_order=result.section_order,
        target_keywords=result.target_keywords,
        matched_keywords=result.matched_keywords,
        ats_notes=result.ats_notes,
        structured_data=result.structured_data.model_dump(mode="json"),
        generation_provider=result.provider,
        model_name=result.model_name,
        is_active=True,
    )
    db.add(new_version)
    db.flush()

    container.active_version_id = new_version.id
    db.commit()
    db.refresh(container)

    try:
        notify_job_event(
            db,
            user=current_user,
            notification_type="customized_resume_generated",
            job=job,
            extra_note=(
                f"Generated ATS {payload.template_name} resume v{new_version.version_number} "
                f"aligned to {len(result.matched_keywords)} matched keywords."
            ),
        )
    except Exception as exc:
        logger.warning("Non-fatal notification error on customization: %s", exc)

    return _build_detail_response(db, current_user.id, job, container)


@router.post("/{resume_id}/regenerate-section", response_model=CustomizedResumeDetailResponse)
def regenerate_section(
    resume_id: uuid.UUID,
    payload: RegenerateSectionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CustomizedResumeDetailResponse:
    container = _get_owned_customized_resume(db, current_user.id, resume_id)
    job = _get_job_or_404(db, current_user.id, container.job_id)

    master_version = db.scalar(
        select(MasterResumeVersion).where(
            MasterResumeVersion.id == container.master_resume_version_id,
            MasterResumeVersion.user_id == current_user.id,
        )
    )
    if master_version is None:
        master_version = _get_active_master_version(db, current_user.id)

    versions = _get_versions_desc(db, current_user.id, container.id)
    active = _resolve_active_version(container, versions)
    if active is None:
        raise AppException(
            status_code=404,
            code="VERSION_NOT_FOUND",
            message="No active customized resume version found.",
        )

    master_data = StructuredResumeData.model_validate(master_version.structured_data)
    current_tailored = StructuredResumeData.model_validate(active.structured_data)
    current_order = list(active.section_order or DEFAULT_SECTION_ORDER)

    result = regenerate_resume_section(
        master=master_data,
        current_tailored=current_tailored,
        current_section_order=current_order,
        job=job,
        section=payload.section,
        instructions=payload.instructions,
    )

    next_version_number = (versions[0].version_number if versions else 0) + 1
    db.execute(
        update(CustomizedResumeVersion)
        .where(CustomizedResumeVersion.customized_resume_id == container.id)
        .values(is_active=False)
    )

    new_version = CustomizedResumeVersion(
        customized_resume_id=container.id,
        user_id=current_user.id,
        job_id=job.id,
        master_resume_version_id=master_version.id,
        version_number=next_version_number,
        source_type="section_regenerated",
        change_note=f"Regenerated {payload.section.replace('_', ' ')}",
        template_name=active.template_name,
        section_order=result.section_order,
        target_keywords=result.target_keywords,
        matched_keywords=result.matched_keywords,
        ats_notes=result.ats_notes,
        structured_data=result.structured_data.model_dump(mode="json"),
        generation_provider=result.provider,
        model_name=result.model_name,
        is_active=True,
    )
    db.add(new_version)
    db.flush()

    container.active_version_id = new_version.id
    db.commit()
    db.refresh(container)

    return _build_detail_response(db, current_user.id, job, container)


@router.put("/{resume_id}", response_model=CustomizedResumeDetailResponse)
def update_customized_resume(
    resume_id: uuid.UUID,
    payload: CustomizedResumeUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CustomizedResumeDetailResponse:
    container = _get_owned_customized_resume(db, current_user.id, resume_id)
    job = _get_job_or_404(db, current_user.id, container.job_id)

    master_version = db.scalar(
        select(MasterResumeVersion).where(
            MasterResumeVersion.id == container.master_resume_version_id,
            MasterResumeVersion.user_id == current_user.id,
        )
    )
    if master_version is None:
        master_version = _get_active_master_version(db, current_user.id)

    master_data = StructuredResumeData.model_validate(master_version.structured_data)
    consistent_data = enforce_factual_consistency(master_data, payload.structured_data)

    versions = _get_versions_desc(db, current_user.id, container.id)
    active = _resolve_active_version(container, versions)

    section_order = [s for s in payload.section_order if s in DEFAULT_SECTION_ORDER]
    for s in DEFAULT_SECTION_ORDER:
        if s not in section_order:
            section_order.append(s)

    target_keywords = (
        list(active.target_keywords)
        if active and active.target_keywords
        else extract_target_keywords(job)
    )
    matched_keywords = _compute_matched_keywords(consistent_data, target_keywords)
    ats_notes = list(active.ats_notes) if active else []

    next_version_number = (versions[0].version_number if versions else 0) + 1
    db.execute(
        update(CustomizedResumeVersion)
        .where(CustomizedResumeVersion.customized_resume_id == container.id)
        .values(is_active=False)
    )

    new_version = CustomizedResumeVersion(
        customized_resume_id=container.id,
        user_id=current_user.id,
        job_id=job.id,
        master_resume_version_id=master_version.id,
        version_number=next_version_number,
        source_type="manual_edit",
        change_note=payload.change_note or "Manual edit to customized resume",
        template_name=payload.template_name,
        section_order=section_order,
        target_keywords=target_keywords,
        matched_keywords=matched_keywords,
        ats_notes=ats_notes,
        structured_data=consistent_data.model_dump(mode="json"),
        generation_provider="manual",
        model_name="user-edited",
        is_active=True,
    )
    db.add(new_version)
    db.flush()

    container.active_version_id = new_version.id
    db.commit()
    db.refresh(container)

    return _build_detail_response(db, current_user.id, job, container)


@router.post("/{resume_id}/versions/{version_id}/restore", response_model=CustomizedResumeDetailResponse)
def restore_customized_version(
    resume_id: uuid.UUID,
    version_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CustomizedResumeDetailResponse:
    container = _get_owned_customized_resume(db, current_user.id, resume_id)
    job = _get_job_or_404(db, current_user.id, container.job_id)

    target = db.scalar(
        select(CustomizedResumeVersion).where(
            CustomizedResumeVersion.id == version_id,
            CustomizedResumeVersion.customized_resume_id == container.id,
            CustomizedResumeVersion.user_id == current_user.id,
        )
    )
    if target is None:
        raise AppException(
            status_code=404,
            code="VERSION_NOT_FOUND",
            message="Requested customized resume version was not found.",
        )

    db.execute(
        update(CustomizedResumeVersion)
        .where(CustomizedResumeVersion.customized_resume_id == container.id)
        .values(is_active=False)
    )
    target.is_active = True
    container.active_version_id = target.id
    container.master_resume_version_id = target.master_resume_version_id
    db.commit()
    db.refresh(container)

    return _build_detail_response(db, current_user.id, job, container)


@router.get("/versions/{version_id}/download")
def download_customized_version(
    version_id: uuid.UUID,
    format: Literal["pdf", "docx"] = Query(default="pdf"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    version = db.scalar(
        select(CustomizedResumeVersion).where(
            CustomizedResumeVersion.id == version_id,
            CustomizedResumeVersion.user_id == current_user.id,
        )
    )
    if version is None:
        raise AppException(
            status_code=404,
            code="VERSION_NOT_FOUND",
            message="Customized resume version not found.",
        )

    job = db.scalar(select(Job).where(Job.id == version.job_id))
    data = StructuredResumeData.model_validate(version.structured_data)
    section_order = list(version.section_order or DEFAULT_SECTION_ORDER)

    company_slug = _safe_filename(job.company_name if job else "company")
    title_slug = _safe_filename(job.title if job else "role")
    base_name = f"Ruru-Resume-{company_slug}-{title_slug}-v{version.version_number}"

    if format == "docx":
        content = render_resume_docx(
            data,
            section_order=section_order,
            template_name=version.template_name,
        )
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{base_name}.docx"'},
        )

    content = render_resume_pdf(
        data,
        section_order=section_order,
        template_name=version.template_name,
    )
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{base_name}.pdf"'},
    )
