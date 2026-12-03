import logging
from typing import Literal
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import AppException
from app.db.session import get_db
from app.models.job import Job
from app.models.job_match import JobMatchAnalysis, JobMatchingPreference
from app.models.resume import MasterResume, MasterResumeVersion
from app.models.user import User
from app.schemas.matching import (
    JobMatchAnalysisResponse,
    JobMatchStructuredResult,
    MatchedJobSummary,
    MatchingPreferencesPayload,
    MatchingPreferencesResponse,
    RunMatchingRequest,
    RunMatchingResponse,
)
from app.services.matching.engine import (
    analyze_and_store_job_match,
    evaluate_job_against_preferences,
)
from app.services.notifications.mailer import notify_job_event

logger = logging.getLogger("ruru.matching_api")
router = APIRouter(prefix="/matching", tags=["Job Matching"])


def _get_or_create_preferences(db: Session, user_id: uuid.UUID) -> JobMatchingPreference:
    prefs = db.scalar(
        select(JobMatchingPreference).where(JobMatchingPreference.user_id == user_id)
    )
    if prefs is None:
        prefs = JobMatchingPreference(user_id=user_id)
        db.add(prefs)
        db.commit()
        db.refresh(prefs)
    return prefs


def _get_active_resume_version(db: Session, user_id: uuid.UUID) -> MasterResumeVersion:
    master = db.scalar(select(MasterResume).where(MasterResume.user_id == user_id))
    if master is None or master.active_version_id is None:
        raise AppException(
            message="Please upload and verify a master resume before running job match analysis.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="master_resume_required",
        )
    version = db.scalar(
        select(MasterResumeVersion).where(
            MasterResumeVersion.id == master.active_version_id,
            MasterResumeVersion.user_id == user_id,
        )
    )
    if version is None:
        raise AppException(
            message="Active master resume version could not be loaded.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="master_resume_not_found",
        )
    return version


