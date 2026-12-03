from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean_str_list(items: list[str] | None) -> list[str]:
    if not items:
        return []
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        cleaned = str(item).strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            result.append(cleaned)
    return result


class SkillMatchBreakdown(BaseModel):
    """Technical skills match breakdown."""

    matched_skills: list[str] = Field(default_factory=list)
    score: int = Field(ge=0, le=100)
    summary: str

    @field_validator("matched_skills", mode="before")
    @classmethod
    def clean_skills(cls, value: list[str] | None) -> list[str]:
        return _clean_str_list(value)


class QualificationMatchResult(BaseModel):
    """Educational qualification comparison."""

    status: Literal[
        "matched",
        "partial",
        "missing_or_unverified",
        "not_required",
        "mismatch",
    ]
    candidate_education: list[str] = Field(default_factory=list)
    required_education: str | None = None
    summary: str


class ExperienceMatchResult(BaseModel):
    """Experience requirements comparison."""

    status: Literal[
        "matched",
        "partial",
        "insufficient",
        "missing_or_unverified",
        "not_specified",
    ]
    candidate_experience_summary: str
    required_experience: str | None = None
    summary: str


class RelevantProjectMatch(BaseModel):
    """Project from the master resume that aligns with the job."""

    project_name: str
    matched_technologies: list[str] = Field(default_factory=list)
    relevance_reason: str


class JobMatchStructuredResult(BaseModel):
    """Strict 9-part structured JSON match analysis validated through Pydantic."""

    overall_score: int = Field(ge=0, le=100)
    technical_skills_match: SkillMatchBreakdown
    educational_qualification_match: QualificationMatchResult
    experience_match: ExperienceMatchResult
    relevant_projects: list[RelevantProjectMatch] = Field(default_factory=list)
    missing_required_skills: list[str] = Field(default_factory=list)
    preferred_skills_possessed: list[str] = Field(default_factory=list)
    eligibility_concerns: list[str] = Field(default_factory=list)
    score_explanation: str = Field(min_length=10)

    @field_validator("missing_required_skills", "preferred_skills_possessed", mode="before")
    @classmethod
    def clean_skill_lists(cls, value: list[str] | None) -> list[str]:
        return _clean_str_list(value)


class MatchingPreferencesPayload(BaseModel):
    """Configurable user job matching & filtering preferences."""

    preferred_job_titles: list[str] = Field(default_factory=list)
    preferred_industries: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    remote_jobs: bool = True
    entry_level_positions: bool = True
    internship_opportunities: bool = True
    minimum_match_score: int = Field(default=0, ge=0, le=100)
    maximum_experience_years: int | None = Field(default=None, ge=0, le=50)
    salary_preferences: str | None = Field(default=None, max_length=200)
    excluded_companies: list[str] = Field(default_factory=list)

    @field_validator(
        "preferred_job_titles",
        "preferred_industries",
        "preferred_locations",
        "excluded_companies",
        mode="before",
    )
    @classmethod
    def clean_lists(cls, value: list[str] | None) -> list[str]:
        return _clean_str_list(value)

    @field_validator("salary_preferences", mode="before")
    @classmethod
    def clean_salary(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class MatchingPreferencesResponse(MatchingPreferencesPayload):
    """Persisted user matching preferences."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    updated_at: datetime


class PreferenceEvaluationResult(BaseModel):
    """Result of applying user filtering preferences to a job and its match analysis."""

    matches_preferences: bool
    filter_reasons: list[str] = Field(default_factory=list)


class MatchedJobSummary(BaseModel):
    """Job metadata attached to a match analysis record."""

    id: uuid.UUID
    title: str
    company_name: str
    location: str | None = None
    employment_type: str | None = None
    salary: str | None = None
    experience_requirements: str | None = None
    educational_qualifications: str | None = None
    application_url: str
    primary_source_name: str
    discovered_at: datetime


class JobMatchAnalysisResponse(BaseModel):
    """Stored job match analysis returned to the client."""

    id: uuid.UUID
    job_id: uuid.UUID
    master_resume_version_id: uuid.UUID
    overall_score: int
    analysis: JobMatchStructuredResult
    analysis_provider: str
    model_name: str
    retry_count: int
    preference_fit: PreferenceEvaluationResult
    job: MatchedJobSummary
    created_at: datetime
    updated_at: datetime


class RunMatchingRequest(BaseModel):
    """Request parameters to run AI job matching."""

    job_ids: list[uuid.UUID] | None = None
    force_reanalyze: bool = False


class RunMatchingResponse(BaseModel):
    """Summary returned after running matching across discovered jobs."""

    master_resume_version_id: uuid.UUID
    master_resume_version_number: int
    analyzed_count: int
    skipped_existing_count: int
    failed_count: int
    errors: list[str] = Field(default_factory=list)
    analyses: list[JobMatchAnalysisResponse] = Field(default_factory=list)
