from collections.abc import Iterator
from contextlib import contextmanager
from email.parser import BytesParser
from email.policy import default as email_default_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import logging
import threading
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

from app.api.v1.mock_portal import (
    render_mock_portal_html,
    render_mock_submission_result_html,
)
from app.models.cover_letter import CoverLetterVersion
from app.models.customized_resume import CustomizedResumeVersion
from app.models.job import Job
from app.models.resume import MasterResumeVersion
from app.models.user import User
from app.schemas.resume import StructuredResumeData
from app.services.applications.base import (
    CandidateApplicationData,
    PreparedApplicationResult,
    SubmissionVerificationResult,
    now_iso,
)
from app.services.applications.registry import resolve_adapter_for_url
from app.services.cover_letter.document_builder import render_cover_letter_pdf
from app.services.cover_letter.engine import build_candidate_header
from app.services.customization.document_builder import DEFAULT_SECTION_ORDER, render_resume_pdf

logger = logging.getLogger("ruru.applications")


def build_candidate_application_data(
    user: User,
    master_version: MasterResumeVersion | None,
    customized_resume_version: CustomizedResumeVersion | None,
    cover_letter_version: CoverLetterVersion | None,
    job: Job,
) -> CandidateApplicationData:
    """Assemble verified candidate details + rendered PDF artifacts for an application."""
    master_data = (
        StructuredResumeData.model_validate(master_version.structured_data)
        if master_version
        else StructuredResumeData()
    )
    info = master_data.personal_information

    full_name = (user.full_name or info.full_name or "").strip()
    email = (user.email or info.email or "").strip()
    phone = (user.phone_number or info.phone_number or "").strip()
    location = (user.location or info.location or "").strip()
    linkedin = (user.linkedin_url or info.linkedin_url or "").strip()
    github = (user.github_url or info.github_url or "").strip()
    portfolio = (user.portfolio_url or info.portfolio_url or "").strip()

    school = ""
    degree = ""
    gpa = ""
    if master_data.education:
        edu = master_data.education[0]
        school = edu.institution.strip()
        degree = " ".join(p for p in (edu.degree, edu.field_of_study) if p).strip()
        gpa = (edu.gpa or "").strip()

    recent_company = ""
    recent_title = ""
    exp_list = master_data.work_experience or master_data.internships
    if exp_list:
        recent_company = exp_list[0].company.strip()
        recent_title = exp_list[0].title.strip()

    resume_pdf_bytes: bytes | None = None
    resume_filename = "tailored_resume.pdf"
    if customized_resume_version is not None:
        tailored_data = StructuredResumeData.model_validate(customized_resume_version.structured_data)
        resume_pdf_bytes = render_resume_pdf(
            tailored_data,
            section_order=list(customized_resume_version.section_order or DEFAULT_SECTION_ORDER),
            template_name=customized_resume_version.template_name,
        )
        resume_filename = f"Ruru-Resume-v{customized_resume_version.version_number}.pdf"

    cover_letter_pdf_bytes: bytes | None = None
    cover_letter_filename = "cover_letter.pdf"
    cover_letter_text = ""
    if cover_letter_version is not None:
        header = build_candidate_header(user, master_data)
        paragraphs = [str(p) for p in (cover_letter_version.body_paragraphs or [])]
        cover_letter_pdf_bytes = render_cover_letter_pdf(
            candidate=header,
            company_name=job.company_name,
            job_title=job.title,
            subject_line=cover_letter_version.subject_line,
            salutation=cover_letter_version.salutation,
            body_paragraphs=paragraphs,
            closing=cover_letter_version.closing,
            signature=cover_letter_version.signature,
        )
        cover_letter_filename = f"Ruru-Cover-Letter-v{cover_letter_version.version_number}.pdf"
        cover_letter_text = "\n\n".join(
            [
                cover_letter_version.salutation,
                *paragraphs,
                f"{cover_letter_version.closing}\n{cover_letter_version.signature}",
            ]
        )

    return CandidateApplicationData(
        full_name=full_name,
        email=email,
        phone_number=phone,
        location=location,
        linkedin_url=linkedin,
        github_url=github,
        portfolio_url=portfolio,
        school=school,
        degree=degree,
        gpa=gpa,
        recent_company=recent_company,
        recent_title=recent_title,
        resume_pdf_bytes=resume_pdf_bytes,
        resume_filename=resume_filename,
        cover_letter_pdf_bytes=cover_letter_pdf_bytes,
        cover_letter_filename=cover_letter_filename,
        cover_letter_text=cover_letter_text,
        master_resume=master_data,
    )


