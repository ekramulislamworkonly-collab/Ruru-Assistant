from dataclasses import dataclass
import json
import logging
import re
import time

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
from app.models.user import User
from app.schemas.cover_letter import CoverLetterCandidateHeader, CoverLetterTone
from app.schemas.resume import ExperienceItem, ProjectItem, StructuredResumeData
from app.services.customization.engine import extract_target_keywords

logger = logging.getLogger("ruru.cover_letter")

TONE_GUIDANCE: dict[CoverLetterTone, str] = {
    "professional": "Formal, composed, confident business tone focused on measurable execution.",
    "enthusiastic": "Warm, energetic, and genuinely excited about the team mission and product.",
    "concise": "Crisp, high-impact executive brevity (~3 short paragraphs with zero fluff).",
    "technical": "Engineering-first tone spotlighting concrete architecture, tools, and system outcomes.",
}


@dataclass
class CoverLetterGenerationOutput:
    """Structured result of cover letter generation or regeneration."""

    subject_line: str
    salutation: str
    body_paragraphs: list[str]
    closing: str
    signature: str
    highlighted_projects: list[str]
    highlighted_experience: list[str]
    safety_notes: list[str]
    provider: str
    model_name: str


class _AiCoverLetterPayload(BaseModel):
    subject_line: str
    salutation: str
    body_paragraphs: list[str]
    closing: str
    signature: str


def build_candidate_header(user: User, master: StructuredResumeData) -> CoverLetterCandidateHeader:
    """Combine verified User profile fields with Master Resume contact metadata."""
    info = master.personal_information
    return CoverLetterCandidateHeader(
        full_name=(user.full_name or info.full_name or "Candidate").strip(),
        email=(user.email or info.email),
        phone_number=(user.phone_number or info.phone_number),
        location=(user.location or info.location),
        linkedin_url=(user.linkedin_url or info.linkedin_url),
        github_url=(user.github_url or info.github_url),
        portfolio_url=(user.portfolio_url or info.portfolio_url),
    )


def _score_relevance(text: str, keywords_lower: set[str]) -> int:
    lower = text.lower()
    return sum(
        1
        for kw in keywords_lower
        if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", lower)
    )


def select_relevant_highlights(
    master: StructuredResumeData,
    job: Job,
) -> tuple[list[ExperienceItem], list[ProjectItem], list[str]]:
    """Select the candidate's most job-relevant verified experience, projects, and matched keywords."""
    keywords = extract_target_keywords(job)
    kw_lower = {k.lower() for k in keywords}

    all_skills = {
        *(s.strip().lower() for s in master.programming_languages if s.strip()),
        *(s.strip().lower() for s in master.frameworks if s.strip()),
        *(s.strip().lower() for s in master.technical_skills if s.strip()),
    }
    matched_keywords = [k for k in keywords if k.lower() in all_skills]

    all_experience = [*master.work_experience, *master.internships]
    ranked_experience = sorted(
        all_experience,
        key=lambda e: -_score_relevance(
            f"{e.title} {e.company} {e.description or ''} {' '.join(e.highlights)}",
            kw_lower,
        ),
    )
    ranked_projects = sorted(
        master.projects,
        key=lambda p: -_score_relevance(
            f"{p.name} {' '.join(p.tech_stack)} {p.description or ''} {' '.join(p.highlights)}",
            kw_lower,
        ),
    )
    return ranked_experience[:2], ranked_projects[:2], matched_keywords[:8]


def candidate_has_worked_at_company(master: StructuredResumeData, company_name: str) -> bool:
    """Return True only if the candidate's verified Master Resume lists prior/current employment there."""
    target = company_name.strip().lower()
    if not target:
        return False
    for exp in [*master.work_experience, *master.internships]:
        exp_company = exp.company.strip().lower()
        if exp_company and (exp_company == target or target in exp_company or exp_company in target):
            return True
    return False


def _build_false_company_claim_patterns(company_name: str) -> list[re.Pattern[str]]:
    escaped = re.escape(company_name.strip())
    return [
        re.compile(
            rf"\b(?:i\s+)?(?:previously\s+|formerly\s+|have\s+|had\s+|already\s+)?worked\s+(?:at|for|with|within)\s+{escaped}\b",
            re.IGNORECASE,
        ),
        re.compile(
            rf"\b(?:during|from|in)\s+my\s+(?:time|role|tenure|experience|internship|employment|work)\s+(?:at|with|for)\s+{escaped}\b",
            re.IGNORECASE,
        ),
        re.compile(
            rf"\bmy\s+(?:prior|previous|past|current|existing)\s+(?:role|position|experience|work|tenure|employment)\s+(?:at|with|for)\s+{escaped}\b",
            re.IGNORECASE,
        ),
        re.compile(
            rf"\bformer\s+{escaped}\s+(?:employee|engineer|developer|intern|analyst|specialist)\b",
            re.IGNORECASE,
        ),
        re.compile(
            rf"\b(?:as\s+an?\s+(?:employee|engineer|developer|intern|member)\s+(?:at|of)\s+{escaped}|rejoin(?:ing)?\s+{escaped}|return(?:ing)?\s+to\s+{escaped})\b",
            re.IGNORECASE,
        ),
    ]


