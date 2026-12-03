from dataclasses import dataclass
import json
import logging
import re
from typing import Any

import httpx

from app.core.config import get_settings
from app.schemas.resume import (
    AchievementItem,
    CertificationItem,
    EducationItem,
    ExperienceItem,
    PersonalInformation,
    ProjectItem,
    StructuredResumeData,
    VerificationFlag,
)

logger = logging.getLogger("ruru.resume_parser")

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)?\d{3}[\s.-]?\d{4}")
URL_RE = re.compile(r"https?://[^\s<>()\"',;]+", re.IGNORECASE)
DATE_RANGE_RE = re.compile(
    r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|\d{4}|Present|Current)"
    r"(?:\s*[-–—to]+\s*"
    r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|\d{4}|Present|Current))?",
    re.IGNORECASE,
)

KNOWN_LANGUAGES = {
    "python", "javascript", "typescript", "java", "c", "c++", "c#", "go", "golang",
    "rust", "ruby", "php", "swift", "kotlin", "scala", "r", "sql", "bash", "shell",
    "html", "css", "dart", "perl", "matlab", "haskell", "elixir",
}

KNOWN_FRAMEWORKS = {
    "react", "next.js", "nextjs", "vue", "vue.js", "angular", "svelte", "nuxt",
    "fastapi", "django", "flask", "spring", "spring boot", "express", "express.js",
    "nestjs", "node.js", "nodejs", "tailwind", "tailwind css", "bootstrap",
    "pytorch", "tensorflow", "keras", "scikit-learn", "langchain", "pandas", "numpy",
    "sqlalchemy", "prisma", "graphql", "dotnet", ".net", "asp.net", "rails",
    "ruby on rails", "laravel", "flutter", "react native", "shadcn/ui",
}

SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "summary": (
        "professional summary", "summary", "profile", "about me", "career objective", "objective",
    ),
    "education": ("education", "academic background", "academics", "qualifications"),
    "skills": (
        "technical skills", "skills", "core competencies", "skills & technologies",
        "technologies", "tech stack",
    ),
    "languages": ("programming languages", "languages"),
    "frameworks": ("frameworks", "frameworks & libraries", "libraries & frameworks"),
    "projects": ("projects", "key projects", "personal projects", "academic projects"),
    "internships": ("internships", "internship experience"),
    "experience": (
        "work experience", "professional experience", "experience", "employment history",
        "employment",
    ),
    "certifications": ("certifications", "licenses & certifications", "certificates"),
    "achievements": ("achievements", "awards", "honors & awards", "honors", "accomplishments"),
}


@dataclass
class ParsedResumeResult:
    """Structured resume output paired with verification flags and provider metadata."""

    structured_data: StructuredResumeData
    verification_flags: list[VerificationFlag]
    parser_provider: str


def _detect_section(line: str) -> str | None:
    cleaned = re.sub(r"[:\-–—_#*]+", "", line).strip().lower()
    if not cleaned or len(cleaned) > 50:
        return None
    for canonical, aliases in SECTION_ALIASES.items():
        if cleaned in aliases:
            return canonical
    return None


def _split_tokens(raw_text: str) -> list[str]:
    parts = re.split(r"[,|•·;/\n]+", raw_text)
    return [part.strip(" -•*\t") for part in parts if part.strip(" -•*\t")]


