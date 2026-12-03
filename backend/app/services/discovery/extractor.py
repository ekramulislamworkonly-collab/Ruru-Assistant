from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import html
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

HTML_TAG_RE = re.compile(r"<[^>]+>")
BLOCK_TAG_RE = re.compile(r"</?(?:p|div|li|br|h[1-6]|tr)[^>]*>", re.IGNORECASE)
WHITESPACE_RE = re.compile(r"[ \t]+")
MULTI_NEWLINE_RE = re.compile(r"\n{3,}")

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "source",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
}

SKILL_KEYWORDS = [
    "Python", "TypeScript", "JavaScript", "Java", "Go", "Rust", "C++", "C#", "Ruby", "PHP",
    "Swift", "Kotlin", "SQL", "PostgreSQL", "MySQL", "MongoDB", "Redis", "SQLAlchemy",
    "FastAPI", "Django", "Flask", "React", "Next.js", "Vue", "Angular", "Node.js",
    "Express", "NestJS", "Spring Boot", "Docker", "Kubernetes", "AWS", "GCP", "Azure",
    "Terraform", "Linux", "Git", "GraphQL", "REST", "Celery", "RabbitMQ", "Kafka",
    "PyTorch", "TensorFlow", "Scikit-learn", "Pandas", "Tailwind CSS", "HTML", "CSS",
    "CI/CD", "Playwright", "Pytest",
]

EXPERIENCE_RE = re.compile(
    r"(\b\d{1,2}\s*(?:\+|to|-|–)\s*\d{1,2}\s+years?(?:\s+of)?(?:\s+\w+){0,3}\s+experience\b"
    r"|\b\d{1,2}\+\s*years?(?:\s+of)?(?:\s+\w+){0,3}\s+experience\b"
    r"|\bminimum\s+\d{1,2}\s+years?\b"
    r"|\bat\s+least\s+\d{1,2}\s+years?\b)",
    re.IGNORECASE,
)

EDUCATION_RE = re.compile(
    r"((?:Bachelor'?s|Master'?s|Ph\.?D\.?|B\.?S\.?|M\.?S\.?|B\.?Tech|M\.?Tech|Associate'?s)"
    r"(?:\s+degree)?(?:\s+in\s+[A-Za-z0-9 &/,+-]{2,60})?)",
    re.IGNORECASE,
)

SALARY_RE = re.compile(
    r"((?:\$|USD|EUR|GBP|CAD|AUD|€|£)\s?\d{2,3}(?:,\d{3})*(?:k)?(?:\s*[-–to]+\s*(?:\$|USD|EUR|GBP|CAD|AUD|€|£)?\s?\d{2,3}(?:,\d{3})*(?:k)?)?(?:\s*(?:/|\s*per\s*)\s*(?:year|yr|annum|month|hr|hour))?)",
    re.IGNORECASE,
)

DEADLINE_RE = re.compile(
    r"(?:application\s+deadline|apply\s+by|closing\s+date|deadline)\s*[:\-–]?\s*([A-Za-z0-9, /.-]{4,40})",
    re.IGNORECASE,
)


@dataclass
class RawCollectedJob:
    """Raw job record returned by a source adapter before normalization."""

    title: str
    company_name: str
    description: str
    application_url: str
    external_job_id: str | None = None
    location: str | None = None
    employment_type: str | None = None
    salary: str | None = None
    application_deadline: str | None = None
    educational_qualifications: str | None = None
    experience_requirements: str | None = None
    tags: list[str] = field(default_factory=list)
    published_at: datetime | None = None


@dataclass
class NormalizedJobData:
    """Normalized job listing containing all 13 required fields and deduplication keys."""

    title: str
    company_name: str
    description: str
    required_skills: list[str]
    educational_qualifications: str | None
    experience_requirements: str | None
    employment_type: str | None
    location: str | None
    salary: str | None
    application_deadline: str | None
    application_url: str
    source_name: str
    discovered_at: datetime
    normalized_url: str
    canonical_fingerprint: str


def clean_html_to_text(raw_html: str) -> str:
    """Convert HTML job descriptions to clean, readable plain text."""
    if not raw_html:
        return ""
    text = BLOCK_TAG_RE.sub("\n", raw_html)
    text = HTML_TAG_RE.sub(" ", text)
    text = html.unescape(text)
    lines = [WHITESPACE_RE.sub(" ", line).strip() for line in text.splitlines()]
    cleaned = "\n".join(line for line in lines if line)
    return MULTI_NEWLINE_RE.sub("\n\n", cleaned).strip()