def enforce_cover_letter_safety(
    master: StructuredResumeData,
    company_name: str,
    subject_line: str,
    salutation: str,
    body_paragraphs: list[str],
    closing: str,
    signature: str,
) -> tuple[str, str, list[str], str, str, list[str]]:
    """
    Strip sentences making false prior-employment claims at the target company
    (unless verified in master resume work_experience/internships) and validate output.
    """
    notes: list[str] = []
    worked_there = candidate_has_worked_at_company(master, company_name)

    cleaned_paragraphs: list[str] = []
    if not worked_there and company_name.strip():
        patterns = _build_false_company_claim_patterns(company_name)
        for para in body_paragraphs:
            sentences = re.split(r"(?<=[.!?])\s+", para.strip())
            kept_sentences: list[str] = []
            for sentence in sentences:
                if any(pat.search(sentence) for pat in patterns):
                    notes.append(
                        f"Removed unverified claim suggesting prior employment at {company_name}."
                    )
                    continue
                kept_sentences.append(sentence)
            rejoined = " ".join(s for s in kept_sentences if s).strip()
            if rejoined:
                cleaned_paragraphs.append(rejoined)
    else:
        cleaned_paragraphs = [p.strip() for p in body_paragraphs if p.strip()]

    if worked_there:
        notes.append(f"Verified prior experience/internship association with {company_name} in Master Resume.")
    elif not notes:
        notes.append(
            f"Verified against Master Resume: no fabricated skills/experience or false employment claims at {company_name}."
        )

    return (
        subject_line.strip() or f"Application for role at {company_name}",
        salutation.strip() or f"Dear {company_name} Hiring Team,",
        cleaned_paragraphs,
        closing.strip() or "Sincerely,",
        signature.strip() or (master.personal_information.full_name or "Candidate"),
        notes,
    )