def _extract_personal_info(lines: list[str], full_text: str) -> PersonalInformation:
    email_match = EMAIL_RE.search(full_text)
    phone_match = PHONE_RE.search(full_text)
    urls = URL_RE.findall(full_text)

    linkedin_url = None
    github_url = None
    portfolio_url = None

    for raw_url in urls:
        clean_url = raw_url.rstrip(".,)")
        lower_url = clean_url.lower()
        if "linkedin.com" in lower_url and linkedin_url is None:
            linkedin_url = clean_url
        elif "github.com" in lower_url and github_url is None:
            github_url = clean_url
        elif portfolio_url is None:
            portfolio_url = clean_url

    # Heuristic for candidate name & location from top header lines before first section heading
    header_lines: list[str] = []
    for line in lines[:10]:
        if _detect_section(line) is not None:
            break
        stripped = line.strip()
        if stripped:
            header_lines.append(stripped)

    full_name: str | None = None
    location: str | None = None
    for line in header_lines:
        if EMAIL_RE.search(line) or URL_RE.search(line) or PHONE_RE.search(line):
            # Might still contain "City, State | email | phone"
            segments = [seg.strip() for seg in re.split(r"[|•·]", line) if seg.strip()]
            for seg in segments:
                if (
                    location is None
                    and not EMAIL_RE.search(seg)
                    and not URL_RE.search(seg)
                    and not PHONE_RE.search(seg)
                    and ("," in seg or len(seg.split()) <= 4)
                ):
                    if full_name is None and "," not in seg:
                        full_name = seg
                    elif "," in seg:
                        location = seg
            continue

        if full_name is None and 1 <= len(line.split()) <= 5:
            full_name = line
            continue

        if location is None and ("," in line or re.search(r"\b(remote|usa|uk|india|canada)\b", line, re.I)):
            if len(line) <= 80:
                location = line

    return PersonalInformation(
        full_name=full_name,
        email=email_match.group(0) if email_match else None,
        phone_number=phone_match.group(0).strip() if phone_match else None,
        location=location,
        linkedin_url=linkedin_url,
        github_url=github_url,
        portfolio_url=portfolio_url,
    )


def _split_item_blocks(lines: list[str]) -> list[list[str]]:
    """Group non-empty section lines into entry blocks separated by blank lines or non-bullet headers."""
    blocks: list[list[str]] = []
    current: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            if current:
                blocks.append(current)
                current = []
            continue

        is_bullet = stripped.startswith(("-", "•", "*", "▪", "–"))
        has_date_or_sep = bool(DATE_RANGE_RE.search(stripped)) or ("|" in stripped)
        if not is_bullet and has_date_or_sep and current and any(
            c.startswith(("-", "•", "*", "▪", "–")) for c in current
        ):
            blocks.append(current)
            current = [stripped]
        else:
            current.append(stripped)

    if current:
        blocks.append(current)
    return blocks


def _strip_bullet(line: str) -> str:
    return line.lstrip("-•*▪– \t").strip()


def _parse_experience_blocks(lines: list[str]) -> list[ExperienceItem]:
    items: list[ExperienceItem] = []
    for block in _split_item_blocks(lines):
        if not block:
            continue
        header = _strip_bullet(block[0])
        rest = block[1:]

        start_date = None
        end_date = None
        is_current = False
        header_without_dates = header

        date_match = DATE_RANGE_RE.search(header)
        if not date_match and rest and not rest[0].startswith(("-", "•", "*")):
            date_match = DATE_RANGE_RE.search(rest[0])
            if date_match:
                start_date = date_match.group(1)
                end_date = date_match.group(2)
        elif date_match:
            start_date = date_match.group(1)
            end_date = date_match.group(2)
            header_without_dates = (header[: date_match.start()] + header[date_match.end() :]).strip(" |,-–—")

        if end_date and end_date.lower() in {"present", "current"}:
            is_current = True

        title = ""
        company = ""
        location = None

        parts = [p.strip() for p in re.split(r"\s+[|@–—]\s+|\s+at\s+", header_without_dates) if p.strip()]
        if len(parts) >= 2:
            title = parts[0]
            company = parts[1]
            if len(parts) >= 3:
                location = parts[2]
        elif parts:
            title = parts[0]
            if rest and not rest[0].startswith(("-", "•", "*")) and not DATE_RANGE_RE.fullmatch(rest[0].strip()):
                company = _strip_bullet(rest[0])
                rest = rest[1:]

        highlights = [_strip_bullet(line) for line in rest if _strip_bullet(line)]
        if title or company or highlights:
            items.append(
                ExperienceItem(
                    company=company,
                    title=title,
                    location=location,
                    start_date=start_date,
                    end_date=end_date,
                    is_current=is_current,
                    highlights=highlights,
                )
            )
    return items


