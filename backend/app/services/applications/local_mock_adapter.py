from pathlib import Path
import re
import tempfile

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


class LocalMockPortalAdapter(ApplicationFormAdapter):
    """Tested Playwright adapter for Ruru's local mock ATS application portal."""

    name = "local_mock_portal"
    label = "Local Mock ATS Portal (Tested)"
    tested_and_supported = True
    notes = "Full Playwright DOM inspection, resume/cover-letter upload, unknown Q&A pause, and confirmation verification."

    def can_handle(self, url: str) -> bool:
        lower = url.lower()
        return "/mock-portal/" in lower or (
            ("127.0.0.1" in lower or "localhost" in lower) and "/apply/" in lower
        )

    def _safe_fill_text(self, page: Page, selector: str, value: str) -> bool:
        if not value:
            return False
        loc = page.locator(selector)
        if loc.count() == 0:
            return False
        loc.first.fill(value)
        return True

    def inspect_and_prepare(
        self,
        page: Page | None,
        url: str,
        data: CandidateApplicationData,
    ) -> PreparedApplicationResult:
        if page is None:
            return PreparedApplicationResult(
                adapter_name=self.name,
                target_url=url,
                automation_supported=False,
                execution_mode="manual",
                blocked_reason="playwright_unavailable",
                error_message="Playwright page handle is unavailable.",
            )

        logs: list[dict] = []
        logs.append(
            {
                "step": "open_url",
                "status": "ok",
                "message": f"Opened application URL in Playwright Chromium: {url}",
                "timestamp": now_iso(),
            }
        )
        page.goto(url, wait_until="domcontentloaded", timeout=15000)

        captcha_reason = detect_captcha_or_bot_gate(page)
        if captcha_reason:
            logs.append(
                {
                    "step": "safety_check",
                    "status": "blocked",
                    "message": "CAPTCHA / human verification detected. Stopped automation cleanly (never bypassed).",
                    "timestamp": now_iso(),
                }
            )
            return PreparedApplicationResult(
                adapter_name=self.name,
                target_url=url,
                automation_supported=False,
                execution_mode="manual",
                blocked_reason=captcha_reason,
                step_logs=logs,
                error_message="CAPTCHA detected. Please apply manually using the prepared documents.",
            )

        auth_reason = detect_auth_gate(page)
        if auth_reason:
            logs.append(
                {
                    "step": "safety_check",
                    "status": "blocked",
                    "message": "Authentication / login gate detected. Stopped automation cleanly (never bypassed).",
                    "timestamp": now_iso(),
                }
            )
            return PreparedApplicationResult(
                adapter_name=self.name,
                target_url=url,
                automation_supported=False,
                execution_mode="manual",
                blocked_reason=auth_reason,
                step_logs=logs,
                error_message="Site requires manual sign-in. Complete login yourself and apply manually.",
            )

        if page.locator("#ruru-application-form").count() == 0:
            logs.append(
                {
                    "step": "identify_form",
                    "status": "blocked",
                    "message": "Expected application form structure not recognized.",
                    "timestamp": now_iso(),
                }
            )
            return PreparedApplicationResult(
                adapter_name=self.name,
                target_url=url,
                automation_supported=False,
                execution_mode="manual",
                blocked_reason="unsupported_site",
                step_logs=logs,
                error_message="Application form structure could not be identified reliably.",
            )

        logs.append(
            {
                "step": "identify_form",
                "status": "ok",
                "message": "Identified Local Mock ATS application form (#ruru-application-form).",
                "timestamp": now_iso(),
            }
        )

        # Fill verified personal, education, and experience fields on the inspected form
        known_mappings: list[tuple[str, str, str, str, bool]] = [
            ("full_name", "Full Name", "text", data.full_name, True),
            ("email", "Email Address", "email", data.email, True),
            ("phone", "Phone Number", "text", data.phone_number, True),
            ("location", "Location", "text", data.location, False),
            ("linkedin_url", "LinkedIn URL", "url", data.linkedin_url, False),
            ("github_url", "GitHub URL", "url", data.github_url, False),
            ("school", "Highest Education Institution", "text", data.school, False),
            ("degree", "Degree & Field of Study", "text", data.degree, False),
            ("gpa", "Verified GPA / Marks", "text", data.gpa, False),
            ("recent_company", "Most Recent Employer", "text", data.recent_company, False),
            ("recent_title", "Most Recent Role Title", "text", data.recent_title, False),
        ]

        detected_fields: list[dict] = []
        filled_payload: dict[str, str] = {}

        for field_name, label, ftype, value, req in known_mappings:
            selector = f"[name='{field_name}']"
            if page.locator(selector).count() > 0:
                self._safe_fill_text(page, selector, value)
                filled_payload[field_name] = value
                detected_fields.append(
                    {
                        "name": field_name,
                        "label": label,
                        "field_type": ftype,
                        "required": req,
                        "mapped_to": f"verified.{field_name}",
                        "value_preview": value or "(not set)",
                        "needs_user_input": bool(req and not value.strip()),
                    }
                )

        # Detect document inputs
        resume_input_present = page.locator("input[type='file'][name='resume_file']").count() > 0
        resume_attached = bool(resume_input_present and data.resume_pdf_bytes)
        if resume_input_present:
            detected_fields.append(
                {
                    "name": "resume_file",
                    "label": "Tailored Resume PDF",
                    "field_type": "file",
                    "required": True,
                    "mapped_to": "customized_resume.pdf",
                    "value_preview": data.resume_filename if resume_attached else "Missing tailored resume",
                    "needs_user_input": not resume_attached,
                }
            )

        cover_input_present = page.locator("input[type='file'][name='cover_letter_file']").count() > 0
        cover_text_present = page.locator("textarea[name='cover_letter_text']").count() > 0
        cover_letter_attached = bool(
            (cover_input_present and data.cover_letter_pdf_bytes)
            or (cover_text_present and data.cover_letter_text.strip())
        )
        if cover_input_present or cover_text_present:
            if cover_text_present and data.cover_letter_text.strip():
                self._safe_fill_text(page, "textarea[name='cover_letter_text']", data.cover_letter_text[:1500])
                filled_payload["cover_letter_text"] = data.cover_letter_text[:1500]
            detected_fields.append(
                {
                    "name": "cover_letter",
                    "label": "Cover Letter Attachment / Note",
                    "field_type": "file",
                    "required": False,
                    "mapped_to": "cover_letter.pdf",
                    "value_preview": data.cover_letter_filename if cover_letter_attached else "Optional / Not generated",
                    "needs_user_input": False,
                }
            )

        # Detect unknown screening questions without inventing answers
        unknown_questions: list[dict] = []
        q_loc = page.locator("[data-question-key]")
        for idx in range(q_loc.count()):
            el = q_loc.nth(idx)
            q_key = el.get_attribute("data-question-key") or el.get_attribute("name") or f"question_{idx}"
            label_loc = page.locator(f"label[for='{q_key}']")
            q_label = label_loc.first.inner_text().strip() if label_loc.count() > 0 else q_key
            tag = el.evaluate("node => node.tagName.toLowerCase()")
            options: list[str] = []
            if tag == "select":
                opt_loc = el.locator("option")
                for o_idx in range(opt_loc.count()):
                    val = (opt_loc.nth(o_idx).get_attribute("value") or "").strip()
                    if val:
                        options.append(val)
            unknown_questions.append(
                {
                    "key": q_key,
                    "label": q_label,
                    "field_type": "select" if tag == "select" else "textarea",
                    "required": el.get_attribute("required") is not None,
                    "options": options,
                    "answer": "",
                }
            )
            detected_fields.append(
                {
                    "name": q_key,
                    "label": q_label,
                    "field_type": "select" if tag == "select" else "textarea",
                    "required": el.get_attribute("required") is not None,
                    "mapped_to": None,
                    "value_preview": None,
                    "needs_user_input": True,
                }
            )

        # Detect legal declaration checkboxes (NEVER accepted automatically)
        legal_declarations: list[dict] = []
        legal_loc = page.locator("[data-legal-key]")
        for idx in range(legal_loc.count()):
            el = legal_loc.nth(idx)
            l_key = el.get_attribute("data-legal-key") or el.get_attribute("name") or f"legal_{idx}"
            label_loc = page.locator(f"label[for='{l_key}']")
            l_label = label_loc.first.inner_text().strip() if label_loc.count() > 0 else l_key
            legal_declarations.append(
                {
                    "key": l_key,
                    "label": l_label,
                    "required": el.get_attribute("required") is not None,
                    "accepted": False,
                }
            )

        logs.append(
            {
                "step": "prepare_draft",
                "status": "ok",
                "message": (
                    f"Prepared {len(filled_payload)} verified fields, paused for "
                    f"{len(unknown_questions)} employer question(s) and {len(legal_declarations)} legal declaration(s). "
                    "Awaiting explicit user approval before submission."
                ),
                "timestamp": now_iso(),
            }
        )

        return PreparedApplicationResult(
            adapter_name=self.name,
            target_url=url,
            automation_supported=True,
            execution_mode="playwright",
            blocked_reason=None,
            detected_fields=detected_fields,
            filled_payload=filled_payload,
            unknown_questions=unknown_questions,
            legal_declarations=legal_declarations,
            resume_attached=resume_attached,
            cover_letter_attached=cover_letter_attached,
            step_logs=logs,
        )

    def submit_approved(
        self,
        page: Page,
        url: str,
        data: CandidateApplicationData,
        approved_answers: dict[str, str],
        accepted_legal_keys: list[str],
    ) -> SubmissionVerificationResult:
        logs: list[dict] = []
        page.goto(url, wait_until="domcontentloaded", timeout=15000)

        captcha_reason = detect_captcha_or_bot_gate(page)
        if captcha_reason:
            return SubmissionVerificationResult(
                outcome_status="Failed",
                error_message="CAPTCHA appeared prior to submission. Aborted without bypassing.",
                step_logs=[
                    {
                        "step": "submit_safety_check",
                        "status": "blocked",
                        "message": "CAPTCHA detected during submit; aborted cleanly.",
                        "timestamp": now_iso(),
                    }
                ],
            )

        # Fill verified personal, education, and experience details
        for name, val in (
            ("full_name", data.full_name),
            ("email", data.email),
            ("phone", data.phone_number),
            ("location", data.location),
            ("linkedin_url", data.linkedin_url),
            ("github_url", data.github_url),
            ("school", data.school),
            ("degree", data.degree),
            ("gpa", data.gpa),
            ("recent_company", data.recent_company),
            ("recent_title", data.recent_title),
        ):
            self._safe_fill_text(page, f"[name='{name}']", val)

        if data.cover_letter_text.strip():
            self._safe_fill_text(page, "textarea[name='cover_letter_text']", data.cover_letter_text[:1500])

        # Fill explicit user answers to unknown questions
        for key, answer in approved_answers.items():
            sel_input = page.locator(f"[name='{key}']")
            if sel_input.count() == 0:
                continue
            tag = sel_input.first.evaluate("n => n.tagName.toLowerCase()")
            if tag == "select":
                sel_input.first.select_option(answer)
            else:
                sel_input.first.fill(answer)

        # Check ONLY user-accepted legal declarations
        for legal_key in accepted_legal_keys:
            cb = page.locator(f"input[type='checkbox'][name='{legal_key}']")
            if cb.count() > 0:
                cb.first.check()

        # Upload real PDF documents via temporary directory
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            if data.resume_pdf_bytes and page.locator("input[name='resume_file']").count() > 0:
                resume_path = tmp_path / data.resume_filename
                resume_path.write_bytes(data.resume_pdf_bytes)
                page.set_input_files("input[name='resume_file']", str(resume_path))

            if data.cover_letter_pdf_bytes and page.locator("input[name='cover_letter_file']").count() > 0:
                cl_path = tmp_path / data.cover_letter_filename
                cl_path.write_bytes(data.cover_letter_pdf_bytes)
                page.set_input_files("input[name='cover_letter_file']", str(cl_path))

            logs.append(
                {
                    "step": "submit_form",
                    "status": "ok",
                    "message": "Filled approved responses, uploaded documents, and clicked Submit.",
                    "timestamp": now_iso(),
                }
            )
            page.click("#submit-application-btn")
            page.wait_for_load_state("domcontentloaded", timeout=15000)

        # Verify submission outcome carefully
        if page.locator("#mock-confirmation-success").count() > 0:
            conf_id_loc = page.locator("#confirmation-id")
            conf_id = conf_id_loc.first.inner_text().strip() if conf_id_loc.count() > 0 else None
            msg = page.locator("#mock-confirmation-success").first.inner_text().strip()
            msg_compact = re.sub(r"\s+", " ", msg)
            logs.append(
                {
                    "step": "verify_result",
                    "status": "ok",
                    "message": f"Verified confirmed submission (Confirmation ID: {conf_id}).",
                    "timestamp": now_iso(),
                }
            )
            return SubmissionVerificationResult(
                outcome_status="Submitted",
                confirmation_id=conf_id,
                confirmation_message=msg_compact,
                confirmation_url=page.url,
                step_logs=logs,
            )

        if page.locator("#mock-confirmation-pending").count() > 0:
            msg = page.locator("#mock-confirmation-pending").first.inner_text().strip()
            msg_compact = re.sub(r"\s+", " ", msg)
            logs.append(
                {
                    "step": "verify_result",
                    "status": "warning",
                    "message": "Portal returned queued/ambiguous response; marked Confirmation Pending.",
                    "timestamp": now_iso(),
                }
            )
            return SubmissionVerificationResult(
                outcome_status="Confirmation Pending",
                confirmation_id=None,
                confirmation_message=msg_compact,
                confirmation_url=page.url,
                step_logs=logs,
            )

        error_text = (page.locator("body").inner_text() or "Submission could not be verified.").strip()
        logs.append(
            {
                "step": "verify_result",
                "status": "error",
                "message": "Confirmation verification failed.",
                "timestamp": now_iso(),
            }
        )
        return SubmissionVerificationResult(
            outcome_status="Failed",
            error_message=error_text[:500],
            confirmation_url=page.url,
            step_logs=logs,
        )
