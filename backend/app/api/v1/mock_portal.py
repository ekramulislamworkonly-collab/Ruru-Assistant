import html
import uuid

from fastapi import APIRouter, Form, UploadFile, File, Query
from fastapi.responses import HTMLResponse

router = APIRouter(prefix="/mock-portal", tags=["Mock Application Portal (Test Mode)"])


def render_mock_portal_html(
    scenario: str = "standard",
    job_title: str = "Software Engineer",
    company_name: str = "Nimbus Data",
    submit_action: str = "/api/v1/mock-portal/submit",
) -> str:
    """Build deterministic HTML application form scenarios for Playwright test mode."""
    safe_title = html.escape(job_title)
    safe_company = html.escape(company_name)

    if scenario == "captcha":
        return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Apply - {safe_title}</title></head>
<body>
  <main>
    <h1>Apply for {safe_title} at {safe_company}</h1>
    <div id="captcha-widget" class="g-recaptcha" data-sitekey="mock-test-key">
      <p>Security Check: Please complete the CAPTCHA to verify you are human before continuing.</p>
    </div>
    <form method="post" action="{html.escape(submit_action)}">
      <label for="full_name">Full Name</label>
      <input id="full_name" name="full_name" type="text" required />
      <button type="submit">Submit Application</button>
    </form>
  </main>
