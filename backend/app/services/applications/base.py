from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal

from playwright.sync_api import Page

from app.schemas.resume import StructuredResumeData


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class CandidateApplicationData:
    """Verified candidate facts and document artifacts passed to an adapter."""

    full_name: str
    email: str
    phone_number: str
    location: str
    linkedin_url: str
    github_url: str
    portfolio_url: str
    school: str
    degree: str
    gpa: str
    recent_company: str
    recent_title: str
    resume_pdf_bytes: bytes | None = None
    resume_filename: str = "resume.pdf"
    cover_letter_pdf_bytes: bytes | None = None
    cover_letter_filename: str = "cover_letter.pdf"
    cover_letter_text: str = ""
    master_resume: StructuredResumeData | None = None


@dataclass
class PreparedApplicationResult:
    """Outcome of opening the URL, inspecting form fields, and verifying non-blocked status."""

    adapter_name: str
    target_url: str
    automation_supported: bool
    execution_mode: Literal["playwright", "manual"]
    blocked_reason: str | None = None
    detected_fields: list[dict] = field(default_factory=list)
    filled_payload: dict = field(default_factory=dict)
    unknown_questions: list[dict] = field(default_factory=list)
    legal_declarations: list[dict] = field(default_factory=list)
    resume_attached: bool = False
    cover_letter_attached: bool = False
    step_logs: list[dict] = field(default_factory=list)
    error_message: str | None = None


@dataclass
class SubmissionVerificationResult:
    """Outcome of Playwright submission and post-submit confirmation verification."""

    outcome_status: Literal["Submitted", "Confirmation Pending", "Failed"]
    confirmation_id: str | None = None
    confirmation_message: str | None = None
    confirmation_url: str | None = None
    error_message: str | None = None
    step_logs: list[dict] = field(default_factory=list)


def detect_captcha_or_bot_gate(page: Page) -> str | None:
    """Detect CAPTCHA / anti-bot gates cleanly; never attempt to solve or bypass."""
    selectors = [
        "#captcha-widget",
        ".g-recaptcha",
        ".h-captcha",
        ".cf-turnstile",
        "iframe[src*='recaptcha']",
        "iframe[src*='hcaptcha']",
        "iframe[src*='challenges.cloudflare.com']",
    ]
    for sel in selectors:
        if page.locator(sel).count() > 0:
            return "captcha_detected"

    body_text = (page.locator("body").inner_text() or "").lower()
    markers = ("verify you are human", "complete the captcha", "i am not a robot", "cloudflare")
    if any(m in body_text for m in markers):
        return "captcha_detected"
    return None


def detect_auth_gate(page: Page) -> str | None:
    """Detect authentication/login walls; never attempt to bypass sign-in."""
    has_password = page.locator("input[type='password']").count() > 0
    body_text = (page.locator("body").inner_text() or "").lower()
    if has_password or "sign in to continue" in body_text or "authentication required" in body_text:
        return "auth_required"
    return None


class ApplicationFormAdapter(ABC):
    """Common interface for reusable website-specific application automation adapters."""

    name: str
    label: str
    tested_and_supported: bool
    notes: str

    @abstractmethod
    def can_handle(self, url: str) -> bool:
        """Return True if this adapter handles the given target URL."""

    @abstractmethod
    def inspect_and_prepare(
        self,
        page: Page | None,
        url: str,
        data: CandidateApplicationData,
    ) -> PreparedApplicationResult:
        """Open URL, detect form fields, populate known verified values, and identify unknown Q&A/legal gates."""

    @abstractmethod
    def submit_approved(
        self,
        page: Page,
        url: str,
        data: CandidateApplicationData,
        approved_answers: dict[str, str],
        accepted_legal_keys: list[str],
    ) -> SubmissionVerificationResult:
        """Submit only after explicit user approval, then verify confirmation state."""
