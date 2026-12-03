from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import pymupdf
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.db.session import get_db
from app.main import app
from app.models import Base
from app.models.job import Job
from app.models.user import User
from app.schemas.resume import (
    EducationItem,
    ExperienceItem,
    PersonalInformation,
    ProjectItem,
    StructuredResumeData,
)


def _build_master_pdf_bytes() -> bytes:
    lines = [
        "Elena Rostova",
        "San Francisco, CA | elena@example.com | +1 (415) 555-0142",
        "https://linkedin.com/in/elenarostova | https://github.com/elenarostova",
        "",
        "Professional Summary",
        "Backend engineer experienced in Python, FastAPI, PostgreSQL, and Docker.",
        "",
        "Education",
        "UC Berkeley | B.S. Computer Science | GPA: 3.9/4.0 | 2018 - 2022",
        "",
        "Technical Skills",
        "Python, FastAPI, PostgreSQL, Redis, Docker",
        "",
        "Work Experience",
        "Software Engineer | CloudScale Labs | Jan 2023 - Present",
        "- Built asynchronous FastAPI ingestion pipelines.",
    ]
    doc = pymupdf.open()
    page = doc.new_page()
    y = 40
    for line in lines:
        page.insert_text((45, y), line, fontsize=10)
        y += 14
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.fixture()
def applications_env(
    tmp_path: Path,
    monkeypatch,
) -> Generator[tuple[TestClient, Session], None, None]:
    storage_dir = tmp_path / "resume_storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("RESUME_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("AI_PROVIDER", "local")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    get_settings.cache_clear()

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()

    def override_get_db() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, session
    finally:
        app.dependency_overrides.clear()
        session.close()
        Base.metadata.drop_all(bind=engine)
        get_settings.cache_clear()


def _seed_full_candidate_and_jobs(client: TestClient, session: Session) -> list[Job]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Elena Rostova",
            "email": "elena@example.com",
            "password": "Password123",
        },
    )
    assert reg.status_code == 201

    patch_res = client.patch(
        "/api/v1/users/me",
        json={
            "full_name": "Elena Rostova",
            "phone_number": "+1 (415) 555-0142",
            "location": "San Francisco, CA",
            "linkedin_url": "https://linkedin.com/in/elenarostova",
            "github_url": "https://github.com/elenarostova",
            "portfolio_url": "https://elenarostova.dev",
        },
    )
    assert patch_res.status_code == 200

    up_res = client.post(
        "/api/v1/master-resume/upload",
        files={"file": ("elena_master.pdf", _build_master_pdf_bytes(), "application/pdf")},
    )
    assert up_res.status_code == 201

    structured = StructuredResumeData(
        personal_information=PersonalInformation(
            full_name="Elena Rostova",
            email="elena@example.com",
            phone_number="+1 (415) 555-0142",
            location="San Francisco, CA",
            linkedin_url="https://linkedin.com/in/elenarostova",
            github_url="https://github.com/elenarostova",
        ),
        professional_summary="Backend engineer specializing in Python, FastAPI, PostgreSQL, and Docker.",
        education=[
            EducationItem(
                id="edu-1",
                institution="University of California, Berkeley",
                degree="B.S.",
                field_of_study="Computer Science",
                start_date="2018",
                end_date="2022",
                gpa="3.9/4.0",
            )
        ],
        programming_languages=["Python", "SQL"],
        frameworks=["FastAPI"],
        technical_skills=["PostgreSQL", "Docker"],
        work_experience=[
            ExperienceItem(
                id="exp-1",
                company="CloudScale Labs",
                title="Software Engineer",
                start_date="Jan 2023",
                is_current=True,
                description="Built FastAPI ingestion services.",
            )
        ],
        projects=[
            ProjectItem(
                id="proj-1",
                name="Ruru API Engine",
                tech_stack=["Python", "FastAPI", "PostgreSQL", "Docker"],
                description="Async ingestion platform.",
            )
        ],
    )
    save_master = client.put(
        "/api/v1/master-resume",
        json={
            "structured_data": structured.model_dump(mode="json"),
            "verification_flags": [],
            "change_note": "Verified Phase 9 fixture data",
        },
    )
    assert save_master.status_code == 200

    user = session.scalar(select(User).where(User.email == "elena@example.com"))
    assert user is not None

    now = datetime.now(timezone.utc)
    jobs = [
        Job(
            user_id=user.id,
            title="Backend Python Engineer",
            company_name="Nimbus Data",
            description="Python FastAPI PostgreSQL Docker API role.",
            required_skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
            employment_type="Full-time",
            location="San Francisco, CA",
            application_url="https://nimbus.example.com/jobs/backend-python",
            normalized_url="https://nimbus.example.com/jobs/backend-python",
            primary_source_name="Nimbus Careers",
            canonical_fingerprint=f"fp-app-{idx}",
            discovered_at=now,
            last_seen_at=now,
        )
        for idx in range(5)
    ]
    jobs[1].title = "Platform Engineer (CAPTCHA)"
    jobs[2].title = "Security Engineer (Auth Wall)"
    jobs[3].title = "Data Engineer (Ambiguous Receipt)"
    jobs[4].title = "External Portal Engineer"

    session.add_all(jobs)
    session.commit()
    for job in jobs:
        session.refresh(job)
    return jobs


