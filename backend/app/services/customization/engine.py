from dataclasses import dataclass
import json
import logging
import re
import time
from typing import Any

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
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.models.job import Job
from app.schemas.customized_resume import RegeneratableSection, TemplateName
from app.schemas.resume import (
    ExperienceItem,
    ProjectItem,
    StructuredResumeData,
)
from app.services.customization.document_builder import DEFAULT_SECTION_ORDER
from app.services.discovery.extractor import SKILL_KEYWORDS

logger = logging.getLogger("ruru.customization")


@dataclass
class CustomizationOutput:
    """Result of full customization or section regeneration."""

    structured_data: StructuredResumeData
    section_order: list[str]
    target_keywords: list[str]
    matched_keywords: list[str]
    ats_notes: list[str]
    provider: str
    model_name: str


class _AiTailorPayload(BaseModel):
    professional_summary: str | None = None
    programming_languages: list[str] = []
    frameworks: list[str] = []
    technical_skills: list[str] = []
    work_experience: list[ExperienceItem] = []
    internships: list[ExperienceItem] = []
    projects: list[ProjectItem] = []
    section_order: list[str] = []


def extract_target_keywords(job: Job) -> list[str]:
    """Identify high-value keywords from job title, required skills, and description."""
    keywords: list[str] = []
    seen: set[str] = set()

    def _add(word: str) -> None:
        cleaned = word.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            keywords.append(cleaned)

    for skill in job.required_skills or []:
        _add(str(skill))

    haystack = f"{job.title}\n{job.description}"
    for skill in SKILL_KEYWORDS:
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(skill)}(?![A-Za-z0-9])", haystack, re.I):
            _add(skill)

    return keywords[:25]


def _all_master_skills(master: StructuredResumeData) -> set[str]:
    skills = {
        *(s.strip().lower() for s in master.programming_languages if s.strip()),
        *(s.strip().lower() for s in master.frameworks if s.strip()),
        *(s.strip().lower() for s in master.technical_skills if s.strip()),
    }
    return skills


def _filter_and_order_skills(master_list: list[str], candidate_order: list[str]) -> list[str]:
    """Only allow skills present in master_list; preserve candidate's prioritization order."""
    master_map = {s.strip().lower(): s.strip() for s in master_list if s.strip()}
    ordered: list[str] = []
    seen: set[str] = set()

    for item in candidate_order:
        key = item.strip().lower()
        if key in master_map and key not in seen:
            seen.add(key)
            ordered.append(master_map[key])

    for item in master_list:
        key = item.strip().lower()
        if key in master_map and key not in seen:
            seen.add(key)
            ordered.append(master_map[key])

    return ordered


def _reconcile_experience_list(
    master_items: list[ExperienceItem],
    candidate_items: list[ExperienceItem],
) -> list[ExperienceItem]:
    """Match candidate items strictly to master items, locking company, title, location, and dates."""
    if not master_items:
        return []

    by_id = {item.id: item for item in master_items}
    by_pair = {
        (item.company.strip().lower(), item.title.strip().lower()): item for item in master_items
    }

    reconciled: list[ExperienceItem] = []
    used_ids: set[str] = set()

    for cand in candidate_items:
        master_match = by_id.get(cand.id) or by_pair.get(
            (cand.company.strip().lower(), cand.title.strip().lower())
        )
        if master_match is None or master_match.id in used_ids:
            continue
        used_ids.add(master_match.id)
        reconciled.append(
            ExperienceItem(
                id=master_match.id,
                company=master_match.company,
                title=master_match.title,
                location=master_match.location,
                start_date=master_match.start_date,
                end_date=master_match.end_date,
                is_current=master_match.is_current,
                description=cand.description if cand.description is not None else master_match.description,
                highlights=cand.highlights if cand.highlights else master_match.highlights,
            )
        )

    # Restore any master items omitted by AI so no real experience is silently dropped
    for master_item in master_items:
        if master_item.id not in used_ids:
            reconciled.append(master_item.model_copy(deep=True))

    return reconciled


