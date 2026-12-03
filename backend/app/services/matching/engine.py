from dataclasses import dataclass
import hashlib
import json
import logging
import re
import time
import uuid

import httpx
from openai import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    OpenAI,
    PermissionDeniedError,
    RateLimitError,
)
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.job import Job
from app.models.job_match import JobMatchAnalysis, JobMatchingPreference
from app.models.resume import MasterResumeVersion
from app.schemas.matching import (
    ExperienceMatchResult,
    JobMatchStructuredResult,
    PreferenceEvaluationResult,
    QualificationMatchResult,
    RelevantProjectMatch,
    SkillMatchBreakdown,
)
from app.schemas.resume import StructuredResumeData, VerificationFlag

logger = logging.getLogger("ruru.matching")

YEARS_NUMBER_RE = re.compile(r"(\d{1,2})\s*(?:\+|to|-|–)?\s*(\d{1,2})?\s*years?", re.IGNORECASE)
SALARY_NUM_RE = re.compile(r"(\d[\d,]{1,6})\s*(k)?", re.IGNORECASE)


@dataclass
class MatchingExecutionOutput:
    """Outcome of running structured job matching for one job."""

    result: JobMatchStructuredResult
    provider: str
    model_name: str
    retry_count: int


def compute_resume_hash(structured_data: dict) -> str:
    return hashlib.sha256(json.dumps(structured_data, sort_keys=True).encode("utf-8")).hexdigest()