def test_playwright_prepare_approval_gate_submit_confirmation_and_duplicate_block(
    applications_env: tuple[TestClient, Session],
) -> None:
    client, session = applications_env
    jobs = _seed_full_candidate_and_jobs(client, session)
    target_job = jobs[0]

    # Pipeline starts at Discovered -> Analyzed -> Resume Generated
    pipe1 = client.get("/api/v1/applications/pipeline")
    assert pipe1.status_code == 200
    row = next(r for r in pipe1.json() if r["job"]["id"] == str(target_job.id))
    assert row["computed_stage"] == "Discovered"

    match_res = client.post(f"/api/v1/matching/jobs/{target_job.id}/analyze")
    assert match_res.status_code == 200
    pipe2 = client.get("/api/v1/applications/pipeline")
    row2 = next(r for r in pipe2.json() if r["job"]["id"] == str(target_job.id))
    assert row2["computed_stage"] == "Analyzed"

    cust_res = client.post(
        "/api/v1/customized-resumes/generate",
        json={"job_id": str(target_job.id), "template_name": "ats_classic"},
    )
    assert cust_res.status_code == 200
    cl_res = client.post(
        "/api/v1/cover-letters/generate",
        json={"job_id": str(target_job.id), "tone": "professional"},
    )
    assert cl_res.status_code == 200

    pipe3 = client.get("/api/v1/applications/pipeline")
    row3 = next(r for r in pipe3.json() if r["job"]["id"] == str(target_job.id))
    assert row3["computed_stage"] == "Resume Generated"

    # 1. Prepare application via real Playwright Chromium in Test Mode (standard mock portal)
    prep_res = client.post(
        "/api/v1/applications/prepare",
        json={
            "job_id": str(target_job.id),
            "test_mode": True,
            "mock_scenario": "standard",
        },
    )
    assert prep_res.status_code == 200
    app_data = prep_res.json()
    app_id = app_data["id"]

    assert app_data["status"] == "Awaiting Approval"
    assert app_data["automation_supported"] is True
    assert app_data["execution_mode"] == "playwright"
    assert app_data["user_approved"] is False
    assert app_data["resume_attached"] is True
    assert app_data["cover_letter_attached"] is True
    assert app_data["filled_payload"]["full_name"] == "Elena Rostova"
    assert app_data["filled_payload"]["gpa"] == "3.9/4.0"
    assert app_data["filled_payload"]["recent_company"] == "CloudScale Labs"
    assert len(app_data["unknown_questions"]) == 2
    assert all(q["answer"] == "" for q in app_data["unknown_questions"])
    assert len(app_data["legal_declarations"]) == 1
    assert app_data["legal_declarations"][0]["accepted"] is False

    # 2. Submit BEFORE explicit approval MUST fail cleanly (403)
    blocked_submit = client.post(f"/api/v1/applications/{app_id}/submit")
    assert blocked_submit.status_code == 403

    # 3. Approve without answering required questions MUST fail (422)
    missing_q = client.post(
        f"/api/v1/applications/{app_id}/approve",
        json={"answers": {}, "accepted_legal_keys": ["legal_accuracy_cert"], "approve": True},
    )
    assert missing_q.status_code == 422

    # 4. Approve without explicit legal acceptance MUST fail (422)
    missing_legal = client.post(
        f"/api/v1/applications/{app_id}/approve",
        json={
            "answers": {
                "why_join": "Excited by Nimbus Data's distributed Python architecture.",
                "onsite_availability": "Yes, comfortable with listed schedule",
            },
            "accepted_legal_keys": [],
            "approve": True,
        },
    )
    assert missing_legal.status_code == 422

    # 5. Full explicit approval -> Ready to Apply
    approve_res = client.post(
        f"/api/v1/applications/{app_id}/approve",
        json={
            "answers": {
                "why_join": "Excited by Nimbus Data's distributed Python architecture.",
                "onsite_availability": "Yes, comfortable with listed schedule",
            },
            "accepted_legal_keys": ["legal_accuracy_cert"],
            "approve": True,
        },
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "Ready to Apply"
    assert approve_res.json()["user_approved"] is True

    # 6. Submit approved application via real Playwright Chromium -> verified Submitted
    submit_res = client.post(f"/api/v1/applications/{app_id}/submit")
    assert submit_res.status_code == 200
    submitted = submit_res.json()
    assert submitted["status"] == "Submitted"
    assert submitted["confirmation_id"] is not None
    assert submitted["confirmation_id"].startswith("MOCK-")
    assert "Ruru-Resume" in (submitted["confirmation_message"] or "")
    assert submitted["submitted_at"] is not None

    # 7. Duplicate application prevention (409 on re-prepare or re-submit)
    dup_prepare = client.post(
        "/api/v1/applications/prepare",
        json={"job_id": str(target_job.id), "test_mode": True, "mock_scenario": "standard"},
    )
    assert dup_prepare.status_code == 409
    dup_submit = client.post(f"/api/v1/applications/{app_id}/submit")
    assert dup_submit.status_code == 409


def test_captcha_auth_wall_external_fallback_and_ambiguous_confirmation(
    applications_env: tuple[TestClient, Session],
) -> None:
    client, session = applications_env
    jobs = _seed_full_candidate_and_jobs(client, session)

    # Check adapters list truthfully claims support only for tested local mock adapter
    adapters_res = client.get("/api/v1/applications/adapters")
    assert adapters_res.status_code == 200
    adapters = {a["name"]: a for a in adapters_res.json()}
    assert adapters["local_mock_portal"]["tested_and_supported"] is True
    assert adapters["manual_fallback"]["tested_and_supported"] is False

    # Prepare tailored resumes for test jobs
    for job in jobs[1:]:
        r = client.post(
            "/api/v1/customized-resumes/generate",
            json={"job_id": str(job.id), "template_name": "ats_modern"},
        )
        assert r.status_code == 200

    # 1. CAPTCHA scenario stops immediately -> Manual fallback kit
    captcha_prep = client.post(
        "/api/v1/applications/prepare",
        json={"job_id": str(jobs[1].id), "test_mode": True, "mock_scenario": "captcha"},
    )
    assert captcha_prep.status_code == 200
    assert captcha_prep.json()["execution_mode"] == "manual"
    assert captcha_prep.json()["blocked_reason"] == "captcha_detected"
    assert captcha_prep.json()["automation_supported"] is False

    # 2. Auth wall scenario stops immediately -> Manual fallback kit
    auth_prep = client.post(
        "/api/v1/applications/prepare",
        json={"job_id": str(jobs[2].id), "test_mode": True, "mock_scenario": "auth_wall"},
    )
    assert auth_prep.status_code == 200
    assert auth_prep.json()["execution_mode"] == "manual"
    assert auth_prep.json()["blocked_reason"] == "auth_required"

    # 3. Ambiguous confirmation -> transitions cleanly to Confirmation Pending, NOT Submitted
    amb_prep = client.post(
        "/api/v1/applications/prepare",
        json={
            "job_id": str(jobs[3].id),
            "test_mode": True,
            "mock_scenario": "ambiguous_confirmation",
        },
    )
    assert amb_prep.status_code == 200
    amb_id = amb_prep.json()["id"]

    amb_app = client.post(
        f"/api/v1/applications/{amb_id}/approve",
        json={
            "answers": {
                "why_join": "Strong alignment with Data Engineering skills.",
                "onsite_availability": "Yes, comfortable with listed schedule",
            },
            "accepted_legal_keys": ["legal_accuracy_cert"],
            "approve": True,
        },
    )
    assert amb_app.status_code == 200

    amb_sub = client.post(f"/api/v1/applications/{amb_id}/submit")
    assert amb_sub.status_code == 200
    assert amb_sub.json()["status"] == "Confirmation Pending"
    assert amb_sub.json()["confirmation_id"] is None

    # User later confirms receipt -> transitions to Submitted
    confirm_res = client.post(
        f"/api/v1/applications/{amb_id}/confirm",
        json={
            "confirmation_id": "EMAIL-VERIFIED-777",
            "confirmation_message": "Received confirmation email from Data team.",
        },
    )
    assert confirm_res.status_code == 200
    assert confirm_res.json()["status"] == "Submitted"
    assert confirm_res.json()["confirmation_id"] == "EMAIL-VERIFIED-777"

    # 4. External untested site -> Manual Fallback + Manual Submission recording
    ext_prep = client.post(
        "/api/v1/applications/prepare",
        json={"job_id": str(jobs[4].id), "test_mode": False},
    )
    assert ext_prep.status_code == 200
    ext_data = ext_prep.json()
    assert ext_data["adapter_name"] == "manual_fallback"
    assert ext_data["execution_mode"] == "manual"
    assert ext_data["automation_supported"] is False

    manual_res = client.post(
        f"/api/v1/applications/{ext_data['id']}/manual-submit",
        json={
            "confirmation_id": "EXT-PORTAL-999",
            "confirmation_message": "Applied manually with tailored PDF.",
            "pending_verification": False,
        },
    )
    assert manual_res.status_code == 200
    assert manual_res.json()["status"] == "Submitted"

    # 5. Cross-user isolation
    client.post(
        "/api/v1/auth/register",
        json={"full_name": "Other User", "email": "other@example.com", "password": "Password123"},
    )
    assert client.get("/api/v1/applications").json() == []
    assert client.get(f"/api/v1/applications/{amb_id}").status_code == 404