def _parse_education_blocks(lines: list[str]) -> list[EducationItem]:
    items: list[EducationItem] = []
    for block in _split_item_blocks(lines):
        if not block:
            continue
        header = _strip_bullet(block[0])
        rest = block[1:]

        start_date = None
        end_date = None
        date_match = DATE_RANGE_RE.search(header)
        header_clean = header
        if date_match:
            start_date = date_match.group(1)
            end_date = date_match.group(2)
            header_clean = (header[: date_match.start()] + header[date_match.end() :]).strip(" |,-–—")

        parts = [p.strip() for p in re.split(r"\s*[|–—]\s*", header_clean) if p.strip()]
        institution = parts[0] if parts else header_clean
        degree = parts[1] if len(parts) >= 2 else None

        gpa = None
        highlights: list[str] = []
        for extra in rest:
            cleaned = _strip_bullet(extra)
            gpa_match = re.search(r"\bGPA[:\s]*([0-9.]+(?:/[0-9.]+)?)", cleaned, re.I)
            if gpa_match and gpa is None:
                gpa = gpa_match.group(1)
            elif degree is None and not extra.startswith(("-", "•", "*")) and len(cleaned) < 120:
                degree = cleaned
            elif cleaned:
                highlights.append(cleaned)

        if institution or degree:
            items.append(
                EducationItem(
                    institution=institution,
                    degree=degree,
                    start_date=start_date,
                    end_date=end_date,
                    gpa=gpa,
                    highlights=highlights,
                )
            )
    return items


def _parse_project_blocks(lines: list[str]) -> list[ProjectItem]:
    items: list[ProjectItem] = []
    for block in _split_item_blocks(lines):
        if not block:
            continue
        header = _strip_bullet(block[0])
        rest = block[1:]
        url_match = URL_RE.search(header)
        url = url_match.group(0).rstrip(".,)") if url_match else None
        header_clean = URL_RE.sub("", header).strip(" |,-–—")

        parts = [p.strip() for p in re.split(r"\s*[|–—]\s*", header_clean) if p.strip()]
        name = parts[0] if parts else header_clean
        tech_stack = _split_tokens(parts[1]) if len(parts) >= 2 else []

        highlights: list[str] = []
        for extra in rest:
            cleaned = _strip_bullet(extra)
            if cleaned.lower().startswith(("tech stack:", "technologies:", "stack:")):
                _, _, rhs = cleaned.partition(":")
                tech_stack.extend(_split_tokens(rhs))
            elif cleaned:
                highlights.append(cleaned)

        if name:
            items.append(
                ProjectItem(
                    name=name,
                    tech_stack=tech_stack,
                    url=url,
                    highlights=highlights,
                )
            )
    return items


def _classify_skills(
    skill_lines: list[str],
    language_lines: list[str],
    framework_lines: list[str],
) -> tuple[list[str], list[str], list[str]]:
    technical_skills: list[str] = []
    programming_languages: list[str] = _split_tokens("\n".join(language_lines))
    frameworks: list[str] = _split_tokens("\n".join(framework_lines))

    for line in skill_lines:
        stripped = _strip_bullet(line)
        if ":" in stripped:
            label, _, rhs = stripped.partition(":")
            label_lower = label.strip().lower()
            tokens = _split_tokens(rhs)
            if "language" in label_lower:
                programming_languages.extend(tokens)
                continue
            if "framework" in label_lower or "librar" in label_lower:
                frameworks.extend(tokens)
                continue
            technical_skills.extend(tokens)
            continue

        for token in _split_tokens(stripped):
            token_lower = token.lower()
            if token_lower in KNOWN_LANGUAGES:
                programming_languages.append(token)
            elif token_lower in KNOWN_FRAMEWORKS:
                frameworks.append(token)
            else:
                technical_skills.append(token)

    return technical_skills, programming_languages, frameworks