def _reconcile_projects(
    master_projects: list[ProjectItem],
    candidate_projects: list[ProjectItem],
) -> list[ProjectItem]:
    """Match candidate projects strictly to master projects, locking name, url, dates, and tech_stack."""
    if not master_projects:
        return []

    by_id = {p.id: p for p in master_projects}
    by_name = {p.name.strip().lower(): p for p in master_projects}

    reconciled: list[ProjectItem] = []
    used_ids: set[str] = set()

    for cand in candidate_projects:
        master_match = by_id.get(cand.id) or by_name.get(cand.name.strip().lower())
        if master_match is None or master_match.id in used_ids:
            continue
        used_ids.add(master_match.id)
        reconciled.append(
            ProjectItem(
                id=master_match.id,
                name=master_match.name,
                role=master_match.role,
                tech_stack=master_match.tech_stack,
                url=master_match.url,
                start_date=master_match.start_date,
                end_date=master_match.end_date,
                description=cand.description if cand.description is not None else master_match.description,
                highlights=cand.highlights if cand.highlights else master_match.highlights,
            )
        )

    for master_proj in master_projects:
        if master_proj.id not in used_ids:
            reconciled.append(master_proj.model_copy(deep=True))

    return reconciled


def enforce_factual_consistency(
    master: StructuredResumeData,
    candidate: StructuredResumeData,
) -> StructuredResumeData:
    """Enforce strict factual fidelity to master resume (never invent skills/dates/marks/certs)."""
    return StructuredResumeData(
        personal_information=master.personal_information.model_copy(deep=True),
        professional_summary=candidate.professional_summary or master.professional_summary,
        education=[edu.model_copy(deep=True) for edu in master.education],
        programming_languages=_filter_and_order_skills(
            master.programming_languages,
            candidate.programming_languages,
        ),
        frameworks=_filter_and_order_skills(master.frameworks, candidate.frameworks),
        technical_skills=_filter_and_order_skills(
            master.technical_skills,
            candidate.technical_skills,
        ),
        projects=_reconcile_projects(master.projects, candidate.projects),
        internships=_reconcile_experience_list(master.internships, candidate.internships),
        work_experience=_reconcile_experience_list(master.work_experience, candidate.work_experience),
        certifications=[cert.model_copy(deep=True) for cert in master.certifications],
        achievements=[ach.model_copy(deep=True) for ach in master.achievements],
    )


def _score_text_relevance(text: str, keywords_lower: set[str]) -> int:
    lower = text.lower()
    return sum(
        1
        for kw in keywords_lower
        if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", lower)
    )


def _compute_optimal_section_order(
    master: StructuredResumeData,
    job: Job,
    keywords_lower: set[str],
) -> list[str]:
    """Reorder sections to prioritize strongest verified background for the target role."""
    is_intern_or_entry = any(
        tok in job.title.lower() for tok in ("intern", "junior", "entry", "graduate", "associate")
    ) or (job.employment_type or "").lower() == "internship"

    if is_intern_or_entry or not master.work_experience:
        return [
            "professional_summary",
            "skills",
            "education",
            "internships",
            "projects",
            "work_experience",
            "certifications",
            "achievements",
        ]

    proj_score = sum(
        _score_text_relevance(f"{p.name} {' '.join(p.tech_stack)} {' '.join(p.highlights)}", keywords_lower)
        for p in master.projects
    )
    exp_score = sum(
        _score_text_relevance(f"{e.title} {' '.join(e.highlights)}", keywords_lower)
        for e in master.work_experience
    )

    if proj_score > exp_score and master.projects:
        return [
            "professional_summary",
            "skills",
            "projects",
            "work_experience",
            "internships",
            "education",
            "certifications",
            "achievements",
        ]

    return list(DEFAULT_SECTION_ORDER)


