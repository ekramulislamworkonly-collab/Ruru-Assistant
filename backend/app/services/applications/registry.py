from playwright.sync_api import Page

from app.services.applications.base import (
    ApplicationFormAdapter,
    CandidateApplicationData,
    PreparedApplicationResult,
    SubmissionVerificationResult,
    detect_auth_gate,
    detect_captcha_or_bot_gate,
    now_iso,
)
from app.services.applications.local_mock_adapter import LocalMockPortalAdapter


class ManualFallbackAdapter(ApplicationFormAdapter):
    """Honest fallback for external sites without a tested, verified Playwright adapter."""

    name = "manual_fallback"
    label = "Manual Application Assistance (External / Untested Sites)"
    tested_and_supported = False
    notes = (
        "External job boards are not claimed as auto-submittable without site-specific verification. "
        "Safely prepares your documents and verified profile fields for manual application."
    )

    def can_handle(self, url: str) -> bool:
        return True

    def inspect_and_prepare(
        self,
        page: Page | None,
        url: str,
        data: CandidateApplicationData,
    ) -> PreparedApplicationResult:
        logs: list[dict] = []
        blocked_reason = "unsupported_site"
        note_message = (
            "External domain does not have a tested automation adapter. "
            "Prepared verified profile fields and downloadable documents for manual application."
        )

        # Optionally check safely if Playwright page is provided (respecting timeouts and gates)
        if page is not None:
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=8000)
                logs.append(
                    {
                        "step": "open_url",
                        "status": "ok",
                        "message": f"Inspected external URL cleanly: {url}",
                        "timestamp": now_iso(),
                    }
                )
                captcha = detect_captcha_or_bot_gate(page)
                auth = detect_auth_gate(page)
                if captcha:
                    blocked_reason = captcha
                    note_message = "CAPTCHA / anti-bot control detected on external site. Apply manually without bypassing."
                elif auth:
                    blocked_reason = auth
                    note_message = "Login wall detected on external site. Sign in yourself and apply manually."
            except Exception:
                logs.append(
                    {
                        "step": "open_url",
                        "status": "warning",
                        "message": "External site could not be pre-inspected automatically; providing manual application kit.",
                        "timestamp": now_iso(),
                    }
                )

        logs.append(
            {
                "step": "manual_kit",
                "status": "warning",
                "message": note_message,
                "timestamp": now_iso(),
            }
        )

        filled_payload = {
            "full_name": data.full_name,
            "email": data.email,
            "phone": data.phone_number,
            "location": data.location,
            "linkedin_url": data.linkedin_url,
            "github_url": data.github_url,
            "portfolio_url": data.portfolio_url,
            "school": data.school,
            "degree": data.degree,
            "gpa": data.gpa,
            "recent_company": data.recent_company,
            "recent_title": data.recent_title,
        }

        return PreparedApplicationResult(
            adapter_name=self.name,
            target_url=url,
            automation_supported=False,
            execution_mode="manual",
            blocked_reason=blocked_reason,
            detected_fields=[],
            filled_payload=filled_payload,
            unknown_questions=[],
            legal_declarations=[],
            resume_attached=bool(data.resume_pdf_bytes),
            cover_letter_attached=bool(data.cover_letter_pdf_bytes),
            step_logs=logs,
            error_message=note_message,
        )

    def submit_approved(
        self,
        page: Page,
        url: str,
        data: CandidateApplicationData,
        approved_answers: dict[str, str],
        accepted_legal_keys: list[str],
    ) -> SubmissionVerificationResult:
        return SubmissionVerificationResult(
            outcome_status="Failed",
            error_message="Automated submission is disabled for untested external sites. Use Manual Submission tracking.",
            step_logs=[
                {
                    "step": "submit_blocked",
                    "status": "blocked",
                    "message": "Refused automated submit on unsupported external domain.",
                    "timestamp": now_iso(),
                }
            ],
        )


_ADAPTERS: list[ApplicationFormAdapter] = [
    LocalMockPortalAdapter(),
    ManualFallbackAdapter(),
]


def get_registered_adapters() -> list[ApplicationFormAdapter]:
    return list(_ADAPTERS)


def resolve_adapter_for_url(url: str) -> ApplicationFormAdapter:
    for adapter in _ADAPTERS:
        if adapter.can_handle(url):
            return adapter
    return _ADAPTERS[-1]