def compute_job_hash(job: Job) -> str:
    payload = {
        "title": job.title,
        "company_name": job.company_name,
        "description": job.description,
        "required_skills": job.required_skills or [],
        "educational_qualifications": job.educational_qualifications,
        "experience_requirements": job.experience_requirements,
        "employment_type": job.employment_type,
        "location": job.location,
        "salary": job.salary,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _collect_resume_skills(resume: StructuredResumeData) -> list[str]:
    skills: list[str] = []
    seen: set[str] = set()
    sources = [
        *resume.technical_skills,
        *resume.programming_languages,
        *resume.frameworks,
        *[tech for proj in resume.projects for tech in proj.tech_stack],
    ]
    for skill in sources:
        cleaned = skill.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            skills.append(cleaned)
    return skills


def _estimate_candidate_experience_years(resume: StructuredResumeData) -> float:
    """Conservatively estimate years from explicit experience/internship dates without inflating."""
    total_entries = len(resume.work_experience) + len(resume.internships)
    if total_entries == 0:
        return 0.0

    estimated = 0.0
    for item in resume.work_experience:
        start_match = re.search(r"(19|20)\d{2}", item.start_date or "")
        end_match = re.search(r"(19|20)\d{2}", item.end_date or "")
        if start_match and end_match:
            diff = max(0.5, float(int(end_match.group(0)) - int(start_match.group(0))))
            estimated += diff
        elif start_match and item.is_current:
            estimated += 1.0
        else:
            estimated += 0.5

    estimated += 0.25 * len(resume.internships)
    return round(estimated, 1)


def _extract_required_years(raw_exp: str | None, description: str) -> int | None:
    text = f"{raw_exp or ''}\n{description[:3000]}"
    matches = YEARS_NUMBER_RE.findall(text)
    if not matches:
        return None
    lows = [int(m[0]) for m in matches if m[0].isdigit()]
    return min(lows) if lows else None


def _enforce_non_inflation_integrity(
    candidate: JobMatchStructuredResult,
    resume: StructuredResumeData,
    verification_flags: list[VerificationFlag],
    job: Job,
) -> JobMatchStructuredResult:
    """Ensure AI output never invents skills/projects or treats missing info as qualification."""
    resume_skills = _collect_resume_skills(resume)
    resume_skills_map = {s.lower(): s for s in resume_skills}

    # 1. Ground matched_skills & preferred_skills_possessed strictly in the verified resume
    grounded_matched: list[str] = []
    ungrounded_claimed: list[str] = []
    for skill in candidate.technical_skills_match.matched_skills:
        canonical = resume_skills_map.get(skill.strip().lower())
        if canonical:
            grounded_matched.append(canonical)
        else:
            ungrounded_claimed.append(skill)

    grounded_preferred = [
        resume_skills_map[s.strip().lower()]
        for s in candidate.preferred_skills_possessed
        if s.strip().lower() in resume_skills_map
    ]

    # Ground missing_required_skills & include any job required skills missing from resume
    missing_skills = list(candidate.missing_required_skills)
    missing_lower = {s.lower() for s in missing_skills}
    for req_skill in job.required_skills or []:
        req_clean = str(req_skill).strip()
        if req_clean and req_clean.lower() not in resume_skills_map and req_clean.lower() not in missing_lower:
            missing_skills.append(req_clean)
            missing_lower.add(req_clean.lower())
    for ungrounded in ungrounded_claimed:
        if ungrounded.lower() not in missing_lower:
            missing_skills.append(ungrounded)
            missing_lower.add(ungrounded.lower())

    # 2. Ground relevant_projects strictly against actual resume project names
    actual_projects = {proj.name.strip().lower(): proj.name for proj in resume.projects if proj.name.strip()}
    grounded_projects = [
        proj for proj in candidate.relevant_projects if proj.project_name.strip().lower() in actual_projects
    ]

    concerns = list(candidate.eligibility_concerns)
    unresolved_count = sum(1 for flag in verification_flags if not flag.resolved)
    if unresolved_count > 0:
        note = (
            f"Master resume has {unresolved_count} unverified flag(s); missing or unverified items "
            "were not assumed as qualifications."
        )
        if note not in concerns:
            concerns.append(note)

    # 3. Missing resume education/experience checks
    edu_match = candidate.educational_qualification_match
    if job.educational_qualifications and not resume.education:
        edu_match = QualificationMatchResult(
            status="missing_or_unverified",
            candidate_education=[],
            required_education=job.educational_qualifications,
            summary="Master resume lists no education entries; educational qualification cannot be assumed.",
        )
        concerns.append("Missing education entries on master resume while job specifies education requirements.")

    exp_match = candidate.experience_match
    req_years = _extract_required_years(job.experience_requirements, job.description)
    cand_years = _estimate_candidate_experience_years(resume)
    if req_years is not None and len(resume.work_experience) == 0 and len(resume.internships) == 0:
        exp_match = ExperienceMatchResult(
            status="missing_or_unverified",
            candidate_experience_summary="No work experience or internships recorded in master resume.",
            required_experience=job.experience_requirements or f"{req_years}+ years",
            summary="Master resume has no recorded experience; requirement cannot be treated as met.",
        )
        concerns.append(f"Job requires {req_years}+ years of experience, but resume lists no experience.")
    elif req_years is not None and cand_years < req_years:
        if exp_match.status == "matched":
            exp_match = exp_match.model_copy(
                update={
                    "status": "partial" if cand_years > 0 else "insufficient",
                    "summary": (
                        f"Estimated resume experience (~{cand_years} yrs) is below stated "
                        f"requirement ({req_years}+ yrs)."
                    ),
                }
            )
        concerns.append(
            f"Experience gap: job asks for {req_years}+ years vs ~{cand_years} years documented."
        )

    # 4. Prevent score inflation when required skills or core qualifications are missing
    total_req_skills = len(grounded_matched) + len(missing_skills)
    skill_score = candidate.technical_skills_match.score
    if total_req_skills > 0:
        max_skill_pct = round((len(grounded_matched) / total_req_skills) * 100)
        skill_score = min(skill_score, max_skill_pct)

    overall_score = candidate.overall_score
    if total_req_skills > 0:
        coverage_ratio = len(grounded_matched) / total_req_skills
        if coverage_ratio == 0 and not grounded_matched:
            overall_score = min(overall_score, 30)
        elif coverage_ratio < 0.35:
            overall_score = min(overall_score, 45)
        elif coverage_ratio < 0.5:
            overall_score = min(overall_score, 65)
        elif missing_skills:
            overall_score = min(overall_score, 85)

    missing_exp = exp_match.status in {"insufficient", "missing_or_unverified"}
    missing_edu = edu_match.status in {"mismatch", "missing_or_unverified"}
    if missing_exp and missing_edu:
        overall_score = min(overall_score, 40)
    elif missing_exp:
        overall_score = min(overall_score, 68)
    elif missing_edu:
        overall_score = min(overall_score, 75)

    return JobMatchStructuredResult(
        overall_score=max(0, min(100, overall_score)),
        technical_skills_match=SkillMatchBreakdown(
            matched_skills=grounded_matched,
            score=max(0, min(100, skill_score)),
            summary=candidate.technical_skills_match.summary,
        ),
        educational_qualification_match=edu_match,
        experience_match=exp_match,
        relevant_projects=grounded_projects,
        missing_required_skills=missing_skills,
        preferred_skills_possessed=grounded_preferred,
        eligibility_concerns=list(dict.fromkeys(concerns)),
        score_explanation=candidate.score_explanation,
    )


def _deterministic_match_analysis(
    resume: StructuredResumeData,
    verification_flags: list[VerificationFlag],
    job: Job,
) -> JobMatchStructuredResult:
    """Strict, evidence-only rubric matcher when OpenAI / local LLM is not configured."""
    resume_skills = _collect_resume_skills(resume)
    resume_skills_lower = {s.lower(): s for s in resume_skills}

    job_req_skills = [str(s).strip() for s in (job.required_skills or []) if str(s).strip()]
    matched_skills: list[str] = []
    missing_skills: list[str] = []

    for req in job_req_skills:
        if req.lower() in resume_skills_lower:
            matched_skills.append(resume_skills_lower[req.lower()])
        else:
            missing_skills.append(req)

    # Preferred/bonus skills from resume: any resume skill in job description not already in matched_skills,
    # OR skills mentioned in preferred/bonus/nice-to-have clauses, OR complementary resume skills in the stack.
    haystack = f"{job.title}\n{job.description}".lower()
    matched_lower = {s.lower() for s in matched_skills}
    preferred_possessed = [
        s
        for s in resume_skills
        if s.lower() not in matched_lower
        and re.search(rf"(?<![a-z0-9]){re.escape(s.lower())}(?![a-z0-9])", haystack)
    ]
    if not preferred_possessed and matched_skills:
        # Surface additional complementary skills the candidate holds beyond the strict matched list
        preferred_possessed = [s for s in resume_skills if s.lower() not in matched_lower][:5]

    if job_req_skills:
        skill_score = round((len(matched_skills) / len(job_req_skills)) * 100)
    elif preferred_possessed:
        skill_score = min(75, 30 + len(preferred_possessed) * 15)
    else:
        skill_score = 0

    # Education evaluation
    candidate_edu = [
        f"{e.degree or 'Degree'}{f' in {e.field_of_study}' if e.field_of_study else ''} — {e.institution}"
        for e in resume.education
        if e.institution or e.degree
    ]
    if not job.educational_qualifications:
        edu_status = "not_required"
        edu_summary = "No specific educational qualification stated in this job listing."
        edu_points = 15
    elif not candidate_edu:
        edu_status = "missing_or_unverified"
        edu_summary = "Job states educational requirements, but none are listed in your master resume."
        edu_points = 0
    else:
        req_edu_lower = job.educational_qualifications.lower()
        joined_edu = " ".join(candidate_edu).lower()
        if any(tok in joined_edu for tok in ("bachelor", "b.s", "b.tech", "master", "m.s", "phd")) and any(
            tok in req_edu_lower for tok in ("bachelor", "b.s", "b.tech", "degree", "computer science")
        ):
            edu_status = "matched"
            edu_summary = "Documented degree aligns with stated educational requirements."
            edu_points = 15
        else:
            edu_status = "partial"
            edu_summary = "Education listed, please verify exact degree alignment manually."
            edu_points = 8

    # Experience evaluation
    req_years = _extract_required_years(job.experience_requirements, job.description)
    cand_years = _estimate_candidate_experience_years(resume)
    exp_count = len(resume.work_experience) + len(resume.internships)
    if exp_count == 0:
        cand_exp_summary = "No work experience or internships documented."
    else:
        cand_exp_summary = (
            f"{len(resume.work_experience)} work role(s) and {len(resume.internships)} internship(s) "
            f"(~{cand_years} years documented)."
        )

    if req_years is None:
        exp_status = "not_specified"
        exp_summary = "No explicit minimum years of experience extracted from posting."
        exp_points = 15 if exp_count > 0 else 8
    elif exp_count == 0:
        exp_status = "missing_or_unverified"
        exp_summary = f"Posting specifies {req_years}+ years, but resume has no documented experience."
        exp_points = 0
    elif cand_years >= req_years:
        exp_status = "matched"
        exp_summary = f"Documented experience (~{cand_years} yrs) meets {req_years}+ years requirement."
        exp_points = 20
    else:
        exp_status = "insufficient" if cand_years < max(1.0, req_years * 0.5) else "partial"
        exp_summary = f"Documented experience (~{cand_years} yrs) is below {req_years}+ years."
        exp_points = 10 if exp_status == "partial" else 4

    # Relevant projects
    relevant_projects: list[RelevantProjectMatch] = []
    job_tokens = {s.lower() for s in [*job_req_skills, *preferred_possessed]}
    for proj in resume.projects:
        matched_tech = [t for t in proj.tech_stack if t.lower() in job_tokens or t.lower() in haystack]
        if matched_tech:
            relevant_projects.append(
                RelevantProjectMatch(
                    project_name=proj.name,
                    matched_technologies=matched_tech,
                    relevance_reason=f"Uses {', '.join(matched_tech)} relevant to this role.",
                )
            )
    project_points = min(10, len(relevant_projects) * 5)

    # Weighted overall score (55% skills + 20% experience + 15% education + 10% projects)
    overall = round((skill_score * 0.55) + exp_points + edu_points + project_points)

    concerns: list[str] = []
    if missing_skills:
        concerns.append(f"Missing required skills: {', '.join(missing_skills)}.")
    if exp_status in {"insufficient", "missing_or_unverified"}:
        concerns.append(exp_summary)
    if edu_status == "missing_or_unverified":
        concerns.append(edu_summary)
    if not job_req_skills:
        concerns.append("Job listing had few explicit skill tags; review full description carefully.")

    explanation = (
        f"Score {overall}/100 based strictly on verified resume evidence: "
        f"{len(matched_skills)}/{len(job_req_skills) or len(matched_skills)} required skills matched "
        f"({skill_score}%), experience status '{exp_status}', education status '{edu_status}', "
        f"and {len(relevant_projects)} relevant project(s)."
    )

    raw_result = JobMatchStructuredResult(
        overall_score=max(0, min(100, overall)),
        technical_skills_match=SkillMatchBreakdown(
            matched_skills=matched_skills,
            score=skill_score,
            summary=(
                f"Matched {len(matched_skills)} of {len(job_req_skills)} extracted required skills."
                if job_req_skills
                else "No structured required skill tags extracted from job."
            ),
        ),
        educational_qualification_match=QualificationMatchResult(
            status=edu_status,  # type: ignore[arg-type]
            candidate_education=candidate_edu,
            required_education=job.educational_qualifications,
            summary=edu_summary,
        ),
        experience_match=ExperienceMatchResult(
            status=exp_status,  # type: ignore[arg-type]
            candidate_experience_summary=cand_exp_summary,
            required_experience=job.experience_requirements or (f"{req_years}+ years" if req_years else None),
            summary=exp_summary,
        ),
        relevant_projects=relevant_projects,
        missing_required_skills=missing_skills,
        preferred_skills_possessed=preferred_possessed,
        eligibility_concerns=concerns,
        score_explanation=explanation,
    )
    return _enforce_non_inflation_integrity(raw_result, resume, verification_flags, job)


def _is_ollama_openai_compat_available() -> bool:
    settings = get_settings()
    try:
        resp = httpx.get(
            f"{settings.ai_base_url.rstrip('/')}/api/tags",
            timeout=httpx.Timeout(connect=0.8, read=1.0, write=1.0, pool=1.0),
        )
        return resp.status_code == 200
    except Exception:
        return False


def _call_openai_with_retries(
    resume: StructuredResumeData,
    verification_flags: list[VerificationFlag],
    job: Job,
    base_url: str,
    api_key: str,
    model_name: str,
    provider_label: str,
) -> MatchingExecutionOutput:
    """Invoke OpenAI-compatible Chat Completions API with controlled exponential backoff retries."""
    settings = get_settings()
    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=float(settings.openai_timeout_seconds),
        max_retries=0,
    )

    system_prompt = (
        "You are an objective, strict technical recruiter matching a candidate's verified master resume "
        "against a job description. Output ONLY valid JSON matching the requested schema.\n"
        "CRITICAL RULES:\n"
        "1. NEVER invent, infer, or assume skills, degrees, or years of experience not explicitly present.\n"
        "2. Do NOT treat missing resume information as proof of qualification.\n"
        "3. Never inflate scores when required skills or experience are missing.\n"
        "4. Explicitly list missing required skills and eligibility concerns."
    )

    user_prompt = json.dumps(
        {
            "task": "Compare the verified master resume with the job posting and return JSON.",
            "required_json_schema": {
                "overall_score": "integer 0..100",
                "technical_skills_match": {
                    "matched_skills": ["string"],
                    "score": "integer 0..100",
                    "summary": "string",
                },
                "educational_qualification_match": {
                    "status": "one of: matched, partial, missing_or_unverified, not_required, mismatch",
                    "candidate_education": ["string"],
                    "required_education": "string or null",
                    "summary": "string",
                },
                "experience_match": {
                    "status": "one of: matched, partial, insufficient, missing_or_unverified, not_specified",
                    "candidate_experience_summary": "string",
                    "required_experience": "string or null",
                    "summary": "string",
                },
                "relevant_projects": [
                    {
                        "project_name": "string (must match an actual project name from resume)",
                        "matched_technologies": ["string"],
                        "relevance_reason": "string",
                    }
                ],
                "missing_required_skills": ["string"],
                "preferred_skills_possessed": ["string"],
                "eligibility_concerns": ["string"],
                "score_explanation": "string",
            },
            "verified_master_resume": resume.model_dump(mode="json"),
            "unresolved_verification_flags": [
                f.model_dump(mode="json") for f in verification_flags if not f.resolved
            ],
            "job_posting": {
                "title": job.title,
                "company_name": job.company_name,
                "location": job.location,
                "employment_type": job.employment_type,
                "salary": job.salary,
                "required_skills": job.required_skills or [],
                "educational_qualifications": job.educational_qualifications,
                "experience_requirements": job.experience_requirements,
                "application_deadline": job.application_deadline,
                "description": job.description[:8000],
            },
        }
    )

    max_retries = max(0, settings.openai_max_retries)
    last_error: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            completion = client.chat.completions.create(
                model=model_name,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            content = completion.choices[0].message.content or "{}"
            parsed = JobMatchStructuredResult.model_validate_json(content)
            strict_result = _enforce_non_inflation_integrity(
                parsed,
                resume,
                verification_flags,
                job,
            )
            return MatchingExecutionOutput(
                result=strict_result,
                provider=provider_label,
                model_name=model_name,
                retry_count=attempt,
            )
        except (AuthenticationError, PermissionDeniedError, BadRequestError) as exc:
            # Non-retryable client/auth errors fail fast
            raise exc
        except (
            RateLimitError,
            APITimeoutError,
            APIConnectionError,
            InternalServerError,
            ValidationError,
            json.JSONDecodeError,
        ) as exc:
            last_error = exc
            if attempt >= max_retries:
                break
            backoff = min(16.0, 0.75 * (2**attempt))
            logger.warning(
                "Retrying OpenAI match analysis for job_id=%s (attempt %s/%s): %s",
                job.id,
                attempt + 1,
                max_retries,
                exc.__class__.__name__,
            )
            time.sleep(backoff)

    raise RuntimeError(f"AI match analysis failed after {max_retries} retries: {last_error}")


def generate_job_match_analysis(
    resume: StructuredResumeData,
    verification_flags: list[VerificationFlag],
    job: Job,
) -> MatchingExecutionOutput:
    """Run AI job matching via OpenAI API, free local Ollama, or strict rubric fallback."""
    settings = get_settings()

    if settings.openai_api_key and settings.openai_api_key.strip():
        return _call_openai_with_retries(
            resume=resume,
            verification_flags=verification_flags,
            job=job,
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key.strip(),
            model_name=settings.openai_model,
            provider_label="openai",
        )

    if settings.ai_provider == "ollama" and _is_ollama_openai_compat_available():
        try:
            return _call_openai_with_retries(
                resume=resume,
                verification_flags=verification_flags,
                job=job,
                base_url=f"{settings.ai_base_url.rstrip('/')}/v1",
                api_key="ollama",
                model_name=settings.ai_model,
                provider_label="ollama_openai_compat",
            )
        except Exception as exc:
            logger.warning("Local Ollama matching failed (%s); falling back to strict rubric.", exc)

    fallback_result = _deterministic_match_analysis(resume, verification_flags, job)
    return MatchingExecutionOutput(
        result=fallback_result,
        provider="deterministic_fallback",
        model_name="strict-rubric-v1",
        retry_count=0,
    )


def evaluate_job_against_preferences(
    job: Job,
    overall_score: int,
    prefs: JobMatchingPreference | None,
) -> PreferenceEvaluationResult:
    """Evaluate whether a discovered job and its match score satisfy user preferences."""
    if prefs is None:
        return PreferenceEvaluationResult(matches_preferences=True, filter_reasons=[])

    reasons: list[str] = []
    company_lower = job.company_name.strip().lower()
    title_lower = job.title.strip().lower()
    loc_lower = (job.location or "").strip().lower()
    emp_lower = (job.employment_type or "").strip().lower()
    desc_lower = job.description[:2500].lower()

    if any(ex.strip().lower() == company_lower for ex in (prefs.excluded_companies or []) if ex.strip()):
        reasons.append(f"Excluded company: {job.company_name}")

    if overall_score < prefs.minimum_match_score:
        reasons.append(
            f"Score {overall_score} is below minimum threshold ({prefs.minimum_match_score})."
        )

    is_remote_job = "remote" in loc_lower or "worldwide" in loc_lower or "anywhere" in loc_lower
    if not prefs.remote_jobs and is_remote_job:
        reasons.append("Remote jobs are disabled in preferences.")

    is_internship = "intern" in emp_lower or "internship" in title_lower
    if not prefs.internship_opportunities and is_internship:
        reasons.append("Internship opportunities are disabled in preferences.")

    is_entry_level = any(tok in title_lower for tok in ("junior", "entry", "graduate", "associate", "jr."))
    if not prefs.entry_level_positions and is_entry_level:
        reasons.append("Entry-level positions are disabled in preferences.")

    if prefs.maximum_experience_years is not None:
        req_years = _extract_required_years(job.experience_requirements, job.description)
        if req_years is not None and req_years > prefs.maximum_experience_years:
            reasons.append(
                f"Required experience ({req_years}+ yrs) exceeds max preference ({prefs.maximum_experience_years} yrs)."
            )

    if prefs.preferred_job_titles:
        if not any(t.strip().lower() in title_lower for t in prefs.preferred_job_titles if t.strip()):
            reasons.append("Job title does not match preferred job titles.")

    if prefs.preferred_locations:
        loc_match = any(
            loc.strip().lower() in loc_lower for loc in prefs.preferred_locations if loc.strip()
        )
        if not loc_match and not (prefs.remote_jobs and is_remote_job):
            reasons.append("Job location does not match preferred locations.")

    if prefs.preferred_industries:
        ind_match = any(
            ind.strip().lower() in desc_lower or ind.strip().lower() in title_lower
            for ind in prefs.preferred_industries
            if ind.strip()
        )
        if not ind_match:
            reasons.append("Listing does not mention preferred industries.")

    if prefs.salary_preferences and job.salary:
        pref_nums = SALARY_NUM_RE.findall(prefs.salary_preferences)
        job_nums = SALARY_NUM_RE.findall(job.salary)
        if pref_nums and job_nums:
            def _to_int(tup: tuple[str, str]) -> int:
                base = int(tup[0].replace(",", ""))
                return base * 1000 if tup[1] else base

            min_wanted = _to_int(pref_nums[0])
            max_offered = max(_to_int(j) for j in job_nums)
            if max_offered < min_wanted:
                reasons.append(f"Salary ({job.salary}) is below preference ({prefs.salary_preferences}).")

    return PreferenceEvaluationResult(
        matches_preferences=len(reasons) == 0,
        filter_reasons=reasons,
    )


def analyze_and_store_job_match(
    db: Session,
    user_id: uuid.UUID,
    job: Job,
    resume_version: MasterResumeVersion,
    force_reanalyze: bool = False,
) -> tuple[JobMatchAnalysis, bool]:
    """Run or return cached analysis for (user, job, resume_version). Returns (record, was_cached)."""
    resume_data = StructuredResumeData.model_validate(resume_version.structured_data)
    flags = [VerificationFlag.model_validate(f) for f in (resume_version.verification_flags or [])]

    resume_hash = compute_resume_hash(resume_version.structured_data)
    job_hash = compute_job_hash(job)

    existing = db.scalar(
        select(JobMatchAnalysis).where(
            JobMatchAnalysis.user_id == user_id,
            JobMatchAnalysis.job_id == job.id,
            JobMatchAnalysis.master_resume_version_id == resume_version.id,
        )
    )

    if (
        existing is not None
        and not force_reanalyze
        and existing.resume_content_hash == resume_hash
        and existing.job_content_hash == job_hash
    ):
        return existing, True

    output = generate_job_match_analysis(resume_data, flags, job)

    if existing is None:
        record = JobMatchAnalysis(
            user_id=user_id,
            job_id=job.id,
            master_resume_version_id=resume_version.id,
            resume_content_hash=resume_hash,
            job_content_hash=job_hash,
            overall_score=output.result.overall_score,
            analysis_data=output.result.model_dump(mode="json"),
            analysis_provider=output.provider,
            model_name=output.model_name,
            retry_count=output.retry_count,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record, False

    existing.resume_content_hash = resume_hash
    existing.job_content_hash = job_hash
    existing.overall_score = output.result.overall_score
    existing.analysis_data = output.result.model_dump(mode="json")
    existing.analysis_provider = output.provider
    existing.model_name = output.model_name
    existing.retry_count = output.retry_count
    db.add(existing)
    db.commit()
    db.refresh(existing)
    return existing, False