def _deterministic_customize(
    master: StructuredResumeData,
    job: Job,
    target_keywords: list[str],
) -> tuple[StructuredResumeData, list[str], list[str]]:
    """Tailor summary, keyword ordering, and section priority deterministically without inventing facts."""
    kw_lower = {k.lower() for k in target_keywords}
    master_skills_lower = _all_master_skills(master)
    matched_keywords = [k for k in target_keywords if k.lower() in master_skills_lower]

    def _prioritize_skills(skills: list[str]) -> list[str]:
        return sorted(skills, key=lambda s: (0 if s.lower() in kw_lower else 1, s.lower()))

    def _prioritize_exp(items: list[ExperienceItem]) -> list[ExperienceItem]:
        def _rank(item: ExperienceItem) -> tuple[int, int]:
            text = f"{item.title} {item.description or ''} {' '.join(item.highlights)}"
            return (-_score_text_relevance(text, kw_lower), 0)

        ordered = sorted(items, key=_rank)
        result: list[ExperienceItem] = []
        for item in ordered:
            sorted_highlights = sorted(
                item.highlights,
                key=lambda h: -_score_text_relevance(h, kw_lower),
            )
            result.append(item.model_copy(update={"highlights": sorted_highlights}))
        return result

    def _prioritize_projects(items: list[ProjectItem]) -> list[ProjectItem]:
        ordered = sorted(
            items,
            key=lambda p: -_score_text_relevance(
                f"{p.name} {' '.join(p.tech_stack)} {' '.join(p.highlights)}",
                kw_lower,
            ),
        )
        result: list[ProjectItem] = []
        for proj in ordered:
            sorted_highlights = sorted(
                proj.highlights,
                key=lambda h: -_score_text_relevance(h, kw_lower),
            )
            result.append(proj.model_copy(update={"highlights": sorted_highlights}))
        return result

    # Optimize professional summary strictly using verified master resume data
    base_summary = (master.professional_summary or "").strip()
    top_matched = matched_keywords[:6]
    if base_summary:
        if top_matched:
            tailored_summary = (
                f"{base_summary} Core strengths aligned with {job.title} include "
                f"{', '.join(top_matched)}."
            )
        else:
            tailored_summary = base_summary
    elif top_matched:
        role_hint = master.work_experience[0].title if master.work_experience else "Software candidate"
        tailored_summary = (
            f"{role_hint} with verified experience in {', '.join(top_matched)} "
            f"targeting {job.title} at {job.company_name}."
        )
    else:
        tailored_summary = master.professional_summary

    section_order = _compute_optimal_section_order(master, job, kw_lower)
    tailored = StructuredResumeData(
        personal_information=master.personal_information.model_copy(deep=True),
        professional_summary=tailored_summary,
        education=[e.model_copy(deep=True) for e in master.education],
        programming_languages=_prioritize_skills(master.programming_languages),
        frameworks=_prioritize_skills(master.frameworks),
        technical_skills=_prioritize_skills(master.technical_skills),
        projects=_prioritize_projects(master.projects),
        internships=_prioritize_exp(master.internships),
        work_experience=_prioritize_exp(master.work_experience),
        certifications=[c.model_copy(deep=True) for c in master.certifications],
        achievements=[a.model_copy(deep=True) for a in master.achievements],
    )

    ats_notes = [
        "Single-column ATS layout applied (no tables, text boxes, or decorative graphics).",
        f"Prioritized {len(matched_keywords)} verified job-aligned keywords without fabricating skills.",
        f"Ordered resume sections ({' > '.join(section_order[:4])}) to match {job.title}.",
    ]
    return enforce_factual_consistency(master, tailored), section_order, ats_notes


