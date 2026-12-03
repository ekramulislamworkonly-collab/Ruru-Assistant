from datetime import date, datetime, time, timezone
import logging
import re
from typing import Literal
import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import AppException
from app.db.session import get_db
from app.models.application import ApplicationActivityLog, JobApplication
from app.models.cover_letter import CoverLetter, CoverLetterVersion
from app.models.customized_resume import CustomizedResume, CustomizedResumeVersion
from app.models.job import Job
from app.models.job_match import JobMatchAnalysis
from app.models.job_source import JobSource
from app.models.resume import MasterResume, MasterResumeVersion
from app.models.user import User
from app.schemas.application import (
    ApplicationActivityLogResponse,
    ApplicationAdapterInfo,
    ApplicationJobSummary,
    ApplicationPipelineCandidate,
    ApproveApplicationRequest,
    ConfirmPendingApplicationRequest,
    DashboardStatsResponse,
    JobApplicationResponse,
    ManualSubmitRequest,
    PrepareApplicationRequest,
    UpdateApplicationNotesRequest,
    UpdateApplicationStatusRequest,
)
from app.schemas.resume import StructuredResumeData
from app.services.applications.base import now_iso
from app.services.applications.engine import (
    build_candidate_application_data,
    prepare_application_with_playwright,
    submit_approved_application_with_playwright,
)
from app.services.applications.registry import get_registered_adapters
from app.services.customization.document_builder import (
    DEFAULT_SECTION_ORDER,
    render_resume_docx,
    render_resume_pdf,
)
from app.services.notifications.mailer import notify_job_event

logger = logging.getLogger("ruru.applications.api")
router = APIRouter(prefix="/applications", tags=["Job Applications"])

ACTIVE_DUPLICATE_BLOCK_STATUSES = (
    "Submitted",
    "Under Review",
    "Interview Scheduled",
    "Confirmation Pending",
)


