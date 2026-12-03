from collections.abc import Generator
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import docx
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
    ExperienceItem,
    PersonalInformation,
    StructuredResumeData,
)


def _build_master_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 40
    for line in (
        "Elena Rostova",
        "San Francisco, CA | elena@example.com | +1 (415) 555-0142",
        "Professional Summary",
        "Backend engineer experienced in Python, FastAPI, PostgreSQL, and Docker.",
        "Technical Skills",
        "Python, FastAPI, PostgreSQL, Docker",
        "Work Experience",
        "Software Engineer | CloudScale Labs | Jan 2023 - Present",
    ):
        page.insert_text((45, y), line, fontsize=10)
        y += 14
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture()
def tracking_env(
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


def test_tracking_filters_status_notes_activity_exact_resume_and_live_stats(
    tracking_env: tuple[TestClient, Session],
) -> None:
    client, session = tracking_env

    assert (
        client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Elena Rostova",
                "email": "elena@example.com",
                "password": "Password123",
            },
        ).status_code
        == 201
    )

    # Stats start cleanly from zero before seeding
    s0 = client.get("/api/v1/applications/stats").json()
    assert s0["discovered_jobs_count"] == 0
    assert s0["total_applications_count"] == 0

    client.post(
        "/api/v1/master-resume/upload",
        files={"file": ("elena.pdf", _build_master_pdf_bytes(), "application/pdf")},
    )
    structured = StructuredResumeData(
        personal_information=PersonalInformation(
            full_name="Elena Rostova",
            email="elena@example.com",
            phone_number="+1 (415) 555-0142",
        ),
        professional_summary="Backend engineer specializing in Python and FastAPI.",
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
            )
        ],
    )
    client.put(
        "/api/v1/master-resume",
        json={
            "structured_data": structured.model_dump(mode="json"),
            "verification_flags": [],
            "change_note": "Verified master",
        },
    )

    user = session.scalar(select(User).where(User.email == "elena@example.com"))
    assert user is not None

    now = datetime.now(timezone.utc)
    job_nimbus = Job(
        user_id=user.id,
        title="Backend Python Engineer",
        company_name="Nimbus Data",
        description="Full Nimbus Python FastAPI backend description.",
        required_skills=["Python", "FastAPI", "PostgreSQL"],
        employment_type="Full-time",
        location="Remote",
        application_url="https://nimbus.example.com/jobs/101",
        normalized_url="https://nimbus.example.com/jobs/101",
        primary_source_name="Nimbus Careers",
        canonical_fingerprint="fp-track-1",
        discovered_at=now,
        last_seen_at=now,
    )
    job_lumina = Job(
        user_id=user.id,
        title="Frontend UI Developer",
        company_name="Lumina Systems",
        description="React and TypeScript frontend job.",
        required_skills=["TypeScript", "React"],
        employment_type="Full-time",
        location="Remote",
        application_url="https://lumina.example.com/jobs/202",
        normalized_url="https://lumina.example.com/jobs/202",
        primary_source_name="Lumina Feed",
        canonical_fingerprint="fp-track-2",
        discovered_at=now,
        last_seen_at=now,
    )
    session.add_all([job_nimbus, job_lumina])
    session.commit()
    session.refresh(job_nimbus)
    session.refresh(job_lumina)

    # Match analyze & tailor documents for Nimbus job
    match_res = client.post(f"/api/v1/matching/jobs/{job_nimbus.id}/analyze")
    assert match_res.status_code == 200
    expected_score = match_res.json()["overall_score"]

    cust_res = client.post(
        "/api/v1/customized-resumes/generate",
        json={"job_id": str(job_nimbus.id), "template_name": "ats_classic"},
    )
    assert cust_res.status_code == 200
    cust_resume_id = cust_res.json()["customized_resume_id"]
    cust_v1_data = cust_res.json()["active_version"]["structured_data"]

    cl_res = client.post(
        "/api/v1/cover-letters/generate",
        json={"job_id": str(job_nimbus.id), "tone": "professional"},
    )
    assert cl_res.status_code == 200

    # Prepare + Approve + Submit Nimbus application (attaching Resume v1)
    prep_n = client.post(
        "/api/v1/applications/prepare",
        json={"job_id": str(job_nimbus.id), "test_mode": True, "mock_scenario": "standard"},
    ).json()
    app_n_id = prep_n["id"]
    assert prep_n["match_score"] == expected_score
    assert prep_n["job"]["description"] == "Full Nimbus Python FastAPI backend description."

    client.post(
        f"/api/v1/applications/{app_n_id}/approve",
        json={
            "answers": {
                "why_join": "Aligned with Nimbus Python systems.",
                "onsite_availability": "Yes, comfortable with listed schedule",
            },
            "accepted_legal_keys": ["legal_accuracy_cert"],
            "approve": True,
        },
    )
    sub_n = client.post(f"/api/v1/applications/{app_n_id}/submit")
    assert sub_n.status_code == 200
    assert sub_n.json()["status"] == "Submitted"

    # Now mutate tailored resume to v2 AFTER submission -> exact resume download MUST still serve v1!
    cust_v1_data["professional_summary"] = "LATER EDITED V2 SUMMARY SHOULD NOT REPLACE V1 SUBMISSION"
    edit_v2 = client.put(
        f"/api/v1/customized-resumes/{cust_resume_id}",
        json={
            "structured_data": cust_v1_data,
            "section_order": ["professional_summary", "skills", "work_experience"],
            "template_name": "ats_classic",
            "change_note": "Later v2 edit",
        },
    )
    assert edit_v2.status_code == 200
    assert edit_v2.json()["active_version"]["version_number"] == 2

    exact_pdf = client.get(f"/api/v1/applications/{app_n_id}/resume/download?format=pdf")
    assert exact_pdf.status_code == 200
    assert "v1.pdf" in exact_pdf.headers["content-disposition"]
    pdf_doc = pymupdf.open(stream=exact_pdf.content, filetype="pdf")
    pdf_text = "\n".join(p.get_text() for p in pdf_doc)
    pdf_doc.close()
    assert "LATER EDITED V2 SUMMARY" not in pdf_text

    exact_docx = client.get(f"/api/v1/applications/{app_n_id}/resume/download?format=docx")
    assert exact_docx.status_code == 200
    word_doc = docx.Document(BytesIO(exact_docx.content))
    docx_text = "\n".join(p.text for p in word_doc.paragraphs)
    assert "LATER EDITED V2 SUMMARY" not in docx_text

    # Prepare Lumina application (stays Awaiting Approval)
    prep_l = client.post(
        "/api/v1/applications/prepare",
        json={"job_id": str(job_lumina.id), "test_mode": False},
    )
    assert prep_l.status_code == 200
    app_l_id = prep_l.json()["id"]

    # Manual status transition on Nimbus: Submitted -> Under Review -> Interview Scheduled
    st1 = client.patch(
        f"/api/v1/applications/{app_n_id}/status",
        json={"status": "Under Review", "note": "Recruiter viewed resume"},
    )
    assert st1.status_code == 200
    assert st1.json()["status"] == "Under Review"

    st2 = client.patch(
        f"/api/v1/applications/{app_n_id}/status",
        json={"status": "Interview Scheduled", "note": "Technical screen Tuesday 10am"},
    )
    assert st2.status_code == 200
    assert st2.json()["status"] == "Interview Scheduled"

    # Update persistent notes
    notes_res = client.patch(
        f"/api/v1/applications/{app_n_id}/notes",
        json={"notes": "Spoke with Jane Doe (Staff Engineer); prepare PostgreSQL questions."},
    )
    assert notes_res.status_code == 200
    assert "Jane Doe" in notes_res.json()["notes"]

    # Search & filter endpoints
    assert len(client.get("/api/v1/applications?company=Nimbus").json()) == 1
    assert len(client.get("/api/v1/applications?status=Interview%20Scheduled").json()) == 1
    assert len(client.get("/api/v1/applications?status=Awaiting%20Approval").json()) == 1
    assert len(client.get("/api/v1/applications?q=Jane%20Doe").json()) == 1

    today_iso = datetime.now(timezone.utc).date().isoformat()
    assert (
        len(client.get(f"/api/v1/applications?date_from={today_iso}&date_to={today_iso}").json())
        == 2
    )
    assert len(client.get("/api/v1/applications?date_from=2099-01-01").json()) == 0

    # Verify chronological ApplicationActivityLogs
    logs_res = client.get(f"/api/v1/applications/{app_n_id}/activity")
    assert logs_res.status_code == 200
    events = [entry["event_type"] for entry in logs_res.json()]
    assert "prepared" in events
    assert "approved" in events
    assert "submitted" in events
    assert "status_changed" in events
    assert "note_updated" in events

    # Live database stats accuracy (zero hardcoded values)
    stats = client.get("/api/v1/applications/stats").json()
    assert stats["discovered_jobs_count"] == 2
    assert stats["has_master_resume"] is True
    assert stats["master_resume_versions_count"] == 2
    assert stats["match_analyses_count"] == 1
    assert stats["customized_resumes_count"] == 1
    assert stats["cover_letters_count"] == 1
    assert stats["total_applications_count"] == 2
    assert stats["interview_scheduled_count"] == 1
    assert stats["awaiting_approval_count"] == 1
    assert stats["status_breakdown"]["Interview Scheduled"] == 1
    assert stats["status_breakdown"]["Awaiting Approval"] == 1

    # Duplicate prevention holds when status is Interview Scheduled
    dup_check = client.post(
        "/api/v1/applications/prepare",
        json={"job_id": str(job_nimbus.id), "test_mode": True, "mock_scenario": "standard"},
    )
    assert dup_check.status_code == 409

    # Cross-user isolation
    client.post(
        "/api/v1/auth/register",
        json={"full_name": "Other User", "email": "other@example.com", "password": "Password123"},
    )
    assert client.get("/api/v1/applications/stats").json()["total_applications_count"] == 0
    assert (
        client.patch(
            f"/api/v1/applications/{app_l_id}/status",
            json={"status": "Withdrawn"},
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/applications/{app_n_id}/activity").status_code == 404
    assert client.get(f"/api/v1/applications/{app_n_id}/resume/download").status_code == 404