def _call_openai_tailor(
    master: StructuredResumeData,
    job: Job,
    target_keywords: list[str],
    base_url: str,
    api_key: str,
    model_name: str,
    section_only: RegeneratableSection | None = None,
    instructions: str | None = None,
) -> _AiTailorPayload:
    settings = get_settings()
    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=float(settings.openai_timeout_seconds),
        max_retries=0,
    )

    system_prompt = (
        "You are an expert ATS resume editor. Tailor ONLY wording, ordering, and emphasis of "
        "verified candidate information to align with the target job description.\n"
        "ABSOLUTE FACTUALITY RULES:\n"
        "- NEVER invent skills, technologies, projects, certifications, or achievements.\n"
        "- NEVER modify company names, job titles, employment dates, institution names, or GPAs/marks.\n"
        "- Return valid JSON only matching the requested keys."
    )

    user_payload: dict[str, Any] = {
        "task": (
            f"Regenerate ONLY the '{section_only}' section."
            if section_only
            else "Tailor summary, skill ordering, experience/project prioritization & descriptions, and section_order."
        ),
        "instructions": instructions,
        "target_job": {
            "title": job.title,
            "company_name": job.company_name,
            "keywords": target_keywords,
            "description": job.description[:6000],
        },
        "verified_master_resume": master.model_dump(mode="json"),
        "expected_json_keys": [
            "professional_summary",
            "programming_languages",
            "frameworks",
            "technical_skills",
            "work_experience",
            "internships",
            "projects",
            "section_order",
        ],
    }

    max_retries = max(0, settings.openai_max_retries)
    last_err: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            completion = client.chat.completions.create(
                model=model_name,
                temperature=0.2,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(user_payload)},
                ],
            )
            raw_json = completion.choices[0].message.content or "{}"
            return _AiTailorPayload.model_validate_json(raw_json)
        except (AuthenticationError, PermissionDeniedError, BadRequestError):
            raise
        except (
            RateLimitError,
            APITimeoutError,
            APIConnectionError,
            InternalServerError,
            ValidationError,
            json.JSONDecodeError,
        ) as exc:
            last_err = exc
            if attempt >= max_retries:
                break
            time.sleep(min(8.0, 0.75 * (2**attempt)))

    raise RuntimeError(f"AI customization failed after retries: {last_err}")


def _is_ollama_available() -> bool:
    settings = get_settings()
    try:
        resp = httpx.get(
            f"{settings.ai_base_url.rstrip('/')}/api/tags",
            timeout=httpx.Timeout(connect=0.8, read=1.0, write=1.0, pool=1.0),
        )
        return resp.status_code == 200
    except Exception:
        return False


def customize_resume_for_job(
    master: StructuredResumeData,
    job: Job,
    template_name: TemplateName = "ats_classic",
) -> CustomizationOutput:
    """Generate a factually consistent, ATS-optimized customized resume for a job."""
    _ = template_name
    settings = get_settings()
    target_keywords = extract_target_keywords(job)
    master_skills_lower = _all_master_skills(master)
    matched_keywords = [k for k in target_keywords if k.lower() in master_skills_lower]

    ai_config: tuple[str, str, str, str] | None = None
    if settings.openai_api_key and settings.openai_api_key.strip():
        ai_config = (
            settings.openai_base_url,
            settings.openai_api_key.strip(),
            settings.openai_model,
            "openai",
        )
    elif settings.ai_provider == "ollama" and _is_ollama_available():
        ai_config = (
            f"{settings.ai_base_url.rstrip('/')}/v1",
            "ollama",
            settings.ai_model,
            "ollama_openai_compat",
        )

    if ai_config is not None:
        base_url, api_key, model_name, provider_label = ai_config
        try:
            ai_out = _call_openai_tailor(
                master=master,
                job=job,
                target_keywords=target_keywords,
                base_url=base_url,
                api_key=api_key,
                model_name=model_name,
            )
            candidate = StructuredResumeData(
                personal_information=master.personal_information,
                professional_summary=ai_out.professional_summary,
                education=master.education,
                programming_languages=ai_out.programming_languages,
                frameworks=ai_out.frameworks,
                technical_skills=ai_out.technical_skills,
                projects=ai_out.projects,
                internships=ai_out.internships,
                work_experience=ai_out.work_experience,
                certifications=master.certifications,
                achievements=master.achievements,
            )
            consistent = enforce_factual_consistency(master, candidate)
            valid_order = [s for s in ai_out.section_order if s in DEFAULT_SECTION_ORDER]
            for s in DEFAULT_SECTION_ORDER:
                if s not in valid_order:
                    valid_order.append(s)

            notes = [
                f"Tailored using {provider_label} ({model_name}) with strict factual consistency verification.",
                "Single-column ATS layout with zero tables or decorative graphics.",
                f"Aligned {len(matched_keywords)} verified keywords to {job.title}.",
            ]
            return CustomizationOutput(
                structured_data=consistent,
                section_order=valid_order,
                target_keywords=target_keywords,
                matched_keywords=matched_keywords,
                ats_notes=notes,
                provider=provider_label,
                model_name=model_name,
            )
        except Exception as exc:
            logger.warning("AI resume customization failed (%s); using deterministic tailor.", exc)

    tailored, section_order, notes = _deterministic_customize(master, job, target_keywords)
    return CustomizationOutput(
        structured_data=tailored,
        section_order=section_order,
        target_keywords=target_keywords,
        matched_keywords=matched_keywords,
        ats_notes=notes,
        provider="deterministic_tailor",
        model_name="ats-tailor-v1",
    )