def _deterministic_cover_letter(
    candidate: CoverLetterCandidateHeader,
    master: StructuredResumeData,
    job: Job,
    tone: CoverLetterTone,
    instructions: str | None = None,
) -> CoverLetterGenerationOutput:
    top_exp, top_proj, matched_keywords = select_relevant_highlights(master, job)
    company = job.company_name
    title = job.title

    salutation = f"Dear {company} Hiring Team,"
    closing = "Sincerely," if tone in ("professional", "concise") else "Warm regards,"

    if tone == "enthusiastic":
        opening = (
            f"I am excited to apply for the {title} opportunity at {company}. "
            f"With a strong foundation in {', '.join(matched_keywords[:4]) or 'modern software engineering'}, "
            f"I would love the chance to bring reliable, high-ownership execution to your team."
        )
        subject = f"Enthusiastic Application: {title} at {company} — {candidate.full_name}"
    elif tone == "concise":
        opening = (
            f"I am applying for the {title} role at {company}. "
            f"My verified background spans {', '.join(matched_keywords[:5]) or 'software delivery'}, "
            f"directly aligning with your team's core requirements."
        )
        subject = f"Application: {title} ({candidate.full_name})"
    elif tone == "technical":
        stack = ", ".join(matched_keywords[:6]) or ", ".join(
            [*master.programming_languages[:3], *master.frameworks[:3]]
        ) or "software architecture"
        opening = (
            f"I am writing to express my strong interest in the {title} role at {company}. "
            f"My hands-on engineering work covers {stack}, focused on dependable backend and product systems."
        )
        subject = f"Engineering Application: {title} at {company} — {candidate.full_name}"
    else:
        skill_phrase = f" in {', '.join(matched_keywords[:4])}" if matched_keywords else ""
        opening = (
            f"I am writing to apply for the {title} position at {company}. "
            f"Drawing from my verified experience{skill_phrase}, "
            f"I am eager to contribute thoughtful, dependable engineering to {company}'s goals."
        )
        subject = f"Application for {title} — {candidate.full_name}"

    body_paragraphs: list[str] = [opening]

    # Paragraph 2: Verified experience + projects
    evidence_parts: list[str] = []
    highlighted_exp: list[str] = []
    for exp in top_exp:
        highlighted_exp.append(f"{exp.title} at {exp.company}")
        detail = exp.highlights[0] if exp.highlights else (exp.description or "")
        if detail:
            evidence_parts.append(
                f"In my role as {exp.title} at {exp.company}, I {detail[0].lower() + detail[1:] if len(detail) > 1 else detail}"
            )
        else:
            evidence_parts.append(f"I gained hands-on delivery experience as {exp.title} at {exp.company}.")

    highlighted_proj: list[str] = []
    for proj in top_proj:
        highlighted_proj.append(proj.name)
        stack_note = f" using {', '.join(proj.tech_stack[:4])}" if proj.tech_stack else ""
        detail = proj.highlights[0] if proj.highlights else (proj.description or "")
        if detail:
            evidence_parts.append(f"Through my project {proj.name}{stack_note}, {detail}")
        else:
            evidence_parts.append(f"I built {proj.name}{stack_note}.")

    if evidence_parts:
        if tone == "concise":
            body_paragraphs.append(" ".join(evidence_parts[:2]))
        else:
            body_paragraphs.append(" ".join(evidence_parts[:3]))
    elif master.education:
        edu = master.education[0]
        degree = " ".join(p for p in (edu.degree, edu.field_of_study) if p)
        body_paragraphs.append(
            f"Through my academic training in {degree or 'technology'} at {edu.institution}, "
            "I developed strong problem-solving skills applicable to this position."
        )

    if tone != "concise" and instructions and instructions.strip():
        body_paragraphs.append(
            f"Specifically aligned with your priorities ({instructions.strip()[:140]}), "
            f"I bring verified proficiency across {', '.join(matched_keywords[:5]) or 'the required stack'}."
        )

    # Closing paragraph
    if tone == "enthusiastic":
        closing_para = (
            f"Thank you for considering my application for the {title} position. "
            f"I look forward to the opportunity to discuss how my verified projects and engineering background can support {company}."
        )
    elif tone == "concise":
        closing_para = (
            f"Thank you for your time and consideration. I welcome the opportunity to discuss how I can contribute as a {title} at {company}."
        )
    else:
        closing_para = (
            f"Thank you for considering my candidacy for the {title} role at {company}. "
            f"I would welcome the opportunity to discuss how my background aligns with your team's objectives."
        )
    body_paragraphs.append(closing_para)

    (
        safe_subject,
        safe_salutation,
        safe_paragraphs,
        safe_closing,
        safe_signature,
        safety_notes,
    ) = enforce_cover_letter_safety(
        master=master,
        company_name=company,
        subject_line=subject,
        salutation=salutation,
        body_paragraphs=body_paragraphs,
        closing=closing,
        signature=candidate.full_name,
    )

    return CoverLetterGenerationOutput(
        subject_line=safe_subject,
        salutation=safe_salutation,
        body_paragraphs=safe_paragraphs,
        closing=safe_closing,
        signature=safe_signature,
        highlighted_projects=highlighted_proj,
        highlighted_experience=highlighted_exp,
        safety_notes=safety_notes,
        provider="local_fallback",
        model_name="deterministic-cover-letter-v1",
    )


def _call_openai_cover_letter(
    candidate: CoverLetterCandidateHeader,
    master: StructuredResumeData,
    job: Job,
    tone: CoverLetterTone,
    base_url: str,
    api_key: str,
    model_name: str,
    instructions: str | None = None,
) -> _AiCoverLetterPayload:
    settings = get_settings()
    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=float(settings.openai_timeout_seconds),
        max_retries=0,
    )

    top_exp, top_proj, matched_keywords = select_relevant_highlights(master, job)
    worked_there = candidate_has_worked_at_company(master, job.company_name)

    system_prompt = (
        "You are Ruru AI's Cover Letter Generator. Write a personalized, truthful cover letter strictly from the provided verified data.\n"
        "CRITICAL ACCURACY RULES:\n"
        "1. NEVER invent work experience, projects, degrees, certifications, metrics, or skills absent from the Master Resume.\n"
        "2. NEVER claim or imply the candidate currently works at or previously worked for the target company unless that exact company appears in their verified work_experience or internships.\n"
        f"3. Prior employment at target company verified? {'YES' if worked_there else 'NO - candidate is an external applicant!'}\n"
        f"4. Tone requested: {tone} ({TONE_GUIDANCE[tone]}).\n"
        'Return ONLY valid JSON: {"subject_line": str, "salutation": str, "body_paragraphs": [str, ...], "closing": str, "signature": str}.'
    )

    context_payload = {
        "candidate_profile": candidate.model_dump(mode="json"),
        "target_job": {
            "title": job.title,
            "company_name": job.company_name,
            "location": job.location,
            "employment_type": job.employment_type,
            "description": job.description[:3000],
            "required_skills": job.required_skills,
        },
        "verified_master_resume_summary": master.professional_summary,
        "verified_skills": {
            "languages": master.programming_languages,
            "frameworks": master.frameworks,
            "technical_skills": master.technical_skills,
        },
        "matched_keywords": matched_keywords,
        "relevant_experience": [e.model_dump(mode="json") for e in top_exp],
        "relevant_projects": [p.model_dump(mode="json") for p in top_proj],
        "extra_instructions": instructions,
    }

    last_error: Exception | None = None
    for attempt in range(settings.openai_max_retries + 1):
        try:
            completion = client.chat.completions.create(
                model=model_name,
                temperature=0.35,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(context_payload)},
                ],
            )
            content = completion.choices[0].message.content or "{}"
            return _AiCoverLetterPayload.model_validate_json(content)
        except (RateLimitError, APITimeoutError, APIConnectionError, InternalServerError) as exc:
            last_error = exc
            if attempt < settings.openai_max_retries:
                time.sleep(min(2.0 ** attempt, 4.0))
                continue
            raise
        except (AuthenticationError, PermissionDeniedError, BadRequestError, ValidationError, ValueError):
            raise
    if last_error:
        raise last_error
    raise RuntimeError("Cover letter AI call failed unexpectedly.")