def _safe_filename(text: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", (text or "resume").strip()).strip("-.")
    return slug[:60] or "resume"


def _record_activity(
    db: Session,
    *,
    user_id: uuid.UUID,
    application_id: uuid.UUID,
    event_type: str,
    message: str,
    from_status: str | None = None,
    to_status: str | None = None,
    details: dict | None = None,
) -> None:
    entry = ApplicationActivityLog(
        application_id=application_id,
        user_id=user_id,
        event_type=event_type,
        from_status=from_status,
        to_status=to_status,
        message=message,
        details=details or {},
    )
    db.add(entry)


def _to_job_summary(job: Job) -> ApplicationJobSummary:
    return ApplicationJobSummary(
        id=job.id,
        title=job.title,
        company_name=job.company_name,
        description=job.description,
        location=job.location,
        employment_type=job.employment_type,
        application_url=job.application_url,
        primary_source_name=job.primary_source_name,
    )


def _resolve_match_score(db: Session, user_id: uuid.UUID, job_id: uuid.UUID) -> int | None:
    return db.scalar(
        select(JobMatchAnalysis.overall_score)
        .where(
            JobMatchAnalysis.user_id == user_id,
            JobMatchAnalysis.job_id == job_id,
        )
        .order_by(JobMatchAnalysis.updated_at.desc())
    )


def _to_response(db: Session, app_row: JobApplication, job: Job) -> JobApplicationResponse:
    match_score = app_row.match_score_snapshot
    if match_score is None:
        match_score = _resolve_match_score(db, app_row.user_id, job.id)

    resume_ver_num: int | None = None
    if app_row.customized_resume_version_id is not None:
        resume_ver_num = db.scalar(
            select(CustomizedResumeVersion.version_number).where(
                CustomizedResumeVersion.id == app_row.customized_resume_version_id
            )
        )

    cover_ver_num: int | None = None
    if app_row.cover_letter_version_id is not None:
        cover_ver_num = db.scalar(
            select(CoverLetterVersion.version_number).where(
                CoverLetterVersion.id == app_row.cover_letter_version_id
            )
        )

    return JobApplicationResponse(
        id=app_row.id,
        job_id=app_row.job_id,
        job=_to_job_summary(job),
        customized_resume_version_id=app_row.customized_resume_version_id,
        cover_letter_version_id=app_row.cover_letter_version_id,
        customized_resume_version_number=resume_ver_num,
        cover_letter_version_number=cover_ver_num,
        match_score=match_score,
        notes=app_row.notes,
        status=app_row.status,  # type: ignore[arg-type]
        adapter_name=app_row.adapter_name,
        target_url=app_row.target_url,
        is_test_mode=app_row.is_test_mode,
        automation_supported=app_row.automation_supported,
        execution_mode=app_row.execution_mode,
        blocked_reason=app_row.blocked_reason,
        detected_fields=app_row.detected_fields or [],
        filled_payload=app_row.filled_payload or {},
        unknown_questions=app_row.unknown_questions or [],
        legal_declarations=app_row.legal_declarations or [],
        resume_attached=app_row.resume_attached,
        cover_letter_attached=app_row.cover_letter_attached,
        user_approved=app_row.user_approved,
        approved_at=app_row.approved_at,
        confirmation_id=app_row.confirmation_id,
        confirmation_message=app_row.confirmation_message,
        confirmation_url=app_row.confirmation_url,
        submitted_at=app_row.submitted_at,
        last_error=app_row.last_error,
        step_logs=app_row.step_logs or [],
        created_at=app_row.created_at,
        updated_at=app_row.updated_at,
    )


def _get_owned_job(db: Session, user_id: uuid.UUID, job_id: uuid.UUID) -> Job:
    job = db.scalar(select(Job).where(Job.id == job_id, Job.user_id == user_id))
    if job is None:
        raise AppException(status_code=404, code="JOB_NOT_FOUND", message="Job not found.")
    return job


def _get_owned_application(
    db: Session, user_id: uuid.UUID, application_id: uuid.UUID
) -> tuple[JobApplication, Job]:
    app_row = db.scalar(
        select(JobApplication).where(
            JobApplication.id == application_id,
            JobApplication.user_id == user_id,
        )
    )
    if app_row is None:
        raise AppException(
            status_code=404,
            code="APPLICATION_NOT_FOUND",
            message="Application record not found.",
        )
    job = _get_owned_job(db, user_id, app_row.job_id)
    return app_row, job


def _resolve_active_master(db: Session, user_id: uuid.UUID) -> MasterResumeVersion | None:
    master = db.scalar(select(MasterResume).where(MasterResume.user_id == user_id))
    if master is None:
        return None
    if master.active_version_id:
        ver = db.scalar(
            select(MasterResumeVersion).where(
                MasterResumeVersion.id == master.active_version_id,
                MasterResumeVersion.user_id == user_id,
            )
        )
        if ver:
            return ver
    return db.scalar(
        select(MasterResumeVersion)
        .where(
            MasterResumeVersion.master_resume_id == master.id,
            MasterResumeVersion.user_id == user_id,
        )
        .order_by(MasterResumeVersion.version_number.desc())
    )


def _resolve_customized_resume(
    db: Session,
    user_id: uuid.UUID,
    job_id: uuid.UUID,
    requested_id: uuid.UUID | None,
) -> CustomizedResumeVersion | None:
    if requested_id is not None:
        ver = db.scalar(
            select(CustomizedResumeVersion).where(
                CustomizedResumeVersion.id == requested_id,
                CustomizedResumeVersion.user_id == user_id,
            )
        )
        if ver is None:
            raise AppException(
                status_code=404,
                code="CUSTOMIZED_RESUME_NOT_FOUND",
                message="Selected customized resume version not found.",
            )
        return ver

    container = db.scalar(
        select(CustomizedResume).where(
            CustomizedResume.user_id == user_id,
            CustomizedResume.job_id == job_id,
        )
    )
    if container is None:
        return None
    if container.active_version_id:
        ver = db.scalar(
            select(CustomizedResumeVersion).where(
                CustomizedResumeVersion.id == container.active_version_id,
                CustomizedResumeVersion.user_id == user_id,
            )
        )
        if ver:
            return ver
    return db.scalar(
        select(CustomizedResumeVersion)
        .where(
            CustomizedResumeVersion.customized_resume_id == container.id,
            CustomizedResumeVersion.user_id == user_id,
        )
        .order_by(CustomizedResumeVersion.version_number.desc())
    )


def _resolve_cover_letter(
    db: Session,
    user_id: uuid.UUID,
    job_id: uuid.UUID,
    requested_id: uuid.UUID | None,
) -> CoverLetterVersion | None:
    if requested_id is not None:
        ver = db.scalar(
            select(CoverLetterVersion).where(
                CoverLetterVersion.id == requested_id,
                CoverLetterVersion.user_id == user_id,
            )
        )
        if ver is None:
            raise AppException(
                status_code=404,
                code="COVER_LETTER_NOT_FOUND",
                message="Selected cover letter version not found.",
            )
        return ver

    container = db.scalar(
        select(CoverLetter).where(
            CoverLetter.user_id == user_id,
            CoverLetter.job_id == job_id,
        )
    )
    if container is None:
        return None
    if container.active_version_id:
        ver = db.scalar(
            select(CoverLetterVersion).where(
                CoverLetterVersion.id == container.active_version_id,
                CoverLetterVersion.user_id == user_id,
            )
        )
        if ver:
            return ver
    return db.scalar(
        select(CoverLetterVersion)
        .where(
            CoverLetterVersion.cover_letter_id == container.id,
            CoverLetterVersion.user_id == user_id,
        )
        .order_by(CoverLetterVersion.version_number.desc())
    )


@router.get("/adapters", response_model=list[ApplicationAdapterInfo])
def list_application_adapters(
    _current_user: User = Depends(get_current_user),
) -> list[ApplicationAdapterInfo]:
    return [
        ApplicationAdapterInfo(
            name=adapter.name,
            label=adapter.label,
            tested_and_supported=adapter.tested_and_supported,
            notes=adapter.notes,
        )
        for adapter in get_registered_adapters()
    ]


@router.get("/stats", response_model=DashboardStatsResponse)
def get_dashboard_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardStatsResponse:
    """Compute live database statistics for Overview Dashboard and Application Tracking."""
    uid = current_user.id

    discovered_jobs_count = int(
        db.scalar(select(func.count(Job.id)).where(Job.user_id == uid)) or 0
    )
    master_resume_versions_count = int(
        db.scalar(
            select(func.count(MasterResumeVersion.id)).where(MasterResumeVersion.user_id == uid)
        )
        or 0
    )
    connected_sources_count = int(
        db.scalar(select(func.count(JobSource.id)).where(JobSource.user_id == uid)) or 0
    )
    enabled_sources_count = int(
        db.scalar(
            select(func.count(JobSource.id)).where(
                JobSource.user_id == uid,
                JobSource.is_enabled.is_(True),
            )
        )
        or 0
    )
    match_analyses_count = int(
        db.scalar(
            select(func.count(JobMatchAnalysis.id)).where(JobMatchAnalysis.user_id == uid)
        )
        or 0
    )
    customized_resumes_count = int(
        db.scalar(
            select(func.count(CustomizedResume.id)).where(CustomizedResume.user_id == uid)
        )
        or 0
    )
    cover_letters_count = int(
        db.scalar(select(func.count(CoverLetter.id)).where(CoverLetter.user_id == uid)) or 0
    )

    app_statuses = list(
        db.scalars(select(JobApplication.status).where(JobApplication.user_id == uid))
    )
    breakdown: dict[str, int] = {}
    for st in app_statuses:
        breakdown[st] = breakdown.get(st, 0) + 1

    return DashboardStatsResponse(
        discovered_jobs_count=discovered_jobs_count,
        master_resume_versions_count=master_resume_versions_count,
        has_master_resume=master_resume_versions_count > 0,
        connected_sources_count=connected_sources_count,
        enabled_sources_count=enabled_sources_count,
        match_analyses_count=match_analyses_count,
        customized_resumes_count=customized_resumes_count,
        cover_letters_count=cover_letters_count,
        total_applications_count=len(app_statuses),
        submitted_applications_count=breakdown.get("Submitted", 0),
        under_review_count=breakdown.get("Under Review", 0),
        interview_scheduled_count=breakdown.get("Interview Scheduled", 0),
        awaiting_approval_count=breakdown.get("Awaiting Approval", 0),
        status_breakdown=breakdown,
    )


@router.get("/pipeline", response_model=list[ApplicationPipelineCandidate])
def list_application_pipeline(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApplicationPipelineCandidate]:
    jobs = list(
        db.scalars(
            select(Job)
            .where(Job.user_id == current_user.id)
            .order_by(Job.discovered_at.desc())
        )
    )
    existing_apps = {
        row.job_id: row
        for row in db.scalars(
            select(JobApplication).where(JobApplication.user_id == current_user.id)
        )
    }
    matched_job_ids = set(
        db.scalars(
            select(JobMatchAnalysis.job_id).where(JobMatchAnalysis.user_id == current_user.id)
        )
    )
    custom_resumes = {
        row.job_id: row
        for row in db.scalars(
            select(CustomizedResume).where(CustomizedResume.user_id == current_user.id)
        )
    }
    cover_letters = {
        row.job_id: row
        for row in db.scalars(
            select(CoverLetter).where(CoverLetter.user_id == current_user.id)
        )
    }

    rows: list[ApplicationPipelineCandidate] = []
    for job in jobs:
        app_row = existing_apps.get(job.id)
        cust = custom_resumes.get(job.id)
        cl = cover_letters.get(job.id)
        has_match = job.id in matched_job_ids
        has_resume = cust is not None and cust.active_version_id is not None
        has_cl = cl is not None and cl.active_version_id is not None

        if app_row is not None:
            stage = app_row.status
        elif has_resume:
            stage = "Resume Generated"
        elif has_match:
            stage = "Analyzed"
        else:
            stage = "Discovered"

        rows.append(
            ApplicationPipelineCandidate(
                job=_to_job_summary(job),
                application_id=app_row.id if app_row else None,
                computed_stage=stage,  # type: ignore[arg-type]
                has_match_analysis=has_match,
                has_customized_resume=has_resume,
                customized_resume_version_id=cust.active_version_id if cust else None,
                has_cover_letter=has_cl,
                cover_letter_version_id=cl.active_version_id if cl else None,
                confirmation_id=app_row.confirmation_id if app_row else None,
                submitted_at=app_row.submitted_at if app_row else None,
            )
        )
    return rows


def _as_aware_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@router.get("", response_model=list[JobApplicationResponse])
def list_applications(
    q: str | None = Query(default=None),
    company: str | None = Query(default=None),
    status: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobApplicationResponse]:
    apps = list(
        db.scalars(
            select(JobApplication)
            .where(JobApplication.user_id == current_user.id)
            .order_by(JobApplication.updated_at.desc())
        )
    )
    q_lower = q.strip().lower() if q and q.strip() else None
    company_lower = company.strip().lower() if company and company.strip() else None
    status_filter = status.strip() if status and status.strip() else None

    from_dt = (
        datetime.combine(date_from, time.min, tzinfo=timezone.utc) if date_from else None
    )
    to_dt = datetime.combine(date_to, time.max, tzinfo=timezone.utc) if date_to else None

    results: list[JobApplicationResponse] = []
    for app_row in apps:
        if status_filter and app_row.status != status_filter:
            continue
        job = db.scalar(
            select(Job).where(Job.id == app_row.job_id, Job.user_id == current_user.id)
        )
        if not job:
            continue

        if company_lower and company_lower not in job.company_name.lower():
            continue

        ref_dt = _as_aware_utc(app_row.submitted_at or app_row.updated_at)
        if from_dt and ref_dt < from_dt:
            continue
        if to_dt and ref_dt > to_dt:
            continue

        if q_lower:
            haystack = " ".join(
                [
                    job.title,
                    job.company_name,
                    job.primary_source_name,
                    app_row.confirmation_id or "",
                    app_row.notes or "",
                    app_row.status,
                ]
            ).lower()
            if q_lower not in haystack:
                continue

        results.append(_to_response(db, app_row, job))
    return results


@router.get("/{application_id}", response_model=JobApplicationResponse)
def get_application(
    application_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobApplicationResponse:
    app_row, job = _get_owned_application(db, current_user.id, application_id)
    return _to_response(db, app_row, job)


@router.post("/prepare", response_model=JobApplicationResponse)
def prepare_application(
    payload: PrepareApplicationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobApplicationResponse:
    job = _get_owned_job(db, current_user.id, payload.job_id)

    existing = db.scalar(
        select(JobApplication).where(
            JobApplication.user_id == current_user.id,
            JobApplication.job_id == job.id,
        )
    )
    if existing is not None and existing.status in ACTIVE_DUPLICATE_BLOCK_STATUSES:
        raise AppException(
            status_code=409,
            code="DUPLICATE_APPLICATION",
            message=(
                f"Duplicate application prevented: this job is already marked '{existing.status}'."
            ),
        )

    master_ver = _resolve_active_master(db, current_user.id)
    if master_ver is None:
        raise AppException(
            status_code=400,
            code="MASTER_RESUME_REQUIRED",
            message="Upload and save your Master Resume before preparing an application.",
        )

    custom_ver = _resolve_customized_resume(
        db, current_user.id, job.id, payload.customized_resume_version_id
    )
    cover_ver = _resolve_cover_letter(
        db, current_user.id, job.id, payload.cover_letter_version_id
    )
    match_score = _resolve_match_score(db, current_user.id, job.id)

    candidate_data = build_candidate_application_data(
        user=current_user,
        master_version=master_ver,
        customized_resume_version=custom_ver,
        cover_letter_version=cover_ver,
        job=job,
    )

    prepared = prepare_application_with_playwright(
        job=job,
        data=candidate_data,
        test_mode=payload.test_mode,
        mock_scenario=payload.mock_scenario,
    )

    prev_status = existing.status if existing is not None else None
    if existing is None:
        existing = JobApplication(
            user_id=current_user.id,
            job_id=job.id,
            target_url=prepared.target_url,
        )
        db.add(existing)

    existing.customized_resume_version_id = custom_ver.id if custom_ver else None
    existing.cover_letter_version_id = cover_ver.id if cover_ver else None
    existing.match_score_snapshot = match_score
    existing.status = "Awaiting Approval"
    existing.adapter_name = prepared.adapter_name
    existing.target_url = prepared.target_url
    existing.is_test_mode = payload.test_mode
    existing.automation_supported = prepared.automation_supported
    existing.execution_mode = prepared.execution_mode
    existing.blocked_reason = prepared.blocked_reason
    existing.detected_fields = prepared.detected_fields
    existing.filled_payload = prepared.filled_payload
    existing.unknown_questions = prepared.unknown_questions
    existing.legal_declarations = prepared.legal_declarations
    existing.resume_attached = prepared.resume_attached
    existing.cover_letter_attached = prepared.cover_letter_attached
    existing.user_approved = False
    existing.approved_at = None
    existing.last_error = prepared.error_message
    existing.step_logs = prepared.step_logs

    db.flush()
    _record_activity(
        db,
        user_id=current_user.id,
        application_id=existing.id,
        event_type="prepared",
        from_status=prev_status,
        to_status="Awaiting Approval",
        message=(
            f"Prepared application via {prepared.adapter_name} ({prepared.execution_mode})"
            + (f" — {prepared.blocked_reason}" if prepared.blocked_reason else ".")
        ),
        details={"adapter_name": prepared.adapter_name, "test_mode": payload.test_mode},
    )

    db.commit()
    db.refresh(existing)

    try:
        notify_job_event(
            db,
            user=current_user,
            notification_type="application_awaiting_approval",
            job=job,
            application=existing,
            extra_note="Prepared draft is awaiting your explicit review and approval.",
        )
    except Exception as exc:
        logger.warning("Non-fatal notification error on prepare: %s", exc)

    return _to_response(db, existing, job)


@router.post("/{application_id}/approve", response_model=JobApplicationResponse)
def approve_application(
    application_id: uuid.UUID,
    payload: ApproveApplicationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobApplicationResponse:
    app_row, job = _get_owned_application(db, current_user.id, application_id)

    if app_row.status in ACTIVE_DUPLICATE_BLOCK_STATUSES:
        raise AppException(
            status_code=409,
            code="DUPLICATE_APPLICATION",
            message=f"Application is already '{app_row.status}' and cannot be re-approved.",
        )

    updated_questions: list[dict] = []
    missing_questions: list[str] = []
    for item in app_row.unknown_questions or []:
        q = dict(item)
        key = str(q.get("key", ""))
        if key in payload.answers:
            q["answer"] = payload.answers[key].strip()
        if q.get("required") and not str(q.get("answer", "")).strip():
            missing_questions.append(str(q.get("label") or key))
        updated_questions.append(q)

    accepted_set = set(payload.accepted_legal_keys)
    updated_legal: list[dict] = []
    missing_legal: list[str] = []
    for item in app_row.legal_declarations or []:
        leg = dict(item)
        key = str(leg.get("key", ""))
        leg["accepted"] = key in accepted_set
        if leg.get("required") and not leg["accepted"]:
            missing_legal.append(str(leg.get("label") or key))
        updated_legal.append(leg)

    app_row.unknown_questions = updated_questions
    app_row.legal_declarations = updated_legal

    if not payload.approve:
        app_row.user_approved = False
        app_row.approved_at = None
        app_row.status = "Awaiting Approval"
        db.commit()
        db.refresh(app_row)
        return _to_response(db, app_row, job)

    if missing_questions:
        raise AppException(
            status_code=422,
            code="UNANSWERED_QUESTIONS",
            message=f"Please answer all required application questions first: {'; '.join(missing_questions)}",
        )

    if missing_legal:
        raise AppException(
            status_code=422,
            code="LEGAL_DECLARATION_REQUIRED",
            message="You must explicitly read and accept all required legal declarations before approval.",
        )

    prev_status = app_row.status
    logs = list(app_row.step_logs or [])
    logs.append(
        {
            "step": "user_approval",
            "status": "ok",
            "message": "Explicit user approval recorded with answered questions and legal declarations.",
            "timestamp": now_iso(),
        }
    )

    app_row.user_approved = True
    app_row.approved_at = datetime.now(timezone.utc)
    app_row.status = "Ready to Apply"
    app_row.step_logs = logs
    app_row.last_error = None

    _record_activity(
        db,
        user_id=current_user.id,
        application_id=app_row.id,
        event_type="approved",
        from_status=prev_status,
        to_status="Ready to Apply",
        message="User explicitly approved prepared responses and legal declarations.",
    )

    db.commit()
    db.refresh(app_row)
    return _to_response(db, app_row, job)


@router.post("/{application_id}/submit", response_model=JobApplicationResponse)
def submit_approved_application(
    application_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobApplicationResponse:
    app_row, job = _get_owned_application(db, current_user.id, application_id)

    if app_row.status in ACTIVE_DUPLICATE_BLOCK_STATUSES:
        raise AppException(
            status_code=409,
            code="DUPLICATE_APPLICATION",
            message=f"Duplicate submission blocked: application is already '{app_row.status}'.",
        )

    if not app_row.user_approved or app_row.status != "Ready to Apply":
        raise AppException(
            status_code=403,
            code="APPROVAL_REQUIRED",
            message="Explicit user approval is required before submitting this application.",
        )

    if not app_row.automation_supported or app_row.execution_mode != "playwright":
        raise AppException(
            status_code=400,
            code="MANUAL_APPLICATION_REQUIRED",
            message="This site requires manual application; use the Manual Application kit instead.",
        )

    if not app_row.customized_resume_version_id:
        raise AppException(
            status_code=422,
            code="CUSTOMIZED_RESUME_REQUIRED",
            message="Please generate a job-specific customized resume before automated submission.",
        )

    answers: dict[str, str] = {}
    for q in app_row.unknown_questions or []:
        key = str(q.get("key", ""))
        ans = str(q.get("answer", "")).strip()
        if q.get("required") and not ans:
            raise AppException(
                status_code=422,
                code="UNANSWERED_QUESTIONS",
                message="All required employer questions must be answered prior to submission.",
            )
        if key:
            answers[key] = ans

    accepted_legal_keys: list[str] = []
    for leg in app_row.legal_declarations or []:
        key = str(leg.get("key", ""))
        accepted = bool(leg.get("accepted"))
        if leg.get("required") and not accepted:
            raise AppException(
                status_code=422,
                code="LEGAL_DECLARATION_REQUIRED",
                message="Legal declarations must be explicitly accepted before submission.",
            )
        if accepted and key:
            accepted_legal_keys.append(key)

    master_ver = _resolve_active_master(db, current_user.id)
    custom_ver = _resolve_customized_resume(
        db, current_user.id, job.id, app_row.customized_resume_version_id
    )
    cover_ver = _resolve_cover_letter(
        db, current_user.id, job.id, app_row.cover_letter_version_id
    )
    candidate_data = build_candidate_application_data(
        user=current_user,
        master_version=master_ver,
        customized_resume_version=custom_ver,
        cover_letter_version=cover_ver,
        job=job,
    )

    result = submit_approved_application_with_playwright(
        job=job,
        target_url=app_row.target_url,
        is_test_mode=app_row.is_test_mode,
        data=candidate_data,
        approved_answers=answers,
        accepted_legal_keys=accepted_legal_keys,
    )

    prev_status = app_row.status
    logs = list(app_row.step_logs or []) + list(result.step_logs or [])
    app_row.step_logs = logs
    app_row.status = result.outcome_status
    app_row.confirmation_url = result.confirmation_url
    app_row.confirmation_message = result.confirmation_message

    if result.outcome_status == "Submitted":
        app_row.confirmation_id = result.confirmation_id
        app_row.submitted_at = datetime.now(timezone.utc)
        app_row.last_error = None
        _record_activity(
            db,
            user_id=current_user.id,
            application_id=app_row.id,
            event_type="submitted",
            from_status=prev_status,
            to_status="Submitted",
            message=f"Application submitted & confirmed via Playwright (Ref: {result.confirmation_id or 'verified'}).",
            details={"confirmation_id": result.confirmation_id},
        )
    elif result.outcome_status == "Confirmation Pending":
        app_row.confirmation_id = None
        app_row.submitted_at = datetime.now(timezone.utc)
        app_row.last_error = None
        _record_activity(
            db,
            user_id=current_user.id,
            application_id=app_row.id,
            event_type="confirmation_pending",
            from_status=prev_status,
            to_status="Confirmation Pending",
            message="Portal returned queued/ambiguous receipt; confirmation pending.",
        )
    else:
        app_row.last_error = result.error_message or "Submission failed during verification."
        _record_activity(
            db,
            user_id=current_user.id,
            application_id=app_row.id,
            event_type="failed",
            from_status=prev_status,
            to_status="Failed",
            message=app_row.last_error,
        )

    db.commit()
    db.refresh(app_row)

    try:
        if app_row.status == "Submitted":
            notify_job_event(
                db,
                user=current_user,
                notification_type="application_submitted",
                job=job,
                application=app_row,
                extra_note=f"Confirmed Ref: {app_row.confirmation_id or 'verified'}",
            )
        elif app_row.status == "Failed":
            notify_job_event(
                db,
                user=current_user,
                notification_type="application_failed",
                job=job,
                application=app_row,
                extra_note=app_row.last_error,
            )
    except Exception as exc:
        logger.warning("Non-fatal notification error on submit: %s", exc)

    return _to_response(db, app_row, job)


@router.post("/{application_id}/manual-submit", response_model=JobApplicationResponse)
def record_manual_submission(
    application_id: uuid.UUID,
    payload: ManualSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobApplicationResponse:
    app_row, job = _get_owned_application(db, current_user.id, application_id)

    if app_row.status in ACTIVE_DUPLICATE_BLOCK_STATUSES:
        raise AppException(
            status_code=409,
            code="DUPLICATE_APPLICATION",
            message=f"This application is already marked '{app_row.status}'.",
        )

    if not payload.pending_verification and not (payload.confirmation_id or "").strip():
        if not (payload.confirmation_message or "").strip():
            raise AppException(
                status_code=422,
                code="CONFIRMATION_REQUIRED",
                message="Provide a confirmation ID/note or choose Confirmation Pending.",
            )

    prev_status = app_row.status
    new_status = "Confirmation Pending" if payload.pending_verification else "Submitted"
    logs = list(app_row.step_logs or [])
    logs.append(
        {
            "step": "manual_submission",
            "status": "ok" if new_status == "Submitted" else "warning",
            "message": f"User recorded manual application submission ({new_status}).",
            "timestamp": now_iso(),
        }
    )

    app_row.status = new_status
    app_row.confirmation_id = (payload.confirmation_id or "").strip() or None
    app_row.confirmation_message = (payload.confirmation_message or "").strip() or None
    app_row.confirmation_url = (payload.confirmation_url or "").strip() or app_row.target_url
    app_row.submitted_at = datetime.now(timezone.utc)
    app_row.user_approved = True
    app_row.approved_at = app_row.approved_at or datetime.now(timezone.utc)
    app_row.last_error = None
    app_row.step_logs = logs

    _record_activity(
        db,
        user_id=current_user.id,
        application_id=app_row.id,
        event_type="manual_submitted",
        from_status=prev_status,
        to_status=new_status,
        message=f"Recorded manual submission ({app_row.confirmation_id or new_status}).",
    )

    db.commit()
    db.refresh(app_row)

    try:
        if app_row.status == "Submitted":
            notify_job_event(
                db,
                user=current_user,
                notification_type="application_submitted",
                job=job,
                application=app_row,
                extra_note=f"Manual submission recorded ({app_row.confirmation_id or 'confirmed'}).",
            )
    except Exception as exc:
        logger.warning("Non-fatal notification error on manual submit: %s", exc)

    return _to_response(db, app_row, job)


@router.post("/{application_id}/confirm", response_model=JobApplicationResponse)
def confirm_pending_application(
    application_id: uuid.UUID,
    payload: ConfirmPendingApplicationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobApplicationResponse:
    app_row, job = _get_owned_application(db, current_user.id, application_id)

    if app_row.status != "Confirmation Pending":
        raise AppException(
            status_code=400,
            code="NOT_PENDING_CONFIRMATION",
            message="Only applications in 'Confirmation Pending' status can be finalized.",
        )

    prev_status = app_row.status
    logs = list(app_row.step_logs or [])
    logs.append(
        {
            "step": "confirmation_verified",
            "status": "ok",
            "message": f"User verified submission confirmation ({payload.confirmation_id or 'confirmed'}).",
            "timestamp": now_iso(),
        }
    )

    app_row.status = "Submitted"
    app_row.confirmation_id = (payload.confirmation_id or "").strip() or app_row.confirmation_id
    app_row.confirmation_message = payload.confirmation_message.strip()
    app_row.confirmation_url = (payload.confirmation_url or "").strip() or app_row.confirmation_url
    app_row.step_logs = logs

    _record_activity(
        db,
        user_id=current_user.id,
        application_id=app_row.id,
        event_type="confirmed",
        from_status=prev_status,
        to_status="Submitted",
        message=f"Confirmation verified ({app_row.confirmation_id or 'confirmed'}): {app_row.confirmation_message}",
    )

    db.commit()
    db.refresh(app_row)
    return _to_response(db, app_row, job)


@router.patch("/{application_id}/status", response_model=JobApplicationResponse)
def update_application_status(
    application_id: uuid.UUID,
    payload: UpdateApplicationStatusRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobApplicationResponse:
    """Manually update an application's tracking status and append an activity log entry."""
    app_row, job = _get_owned_application(db, current_user.id, application_id)
    prev_status = app_row.status

    app_row.status = payload.status
    if payload.status == "Submitted" and app_row.submitted_at is None:
        app_row.submitted_at = datetime.now(timezone.utc)

    note_suffix = f" — {payload.note.strip()}" if payload.note and payload.note.strip() else ""
    _record_activity(
        db,
        user_id=current_user.id,
        application_id=app_row.id,
        event_type="status_changed",
        from_status=prev_status,
        to_status=payload.status,
        message=f"Status updated from '{prev_status}' to '{payload.status}'{note_suffix}",
        details={"note": payload.note.strip() if payload.note else None},
    )

    db.commit()
    db.refresh(app_row)

    try:
        if payload.status == "Interview Scheduled":
            notify_job_event(
                db,
                user=current_user,
                notification_type="interview_reminder",
                job=job,
                application=app_row,
                relevant_dates={
                    "Status Updated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                },
                extra_note=payload.note
                or "Interview Scheduled — review your submitted resume and job description.",
            )
        elif payload.status == "Submitted":
            notify_job_event(
                db,
                user=current_user,
                notification_type="application_submitted",
                job=job,
                application=app_row,
            )
        elif payload.status == "Failed":
            notify_job_event(
                db,
                user=current_user,
                notification_type="application_failed",
                job=job,
                application=app_row,
                extra_note=payload.note or app_row.last_error,
            )
    except Exception as exc:
        logger.warning("Non-fatal notification error on status update: %s", exc)

    return _to_response(db, app_row, job)


@router.patch("/{application_id}/notes", response_model=JobApplicationResponse)
def update_application_notes(
    application_id: uuid.UUID,
    payload: UpdateApplicationNotesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobApplicationResponse:
    """Update persistent notes on an application and log the activity."""
    app_row, job = _get_owned_application(db, current_user.id, application_id)
    cleaned = payload.notes.strip() if payload.notes and payload.notes.strip() else None
    app_row.notes = cleaned

    _record_activity(
        db,
        user_id=current_user.id,
        application_id=app_row.id,
        event_type="note_updated",
        from_status=app_row.status,
        to_status=app_row.status,
        message="Updated application notes." if cleaned else "Cleared application notes.",
    )

    db.commit()
    db.refresh(app_row)
    return _to_response(db, app_row, job)


@router.get("/{application_id}/activity", response_model=list[ApplicationActivityLogResponse])
def get_application_activity_logs(
    application_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApplicationActivityLogResponse]:
    """Return chronological database activity logs for a single owned application."""
    app_row, _job = _get_owned_application(db, current_user.id, application_id)
    logs = list(
        db.scalars(
            select(ApplicationActivityLog)
            .where(
                ApplicationActivityLog.application_id == app_row.id,
                ApplicationActivityLog.user_id == current_user.id,
            )
            .order_by(ApplicationActivityLog.created_at.desc())
        )
    )
    return [ApplicationActivityLogResponse.model_validate(entry) for entry in logs]


@router.get("/{application_id}/resume/download")
def download_application_exact_resume(
    application_id: uuid.UUID,
    format: Literal["pdf", "docx"] = Query(default="pdf"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Download the exact CustomizedResumeVersion snapshot attached to this application."""
    app_row, job = _get_owned_application(db, current_user.id, application_id)
    if app_row.customized_resume_version_id is None:
        raise AppException(
            status_code=404,
            code="APPLICATION_RESUME_NOT_FOUND",
            message="No customized resume version is attached to this application.",
        )

    version = db.scalar(
        select(CustomizedResumeVersion).where(
            CustomizedResumeVersion.id == app_row.customized_resume_version_id,
            CustomizedResumeVersion.user_id == current_user.id,
        )
    )
    if version is None:
        raise AppException(
            status_code=404,
            code="APPLICATION_RESUME_NOT_FOUND",
            message="Attached customized resume version could not be found.",
        )

    data = StructuredResumeData.model_validate(version.structured_data)
    section_order = list(version.section_order or DEFAULT_SECTION_ORDER)
    base_name = (
        f"Ruru-Application-{_safe_filename(job.company_name)}-"
        f"{_safe_filename(job.title)}-v{version.version_number}"
    )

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