def _deterministic_extract(extracted_text: str) -> StructuredResumeData:
    """Extract structured resume fields strictly from text without AI hallucination."""
    lines = extracted_text.splitlines()
    personal_info = _extract_personal_info(lines, extracted_text)

    buckets: dict[str, list[str]] = {key: [] for key in SECTION_ALIASES}
    current_section: str | None = None

    for line in lines:
        detected = _detect_section(line)
        if detected is not None:
            current_section = detected
            continue
        if current_section is not None:
            buckets[current_section].append(line)

    summary_lines = [line.strip() for line in buckets["summary"] if line.strip()]
    professional_summary = " ".join(summary_lines) if summary_lines else None

    technical_skills, programming_languages, frameworks = _classify_skills(
        buckets["skills"],
        buckets["languages"],
        buckets["frameworks"],
    )

    certifications: list[CertificationItem] = []
    for line in buckets["certifications"]:
        cleaned = _strip_bullet(line)
        if not cleaned:
            continue
        parts = [p.strip() for p in re.split(r"\s*[|–—-]\s+", cleaned) if p.strip()]
        certifications.append(
            CertificationItem(
                name=parts[0] if parts else cleaned,
                issuer=parts[1] if len(parts) >= 2 else None,
                issue_date=parts[2] if len(parts) >= 3 else None,
            )
        )

    achievements: list[AchievementItem] = []
    for line in buckets["achievements"]:
        cleaned = _strip_bullet(line)
        if cleaned:
            achievements.append(AchievementItem(title=cleaned))

    return StructuredResumeData(
        personal_information=personal_info,
        professional_summary=professional_summary,
        education=_parse_education_blocks(buckets["education"]),
        technical_skills=technical_skills,
        programming_languages=programming_languages,
        frameworks=frameworks,
        projects=_parse_project_blocks(buckets["projects"]),
        internships=_parse_experience_blocks(buckets["internships"]),
        work_experience=_parse_experience_blocks(buckets["experience"]),
        certifications=certifications,
        achievements=achievements,
    )


def _sanitize_ai_payload(raw: dict[str, Any], extracted_text: str) -> StructuredResumeData:
    """Validate AI JSON output and remove contact links/emails not grounded in source text."""
    candidate = StructuredResumeData.model_validate(raw)
    lower_source = extracted_text.lower()

    info = candidate.personal_information
    if info.email and info.email.lower() not in lower_source:
        info.email = None
    for attr in ("linkedin_url", "github_url", "portfolio_url"):
        val = getattr(info, attr)
        if val and val.lower() not in lower_source:
            setattr(info, attr, None)

    return candidate


def _call_ollama_parser(extracted_text: str) -> StructuredResumeData:
    """Call local free Ollama server to structure extracted resume text into JSON."""
    settings = get_settings()
    prompt = (
        "You are a strict resume parser. Extract ONLY facts explicitly present in the resume text below.\n"
        "NEVER invent, assume, or extrapolate candidate details. If a field is missing, return null or [].\n"
        "Return valid JSON matching these exact top-level keys:\n"
        "personal_information ({full_name, email, phone_number, location, linkedin_url, github_url, portfolio_url}), "
        "professional_summary (string or null), "
        "education ([{institution, degree, field_of_study, start_date, end_date, gpa, location, highlights}]), "
        "technical_skills ([string]), programming_languages ([string]), frameworks ([string]), "
        "projects ([{name, role, tech_stack, url, start_date, end_date, description, highlights}]), "
        "internships ([{company, title, location, start_date, end_date, is_current, description, highlights}]), "
        "work_experience ([{company, title, location, start_date, end_date, is_current, description, highlights}]), "
        "certifications ([{name, issuer, issue_date, expiration_date, credential_id, credential_url}]), "
        "achievements ([{title, description, date}]).\n\n"
        f"RESUME TEXT:\n{extracted_text[:18000]}"
    )

    response = httpx.post(
        f"{settings.ai_base_url.rstrip('/')}/api/chat",
        json={
            "model": settings.ai_model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0},
            "messages": [
                {"role": "system", "content": "Output valid JSON only. Never fabricate facts."},
                {"role": "user", "content": prompt},
            ],
        },
        timeout=httpx.Timeout(connect=1.5, read=settings.ai_timeout_seconds, write=5.0, pool=2.0),
    )
    response.raise_for_status()
    content = response.json()["message"]["content"]
    parsed_json = json.loads(content)
    return _sanitize_ai_payload(parsed_json, extracted_text)