def normalize_application_url(raw_url: str) -> str:
    """Strip tracking query parameters and normalize trailing slashes for deduplication."""
    cleaned = raw_url.strip()
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    filtered_query = [
        (k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=False) if k.lower() not in TRACKING_PARAMS
    ]
    normalized_path = parsed.path.rstrip("/") or "/"
    return urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            normalized_path,
            "",
            urlencode(filtered_query),
            "",
        )
    )


def _normalize_token(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def compute_canonical_fingerprint(
    title: str,
    company_name: str,
    normalized_url: str,
) -> str:
    """Build a deterministic SHA-256 fingerprint for cross-source duplicate detection."""
    norm_title = _normalize_token(title)
    norm_company = _normalize_token(company_name)
    if norm_company and norm_company not in {"unknown", "confidential", "hiring company"}:
        basis = f"{norm_title}|{norm_company}"
    else:
        domain = urlparse(normalized_url).netloc.lower()
        basis = f"{norm_title}|{domain}"
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def normalize_employment_type(raw_type: str | None, description: str) -> str | None:
    """Normalize employment type from metadata or description keywords."""
    candidate = (raw_type or "").strip().lower()
    mapping = {
        "full_time": "Full-time",
        "full-time": "Full-time",
        "full time": "Full-time",
        "part_time": "Part-time",
        "part-time": "Part-time",
        "part time": "Part-time",
        "contract": "Contract",
        "contractor": "Contract",
        "freelance": "Freelance",
        "internship": "Internship",
        "intern": "Internship",
    }
    if candidate in mapping:
        return mapping[candidate]
    if candidate:
        return raw_type.strip().replace("_", " ").title()[:80]

    lower_desc = description[:3000].lower()
    for key, label in mapping.items():
        if re.search(rf"\b{re.escape(key)}\b", lower_desc):
            return label
    return None


def extract_required_skills(tags: list[str], title: str, description: str) -> list[str]:
    """Extract normalized skills from tags and description without fabricating."""
    found: list[str] = []
    seen: set[str] = set()

    for tag in tags:
        cleaned = tag.strip()
        if cleaned and len(cleaned) <= 40 and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            found.append(cleaned)

    haystack = f"{title}\n{description}"
    for skill in SKILL_KEYWORDS:
        if skill.lower() in seen:
            continue
        pattern = rf"(?<![A-Za-z0-9]){re.escape(skill)}(?![A-Za-z0-9])"
        if re.search(pattern, haystack, re.IGNORECASE):
            seen.add(skill.lower())
            found.append(skill)

    return found[:25]


def normalize_collected_job(raw: RawCollectedJob, source_name: str) -> NormalizedJobData:
    """Extract all 13 structured fields from a raw job item."""
    title = clean_html_to_text(raw.title)[:300] or "Untitled Position"
    company = clean_html_to_text(raw.company_name)[:200] or "Unknown Company"
    description = clean_html_to_text(raw.description)
    if not description:
        description = title

    skills = extract_required_skills(raw.tags, title, description)

    exp_match = EXPERIENCE_RE.search(description)
    experience = raw.experience_requirements or (exp_match.group(1).strip() if exp_match else None)

    edu_match = EDUCATION_RE.search(description)
    education = raw.educational_qualifications or (edu_match.group(1).strip() if edu_match else None)

    salary = (raw.salary or "").strip() or None
    if salary is None:
        sal_match = SALARY_RE.search(description)
        if sal_match:
            salary = sal_match.group(1).strip()

    deadline = (raw.application_deadline or "").strip() or None
    if deadline is None:
        dl_match = DEADLINE_RE.search(description)
        if dl_match:
            deadline = dl_match.group(1).strip()

    employment_type = normalize_employment_type(raw.employment_type, description)
    location = clean_html_to_text(raw.location or "")[:200] or None

    app_url = raw.application_url.strip()
    norm_url = normalize_application_url(app_url)
    fingerprint = compute_canonical_fingerprint(title, company, norm_url)

    return NormalizedJobData(
        title=title,
        company_name=company,
        description=description,
        required_skills=skills,
        educational_qualifications=education[:500] if education else None,
        experience_requirements=experience[:500] if experience else None,
        employment_type=employment_type,
        location=location,
        salary=salary[:200] if salary else None,
        application_deadline=deadline[:120] if deadline else None,
        application_url=app_url[:1000],
        source_name=source_name,
        discovered_at=raw.published_at or datetime.now(timezone.utc),
        normalized_url=norm_url[:1000],
        canonical_fingerprint=fingerprint,
    )