def regenerate_resume_section(
    master: StructuredResumeData,
    current_tailored: StructuredResumeData,
    current_section_order: list[str],
    job: Job,
    section: RegeneratableSection,
    instructions: str | None = None,
) -> CustomizationOutput:
    """Regenerate one selected section while keeping all other manual edits & factual consistency."""
    settings = get_settings()
    target_keywords = extract_target_keywords(job)
    master_skills_lower = _all_master_skills(master)
    matched_keywords = [k for k in target_keywords if k.lower() in master_skills_lower]

    updated = current_tailored.model_copy(deep=True)
    provider = "deterministic_tailor"
    model_name = "ats-tailor-v1"

    ai_used = False
    if settings.openai_api_key and settings.openai_api_key.strip():
        try:
            ai_out = _call_openai_tailor(
                master=master,
                job=job,
                target_keywords=target_keywords,
                base_url=settings.openai_base_url,
                api_key=settings.openai_api_key.strip(),
                model_name=settings.openai_model,
                section_only=section,
                instructions=instructions,
            )
            if section == "professional_summary" and ai_out.professional_summary:
                updated.professional_summary = ai_out.professional_summary
            elif section == "skills":
                updated.programming_languages = ai_out.programming_languages
                updated.frameworks = ai_out.frameworks
                updated.technical_skills = ai_out.technical_skills
            elif section == "work_experience":
                updated.work_experience = ai_out.work_experience
            elif section == "internships":
                updated.internships = ai_out.internships
            elif section == "projects":
                updated.projects = ai_out.projects
            provider = "openai"
            model_name = settings.openai_model
            ai_used = True
        except Exception as exc:
            logger.warning("Section regeneration via OpenAI failed (%s); falling back.", exc)

    if not ai_used:
        fresh, _, _ = _deterministic_customize(master, job, target_keywords)
        if section == "professional_summary":
            updated.professional_summary = fresh.professional_summary
        elif section == "skills":
            updated.programming_languages = fresh.programming_languages
            updated.frameworks = fresh.frameworks
            updated.technical_skills = fresh.technical_skills
        elif section == "work_experience":
            updated.work_experience = fresh.work_experience
        elif section == "internships":
            updated.internships = fresh.internships
        elif section == "projects":
            updated.projects = fresh.projects

    consistent = enforce_factual_consistency(master, updated)
    return CustomizationOutput(
        structured_data=consistent,
        section_order=current_section_order or list(DEFAULT_SECTION_ORDER),
        target_keywords=target_keywords,
        matched_keywords=matched_keywords,
        ats_notes=[
            f"Regenerated '{section.replace('_', ' ')}' section while preserving factual integrity."
        ],
        provider=provider,
        model_name=model_name,
    )