def _to_analysis_response(
    record: JobMatchAnalysis,
    job: Job,
    prefs: JobMatchingPreference | None,
) -> JobMatchAnalysisResponse:
    structured = JobMatchStructuredResult.model_validate(record.analysis_data)
    pref_fit = evaluate_job_against_preferences(job, record.overall_score, prefs)
    return JobMatchAnalysisResponse(
        id=record.id,
        job_id=record.job_id,
        master_resume_version_id=record.master_resume_version_id,
        overall_score=record.overall_score,
        analysis=structured,
        analysis_provider=record.analysis_provider,
        model_name=record.model_name,
        retry_count=record.retry_count,
        preference_fit=pref_fit,
        job=MatchedJobSummary(
            id=job.id,
            title=job.title,
            company_name=job.company_name,
            location=job.location,
            employment_type=job.employment_type,
            salary=job.salary,
            experience_requirements=job.experience_requirements,
            educational_qualifications=job.educational_qualifications,
            application_url=job.application_url,
            primary_source_name=job.primary_source_name,
            discovered_at=job.discovered_at,
        ),
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


@router.get(
    "/preferences",
    response_model=MatchingPreferencesResponse,
    summary="Get job matching filtering preferences",
)
def get_matching_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MatchingPreferencesResponse:
    """Return the authenticated user's configurable job matching preferences."""
    prefs = _get_or_create_preferences(db, current_user.id)
    return MatchingPreferencesResponse.model_validate(prefs)


@router.put(
    "/preferences",
    response_model=MatchingPreferencesResponse,
    summary="Update job matching filtering preferences",
)
def update_matching_preferences(
    payload: MatchingPreferencesPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MatchingPreferencesResponse:
    """Persist configurable job matching and filtering preferences in PostgreSQL."""
    prefs = _get_or_create_preferences(db, current_user.id)
    for field, value in payload.model_dump().items():
        setattr(prefs, field, value)
    db.add(prefs)
    db.commit()
    db.refresh(prefs)
    return MatchingPreferencesResponse.model_validate(prefs)


@router.get(
    "/analyses",
    response_model=list[JobMatchAnalysisResponse],
    summary="List stored job match analyses",
)
def list_job_match_analyses(
    apply_preferences: bool = Query(default=False),
    sort_by: Literal["score_desc", "score_asc", "recent"] = Query(default="score_desc"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobMatchAnalysisResponse]:
    """Return persisted match analyses for the authenticated user's active master resume."""
    prefs = _get_or_create_preferences(db, current_user.id)
    master = db.scalar(select(MasterResume).where(MasterResume.user_id == current_user.id))

    stmt = (
        select(JobMatchAnalysis, Job)
        .join(Job, JobMatchAnalysis.job_id == Job.id)
        .where(JobMatchAnalysis.user_id == current_user.id)
    )
    if master is not None and master.active_version_id is not None:
        stmt = stmt.where(
            JobMatchAnalysis.master_resume_version_id == master.active_version_id
        )

    if sort_by == "score_asc":
        stmt = stmt.order_by(JobMatchAnalysis.overall_score.asc())
    elif sort_by == "recent":
        stmt = stmt.order_by(JobMatchAnalysis.updated_at.desc())
    else:
        stmt = stmt.order_by(JobMatchAnalysis.overall_score.desc())

    rows = db.execute(stmt).all()
    results = [_to_analysis_response(record, job, prefs) for record, job in rows]
    if apply_preferences:
        results = [item for item in results if item.preference_fit.matches_preferences]
    return results


@router.post(
    "/run",
    response_model=RunMatchingResponse,
    summary="Run AI job matching against discovered jobs",
)
def run_job_matching(
    payload: RunMatchingRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RunMatchingResponse:
    """Compare the user's active master resume with discovered jobs, preventing duplicates."""
    req = payload or RunMatchingRequest()
    resume_version = _get_active_resume_version(db, current_user.id)
    prefs = _get_or_create_preferences(db, current_user.id)

    stmt = select(Job).where(Job.user_id == current_user.id)
    if req.job_ids:
        stmt = stmt.where(Job.id.in_(req.job_ids))
    jobs = list(db.scalars(stmt.order_by(Job.discovered_at.desc())))

    analyzed_count = 0
    skipped_count = 0
    failed_count = 0
    errors: list[str] = []
    analyses: list[JobMatchAnalysisResponse] = []

    for job in jobs:
        try:
            record, was_cached = analyze_and_store_job_match(
                db=db,
                user_id=current_user.id,
                job=job,
                resume_version=resume_version,
                force_reanalyze=req.force_reanalyze,
            )
            if was_cached:
                skipped_count += 1
            else:
                analyzed_count += 1
            analyses.append(_to_analysis_response(record, job, prefs))
        except Exception as exc:
            db.rollback()
            failed_count += 1
            logger.warning("Job matching failed for job_id=%s: %s", job.id, exc)
            errors.append(f"{job.title}: {exc}")

    analyses.sort(key=lambda a: a.overall_score, reverse=True)
    return RunMatchingResponse(
        master_resume_version_id=resume_version.id,
        master_resume_version_number=resume_version.version_number,
        analyzed_count=analyzed_count,
        skipped_existing_count=skipped_count,
        failed_count=failed_count,
        errors=errors,
        analyses=analyses,
    )


@router.post(
    "/jobs/{job_id}/analyze",
    response_model=JobMatchAnalysisResponse,
    summary="Analyze compatibility for a single discovered job",
)
def analyze_single_job(
    job_id: uuid.UUID,
    force_reanalyze: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobMatchAnalysisResponse:
    """Analyze a single discovered job against the user's active master resume."""
    resume_version = _get_active_resume_version(db, current_user.id)
    prefs = _get_or_create_preferences(db, current_user.id)

    job = db.scalar(select(Job).where(Job.id == job_id, Job.user_id == current_user.id))
    if job is None:
        raise AppException(
            message="Job listing not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="job_not_found",
        )

    record, _ = analyze_and_store_job_match(
        db=db,
        user_id=current_user.id,
        job=job,
        resume_version=resume_version,
        force_reanalyze=force_reanalyze,
    )
    try:
        notify_job_event(
            db,
            user=current_user,
            notification_type="job_matching_completed",
            job=job,
            match_score=record.overall_score,
            extra_note=f"AI compatibility analysis completed with score {record.overall_score}%.",
        )
    except Exception as exc:
        logger.warning("Non-fatal notification error on matching: %s", exc)
    return _to_analysis_response(record, job, prefs)