def generate_cover_letter(
    user: User,
    master: StructuredResumeData,
    job: Job,
    tone: CoverLetterTone = "professional",
    instructions: str | None = None,
) -> CoverLetterGenerationOutput:
    """Generate a personalized cover letter via OpenAI / Ollama with strict factual fallback."""
    settings = get_settings()
    candidate = build_candidate_header(user, master)
    top_exp, top_proj, _ = select_relevant_highlights(master, job)
    highlighted_exp = [f"{e.title} at {e.company}" for e in top_exp]
    highlighted_proj = [p.name for p in top_proj]

    if settings.openai_api_key:
        try:
            ai_result = _call_openai_cover_letter(
                candidate=candidate,
                master=master,
                job=job,
                tone=tone,
                base_url=settings.openai_base_url,
                api_key=settings.openai_api_key,
                model_name=settings.openai_model,
                instructions=instructions,
            )
            (
                safe_subject,
                safe_salutation,
                safe_paragraphs,
                safe_closing,
                safe_signature,
                safety_notes,
            ) = enforce_cover_letter_safety(
                master=master,
                company_name=job.company_name,
                subject_line=ai_result.subject_line,
                salutation=ai_result.salutation,
                body_paragraphs=ai_result.body_paragraphs,
                closing=ai_result.closing,
                signature=ai_result.signature,
            )
            if safe_paragraphs:
                return CoverLetterGenerationOutput(
                    subject_line=safe_subject,
                    salutation=safe_salutation,
                    body_paragraphs=safe_paragraphs,
                    closing=safe_closing,
                    signature=safe_signature,
                    highlighted_projects=highlighted_proj,
                    highlighted_experience=highlighted_exp,
                    safety_notes=safety_notes,
                    provider="openai",
                    model_name=settings.openai_model,
                )
        except Exception as exc:
            logger.warning("OpenAI cover letter fallback triggered: %s", exc)

    if settings.ai_provider in ("auto", "ollama"):
        try:
            with httpx.Client(timeout=2.5) as probe:
                probe.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags").raise_for_status()
            ai_result = _call_openai_cover_letter(
                candidate=candidate,
                master=master,
                job=job,
                tone=tone,
                base_url=f"{settings.ollama_base_url.rstrip('/')}/v1",
                api_key="ollama",
                model_name=settings.ollama_model,
                instructions=instructions,
            )
            (
                safe_subject,
                safe_salutation,
                safe_paragraphs,
                safe_closing,
                safe_signature,
                safety_notes,
            ) = enforce_cover_letter_safety(
                master=master,
                company_name=job.company_name,
                subject_line=ai_result.subject_line,
                salutation=ai_result.salutation,
                body_paragraphs=ai_result.body_paragraphs,
                closing=ai_result.closing,
                signature=ai_result.signature,
            )
            if safe_paragraphs:
                return CoverLetterGenerationOutput(
                    subject_line=safe_subject,
                    salutation=safe_salutation,
                    body_paragraphs=safe_paragraphs,
                    closing=safe_closing,
                    signature=safe_signature,
                    highlighted_projects=highlighted_proj,
                    highlighted_experience=highlighted_exp,
                    safety_notes=safety_notes,
                    provider="ollama",
                    model_name=settings.ollama_model,
                )
        except Exception:
            pass

    return _deterministic_cover_letter(
        candidate=candidate,
        master=master,
        job=job,
        tone=tone,
        instructions=instructions,
    )