def build_verification_flags(
    data: StructuredResumeData,
    parser_provider: str,
) -> list[VerificationFlag]:
    """Flag missing or uncertain extracted resume data for manual verification."""
    flags: list[VerificationFlag] = []

    if parser_provider == "local_fallback":
        flags.append(
            VerificationFlag(
                section="general",
                severity="info",
                message=(
                    "Parsed using the local deterministic extractor (Ollama AI offline). "
                    "Please review all extracted sections before saving."
                ),
            )
        )

    info = data.personal_information
    if not info.full_name:
        flags.append(
            VerificationFlag(
                section="personal_information",
                field="full_name",
                severity="warning",
                message="Full name could not be confidently detected.",
            )
        )
    if not info.email:
        flags.append(
            VerificationFlag(
                section="personal_information",
                field="email",
                severity="warning",
                message="Email address was not detected in the uploaded resume.",
            )
        )
    if not info.phone_number:
        flags.append(
            VerificationFlag(
                section="personal_information",
                field="phone_number",
                severity="warning",
                message="Phone number was not detected in the uploaded resume.",
            )
        )

    if not data.professional_summary:
        flags.append(
            VerificationFlag(
                section="professional_summary",
                severity="info",
                message="No professional summary section was detected.",
            )
        )

    if not data.education:
        flags.append(
            VerificationFlag(
                section="education",
                severity="warning",
                message="No education entries were detected. Verify or add your education manually.",
            )
        )

    if not data.work_experience and not data.internships:
        flags.append(
            VerificationFlag(
                section="work_experience",
                severity="warning",
                message="No work experience or internships were detected. Add entries if applicable.",
            )
        )

    if not data.technical_skills and not data.programming_languages and not data.frameworks:
        flags.append(
            VerificationFlag(
                section="technical_skills",
                severity="warning",
                message="No technical skills, languages, or frameworks were detected.",
            )
        )

    for idx, exp in enumerate(data.work_experience):
        if not exp.company or not exp.title:
            flags.append(
                VerificationFlag(
                    section="work_experience",
                    field=f"work_experience[{idx}]",
                    severity="warning",
                    message=f"Work experience #{idx + 1} is missing company or role title.",
                )
            )
        elif not exp.start_date:
            flags.append(
                VerificationFlag(
                    section="work_experience",
                    field=f"work_experience[{idx}].start_date",
                    severity="info",
                    message=f"Work experience '{exp.title}' is missing dates.",
                )
            )

    return flags


def parse_resume_to_structured_json(extracted_text: str) -> ParsedResumeResult:
    """Convert extracted resume text into structured JSON using free local AI or deterministic fallback."""
    settings = get_settings()

    if settings.ai_provider == "ollama":
        try:
            structured = _call_ollama_parser(extracted_text)
            flags = build_verification_flags(structured, "ollama")
            return ParsedResumeResult(
                structured_data=structured,
                verification_flags=flags,
                parser_provider="ollama",
            )
        except Exception as exc:
            logger.info("Ollama parser unavailable (%s); using local fallback extractor.", exc.__class__.__name__)

    structured = _deterministic_extract(extracted_text)
    flags = build_verification_flags(structured, "local_fallback")
    return ParsedResumeResult(
        structured_data=structured,
        verification_flags=flags,
        parser_provider="local_fallback",
    )