</body>
</html>"""

    if scenario == "auth_wall":
        return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Sign In Required - {safe_company}</title></head>
<body>
  <main>
    <h1>Sign in to {safe_company} Careers</h1>
    <p>Authentication required before accessing the {safe_title} application form.</p>
    <form method="post" action="/login">
      <label for="login_email">Account Email</label>
      <input id="login_email" name="email" type="email" required />
      <label for="login_password">Password</label>
      <input id="login_password" name="password" type="password" required />
      <button type="submit">Sign In</button>
    </form>
  </main>
</body>
</html>"""

    return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>{safe_title} Application — {safe_company} (Local Mock ATS)</title>
  <style>
    body {{ font-family: Arial, sans-serif; max-width: 720px; margin: 24px auto; padding: 0 16px; color: #111827; }}
    fieldset {{ margin-bottom: 18px; padding: 14px; border: 1px solid #d1d5db; border-radius: 6px; }}
    legend {{ font-weight: bold; padding: 0 6px; }}
    label {{ display: block; margin: 10px 0 4px; font-size: 14px; font-weight: 600; }}
    input[type="text"], input[type="email"], input[type="url"], select, textarea {{
      width: 100%; padding: 8px; border: 1px solid #9ca3af; border-radius: 4px; box-sizing: border-box;
    }}
    .checkbox-row {{ display: flex; align-items: center; gap: 8px; margin-top: 12px; }}
    .checkbox-row input {{ width: auto; }}
    button {{ background: #1d4ed8; color: #fff; border: none; padding: 10px 18px; border-radius: 6px; font-size: 15px; cursor: pointer; }}
  </style>
</head>
<body>
  <main id="mock-ats-portal" data-ruru-mock-ats="true" data-scenario="{html.escape(scenario)}">
    <h1>Apply for {safe_title}</h1>
    <p>Company: <strong>{safe_company}</strong> (Local Test Mode Form)</p>

    <form id="ruru-application-form" method="post" action="{html.escape(submit_action)}" enctype="multipart/form-data">
      <input type="hidden" name="scenario" value="{html.escape(scenario)}" />
      <input type="hidden" name="job_title" value="{safe_title}" />
      <input type="hidden" name="company_name" value="{safe_company}" />

      <fieldset>
        <legend>Personal Information</legend>
        <label for="full_name">Full Name *</label>
        <input id="full_name" name="full_name" type="text" required />

        <label for="email">Email Address *</label>
        <input id="email" name="email" type="email" required />

        <label for="phone">Phone Number *</label>
        <input id="phone" name="phone" type="text" required />

        <label for="location">Location</label>
        <input id="location" name="location" type="text" />

        <label for="linkedin_url">LinkedIn Profile URL</label>
        <input id="linkedin_url" name="linkedin_url" type="url" />

        <label for="github_url">GitHub Profile URL</label>
        <input id="github_url" name="github_url" type="url" />
      </fieldset>

      <fieldset>
        <legend>Education &amp; Verified Experience</legend>
        <label for="school">Highest Education Institution</label>
        <input id="school" name="school" type="text" />

        <label for="degree">Degree &amp; Field of Study</label>
        <input id="degree" name="degree" type="text" />

        <label for="gpa">Verified GPA / Marks</label>
        <input id="gpa" name="gpa" type="text" />

        <label for="recent_company">Most Recent Employer</label>
        <input id="recent_company" name="recent_company" type="text" />

        <label for="recent_title">Most Recent Role Title</label>
        <input id="recent_title" name="recent_title" type="text" />
      </fieldset>

      <fieldset>
        <legend>Documents</legend>
        <label for="resume_file">Tailored Resume (PDF/DOCX) *</label>
        <input id="resume_file" name="resume_file" type="file" accept=".pdf,.docx" required />

        <label for="cover_letter_file">Cover Letter (PDF/DOCX)</label>
        <input id="cover_letter_file" name="cover_letter_file" type="file" accept=".pdf,.docx" />

        <label for="cover_letter_text">Cover Letter Note</label>
        <textarea id="cover_letter_text" name="cover_letter_text" rows="4"></textarea>
      </fieldset>

      <fieldset>
        <legend>Employer Screening Questions</legend>
        <label for="why_join">Why are you interested in joining {safe_company} as {safe_title}? *</label>
        <textarea id="why_join" name="why_join" rows="3" required data-question-key="why_join"></textarea>

        <label for="onsite_availability">Are you able to meet the location or hybrid schedule for this position? *</label>
        <select id="onsite_availability" name="onsite_availability" required data-question-key="onsite_availability">
          <option value="">Select an option</option>
          <option value="Yes, comfortable with listed schedule">Yes, comfortable with listed schedule</option>
          <option value="Need remote arrangement">Need remote arrangement</option>
          <option value="Need relocation timeline">Need relocation timeline</option>
        </select>
      </fieldset>

      <fieldset>
        <legend>Legal Declarations</legend>
        <div class="checkbox-row">
          <input id="legal_accuracy_cert" name="legal_accuracy_cert" type="checkbox" required data-legal-key="legal_accuracy_cert" />
          <label for="legal_accuracy_cert" style="margin:0;">
            I certify that all information provided in this application is truthful and accurate. *
          </label>
        </div>
      </fieldset>

      <button id="submit-application-btn" type="submit">Submit Application</button>
    </form>
  </main>
</body>
</html>"""


def render_mock_submission_result_html(
    scenario: str,
    company_name: str,
    job_title: str,
    full_name: str,
    resume_filename: str | None = None,
    cover_letter_filename: str | None = None,
) -> str:
    safe_company = html.escape(company_name)
    safe_title = html.escape(job_title)
    safe_name = html.escape(full_name)

    if scenario == "ambiguous_confirmation":
        return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Submission Queued — {safe_company}</title></head>
<body>
  <main id="mock-confirmation-pending" data-confirmation-status="pending">
    <h1>Request Queued — Processing</h1>
    <p>Thank you {safe_name}. Your submission for {safe_title} at {safe_company} is currently queued for processing.</p>
    <p>Confirmation is pending final email verification.</p>
  </main>
</body>
</html>"""

    confirmation_id = f"MOCK-{uuid.uuid4().hex[:10].upper()}"
    return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Application Confirmed — {safe_company}</title></head>
<body>
  <main id="mock-confirmation-success" data-confirmation-status="confirmed">
    <h1>Application Submitted Successfully</h1>
    <p>Thank you, <strong>{safe_name}</strong>! Your application for <strong>{safe_title}</strong> at <strong>{safe_company}</strong> has been received.</p>
    <p>Confirmation ID: <strong id="confirmation-id">{confirmation_id}</strong></p>
    <p>Resume Uploaded: <span id="uploaded-resume">{html.escape(resume_filename or "None")}</span></p>
    <p>Cover Letter Uploaded: <span id="uploaded-cover-letter">{html.escape(cover_letter_filename or "None")}</span></p>
  </main>
</body>
</html>"""


@router.get("/apply/{scenario}", response_class=HTMLResponse)
def get_mock_application_form(
    scenario: str = "standard",
    job_title: str = Query(default="Software Engineer"),
    company_name: str = Query(default="Nimbus Data"),
) -> HTMLResponse:
    return HTMLResponse(
        content=render_mock_portal_html(
            scenario=scenario,
            job_title=job_title,
            company_name=company_name,
        )
    )


@router.post("/submit", response_class=HTMLResponse)
async def submit_mock_application_form(
    scenario: str = Form(default="standard"),
    job_title: str = Form(default="Software Engineer"),
    company_name: str = Form(default="Nimbus Data"),
    full_name: str = Form(default="Candidate"),
    email: str = Form(default=""),
    phone: str = Form(default=""),
    why_join: str = Form(default=""),
    onsite_availability: str = Form(default=""),
    legal_accuracy_cert: str | None = Form(default=None),
    resume_file: UploadFile = File(...),
    cover_letter_file: UploadFile | None = File(default=None),
) -> HTMLResponse:
    if not full_name.strip() or not email.strip() or not why_join.strip() or not legal_accuracy_cert:
        return HTMLResponse(
            status_code=400,
            content="<html><body><main id='mock-error'><h1>Submission Failed</h1><p>Missing required fields or legal certification.</p></main></body></html>",
        )

    await resume_file.read()
    cl_name = cover_letter_file.filename if cover_letter_file and cover_letter_file.filename else None
    if cover_letter_file:
        await cover_letter_file.read()

    return HTMLResponse(
        content=render_mock_submission_result_html(
            scenario=scenario,
            company_name=company_name,
            job_title=job_title,
            full_name=full_name,
            resume_filename=resume_file.filename,
            cover_letter_filename=cl_name,
        )
    )