def _parse_multipart_submission(content_type: str, body: bytes) -> tuple[dict[str, str], dict[str, str]]:
    """Parse multipart/form-data fields and uploaded filenames using stdlib email parser."""
    fields: dict[str, str] = {}
    files: dict[str, str] = {}
    if not content_type:
        return fields, files

    raw_msg = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8") + body
    msg = BytesParser(policy=email_default_policy).parsebytes(raw_msg)
    if not msg.is_multipart():
        return fields, files

    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        filename = part.get_filename()
        if filename:
            files[name] = filename
        else:
            payload = part.get_payload(decode=True) or b""
            fields[name] = payload.decode("utf-8", errors="replace").strip()
    return fields, files


@contextmanager
def run_mock_portal_server(
    scenario: str,
    job_title: str,
    company_name: str,
) -> Iterator[str]:
    """Run an isolated in-process HTTP mock portal so Playwright tests real browser form submission."""

    class _MockPortalHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path.startswith("/apply/"):
                req_scenario = parsed.path.split("/apply/", 1)[1] or scenario
                html_str = render_mock_portal_html(
                    scenario=req_scenario,
                    job_title=job_title,
                    company_name=company_name,
                    submit_action="/submit",
                )
                encoded = html_str.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)
                return

            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:
            if urlparse(self.path).path != "/submit":
                self.send_response(404)
                self.end_headers()
                return

            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length)
            ctype = self.headers.get("Content-Type", "")
            fields, files = _parse_multipart_submission(ctype, body)

            full_name = fields.get("full_name", "")
            email = fields.get("email", "")
            why_join = fields.get("why_join", "")
            legal = fields.get("legal_accuracy_cert", "")
            resume_fn = files.get("resume_file")
            cl_fn = files.get("cover_letter_file")

            if not full_name or not email or not why_join or not legal or not resume_fn:
                err_html = (
                    "<html><body><main id='mock-error'><h1>Submission Failed</h1>"
                    "<p>Missing required fields, resume upload, or legal declaration.</p>"
                    "</main></body></html>"
                ).encode("utf-8")
                self.send_response(400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(err_html)))
                self.end_headers()
                self.wfile.write(err_html)
                return

            ok_html = render_mock_submission_result_html(
                scenario=fields.get("scenario", scenario),
                company_name=fields.get("company_name", company_name),
                job_title=fields.get("job_title", job_title),
                full_name=full_name,
                resume_filename=resume_fn,
                cover_letter_filename=cl_fn,
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(ok_html)))
            self.end_headers()
            self.wfile.write(ok_html)

    server = ThreadingHTTPServer(("127.0.0.1", 0), _MockPortalHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}/apply/{scenario}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def prepare_application_with_playwright(
    job: Job,
    data: CandidateApplicationData,
    test_mode: bool = False,
    mock_scenario: str = "standard",
) -> PreparedApplicationResult:
    """Inspect a job application form safely and return prepared fields + user questions."""
    if test_mode:
        with run_mock_portal_server(mock_scenario, job.title, job.company_name) as live_mock_url:
            adapter = resolve_adapter_for_url(live_mock_url)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                try:
                    page = browser.new_page()
                    res = adapter.inspect_and_prepare(page, live_mock_url, data)
                finally:
                    browser.close()
            res.target_url = f"mock://local-portal/{mock_scenario}"
            return res

    adapter = resolve_adapter_for_url(job.application_url)
    if not adapter.tested_and_supported:
        return adapter.inspect_and_prepare(None, job.application_url, data)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            return adapter.inspect_and_prepare(page, job.application_url, data)
        finally:
            browser.close()


def submit_approved_application_with_playwright(
    job: Job,
    target_url: str,
    is_test_mode: bool,
    data: CandidateApplicationData,
    approved_answers: dict[str, str],
    accepted_legal_keys: list[str],
) -> SubmissionVerificationResult:
    """Execute Playwright submission ONLY after explicit user approval and verify confirmation."""
    if is_test_mode or target_url.startswith("mock://local-portal/"):
        scenario = target_url.split("mock://local-portal/", 1)[-1] or "standard"
        with run_mock_portal_server(scenario, job.title, job.company_name) as live_mock_url:
            adapter = resolve_adapter_for_url(live_mock_url)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                try:
                    page = browser.new_page()
                    return adapter.submit_approved(
                        page=page,
                        url=live_mock_url,
                        data=data,
                        approved_answers=approved_answers,
                        accepted_legal_keys=accepted_legal_keys,
                    )
                finally:
                    browser.close()

    adapter = resolve_adapter_for_url(target_url)
    if not adapter.tested_and_supported:
        return SubmissionVerificationResult(
            outcome_status="Failed",
            error_message="External site does not have a verified automation adapter. Submit manually.",
            step_logs=[
                {
                    "step": "submit_blocked",
                    "status": "blocked",
                    "message": "Automation refused on untested external site.",
                    "timestamp": now_iso(),
                }
            ],
        )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            return adapter.submit_approved(
                page=page,
                url=target_url,
                data=data,
                approved_answers=approved_answers,
                accepted_legal_keys=accepted_legal_keys,
            )
        finally:
            browser.close()
