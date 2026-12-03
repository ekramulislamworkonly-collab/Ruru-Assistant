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
    ProjectItem,
    StructuredResumeData,
)
from app.services.cover_letter.engine import enforce_cover_letter_safety


def _build_master_pdf_bytes() -> bytes:
    lines = [
        "Elena Rostova",
        "San Francisco, CA | elena@example.com | +1 (415) 555-0142",
        "https://linkedin.com/in/elenarostova | https://github.com/elenarostova",
        "",
        "Professional Summary",
        "Backend engineer experienced in Python, FastAPI, PostgreSQL, and Docker.",
        "",
        "Technical Skills",
        "Python, FastAPI, PostgreSQL, Redis, Docker",
        "",
        "Work Experience",
        "Software Engineer | CloudScale Labs | Jan 2023 - Present",
        "- Built asynchronous FastAPI ingestion pipelines.",
        "",
        "Projects",
        "Ruru API Engine | Python, FastAPI, PostgreSQL, Docker",
        "- Built distributed job ingestion API with PostgreSQL indexing.",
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
def cover_letter_env(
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


def test_enforce_cover_letter_safety_prevents_false_company_employment_claims() -> None:
    master = StructuredResumeData(
        personal_information=PersonalInformation(full_name="Elena Rostova"),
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

    _, _, safe_paragraphs, _, _, notes = enforce_cover_letter_safety(
        master=master,
        company_name="Nimbus Data",
        subject_line="Application for Backend Engineer",
        salutation="Dear Nimbus Data Hiring Team,",
        body_paragraphs=[
            "I am applying for the Backend Engineer role at Nimbus Data. During my time at Nimbus Data, I scaled microservices.",
            "In my role at CloudScale Labs, I built FastAPI pipelines.",
            "As a former Nimbus Data engineer, I know your stack well.",
        ],
        closing="Sincerely,",
        signature="Elena Rostova",
    )

    combined = " ".join(safe_paragraphs)
    assert "During my time at Nimbus Data" not in combined
    assert "former Nimbus Data engineer" not in combined
    assert "CloudScale Labs" in combined
    assert any("Removed unverified claim" in note for note in notes)

    # Verified company in work_experience IS allowed
    _, _, cloudscale_paragraphs, _, _, cs_notes = enforce_cover_letter_safety(
        master=master,
        company_name="CloudScale Labs",
        subject_line="Internal Application",
        salutation="Dear Team,",
        body_paragraphs=["During my time at CloudScale Labs, I delivered FastAPI pipelines."],
        closing="Sincerely,",
        signature="Elena Rostova",
    )
    assert len(cloudscale_paragraphs) == 1
    assert any("Verified prior experience" in note for note in cs_notes)


def test_cover_letter_generation_tones_editing_regeneration_pdf_docx_and_isolation(
    cover_letter_env: tuple[TestClient, Session],
) -> None:
    client, session = cover_letter_env

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Elena Rostova",
            "email": "elena@example.com",
            "password": "Password123",
        },
    )
    assert reg.status_code == 201

    # Enrich candidate profile
    prof_res = client.patch(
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
    assert prof_res.status_code == 200

    # Upload & verify master resume
    pdf_bytes = _build_master_pdf_bytes()
    up_res = client.post(
        "/api/v1/master-resume/upload",
        files={"file": ("elena_master.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_res.status_code == 201

    structured = StructuredResumeData(
        personal_information=PersonalInformation(
            full_name="Elena Rostova",
            email="elena@example.com",
            location="San Francisco, CA",
        ),
        professional_summary="Backend engineer focused on Python, FastAPI, PostgreSQL, and Docker.",
        programming_languages=["Python", "SQL"],
        frameworks=["FastAPI"],
        technical_skills=["PostgreSQL", "Redis", "Docker"],
        work_experience=[
            ExperienceItem(
                id="exp-1",
                company="CloudScale Labs",
                title="Software Engineer",
                start_date="Jan 2023",
                is_current=True,
                description="Built asynchronous FastAPI ingestion pipelines.",
                highlights=["Cut ingestion API latency by 40% with PostgreSQL indexing."],
            )
        ],
        projects=[
            ProjectItem(
                id="proj-1",
                name="Ruru API Engine",
                tech_stack=["Python", "FastAPI", "PostgreSQL", "Docker"],
                description="Distributed job ingestion API.",
                highlights=["Indexed 50k records using PostgreSQL and Redis workers."],
            )
        ],
    )
    save_master = client.put(
        "/api/v1/master-resume",
        json={
            "structured_data": structured.model_dump(mode="json"),
            "verification_flags": [],
            "change_note": "Verified profile & resume",
        },
    )
    assert save_master.status_code == 200
    master_version_id = save_master.json()["active_version"]["id"]

    user = session.scalar(select(User).where(User.email == "elena@example.com"))
    assert user is not None

    now = datetime.now(timezone.utc)
    job = Job(
        user_id=user.id,
        title="Senior Backend Python Engineer",
        company_name="Nimbus Data",
        description="Seeking an engineer skilled in Python, FastAPI, PostgreSQL, and Docker.",
        required_skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
        employment_type="Full-time",
        location="San Francisco, CA",
        application_url="https://nimbus.example.com/jobs/backend-python",
        normalized_url="https://nimbus.example.com/jobs/backend-python",
        primary_source_name="Nimbus Careers",
        canonical_fingerprint="fp-nimbus-backend",
        discovered_at=now,
        last_seen_at=now,
    )
    session.add(job)
    session.commit()
    session.refresh(job)

    # 1. Generate cover letter in technical tone
    gen_res = client.post(
        "/api/v1/cover-letters/generate",
        json={
            "job_id": str(job.id),
            "tone": "technical",
            "instructions": "Emphasize PostgreSQL query latency reduction",
        },
    )
    assert gen_res.status_code == 200
    payload = gen_res.json()
    assert payload["has_cover_letter"] is True
    assert payload["master_resume_version_id"] == master_version_id
    assert payload["candidate"]["portfolio_url"] == "https://elenarostova.dev"

    v1 = payload["active_version"]
    assert v1["version_number"] == 1
    assert v1["tone"] == "technical"
    assert "Ruru API Engine" in v1["highlighted_projects"]
    assert "Software Engineer at CloudScale Labs" in v1["highlighted_experience"]
    v1_body = " ".join(v1["body_paragraphs"])
    assert "CloudScale Labs" in v1_body
    assert "worked at Nimbus Data" not in v1_body.lower()

    # 2. Download real PDF & DOCX versions
    pdf_dl = client.get(f"/api/v1/cover-letters/versions/{v1['id']}/download?format=pdf")
    assert pdf_dl.status_code == 200
    assert pdf_dl.headers["content-type"] == "application/pdf"
    pdf_doc = pymupdf.open(stream=pdf_dl.content, filetype="pdf")
    assert pdf_doc.page_count >= 1
    pdf_text = "\n".join(page.get_text() for page in pdf_doc)
    pdf_doc.close()
    assert "Elena Rostova" in pdf_text
    assert "Nimbus Data" in pdf_text
    assert "https://elenarostova.dev" in pdf_text

    docx_dl = client.get(f"/api/v1/cover-letters/versions/{v1['id']}/download?format=docx")
    assert docx_dl.status_code == 200
    assert (
        docx_dl.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    word_doc = docx.Document(BytesIO(docx_dl.content))
    assert len(word_doc.tables) == 0
    docx_text = "\n".join(p.text for p in word_doc.paragraphs)
    assert "Elena Rostova" in docx_text
    assert "Nimbus Data" in docx_text

    # 3. Manual edit -> v2 (ensures safety filter removes false claim if entered)
    cover_letter_id = payload["cover_letter_id"]
    edit_res = client.put(
        f"/api/v1/cover-letters/{cover_letter_id}",
        json={
            "tone": "enthusiastic",
            "subject_line": "Excited for Backend Role at Nimbus Data",
            "salutation": "Dear Nimbus Data Engineering Team,",
            "body_paragraphs": [
                "I previously worked at Nimbus Data on legacy queues. Excited to bring FastAPI and PostgreSQL skills from CloudScale Labs.",
                "Thank you for your consideration.",
            ],
            "closing": "Warm regards,",
            "signature": "Elena Rostova",
            "change_note": "Refined opening",
        },
    )
    assert edit_res.status_code == 200
    v2 = edit_res.json()["active_version"]
    assert v2["version_number"] == 2
    assert v2["source_type"] == "manual_edit"
    assert "previously worked at Nimbus Data" not in " ".join(v2["body_paragraphs"])
    assert "CloudScale Labs" in " ".join(v2["body_paragraphs"])

    # 4. Regenerate with concise tone -> v3
    regen_res = client.post(
        f"/api/v1/cover-letters/{cover_letter_id}/regenerate",
        json={"tone": "concise"},
    )
    assert regen_res.status_code == 200
    v3 = regen_res.json()["active_version"]
    assert v3["version_number"] == 3
    assert v3["tone"] == "concise"
    assert v3["source_type"] == "ai_regenerated"
    assert v3["subject_line"] != v1["subject_line"]

    # 5. Restore v1 & check list
    restore_res = client.post(
        f"/api/v1/cover-letters/{cover_letter_id}/versions/{v1['id']}/restore"
    )
    assert restore_res.status_code == 200
    assert restore_res.json()["active_version"]["version_number"] == 1

    list_res = client.get("/api/v1/cover-letters")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    # 6. Cross-user isolation
    client.post(
        "/api/v1/auth/register",
        json={"full_name": "Other User", "email": "other@example.com", "password": "Password123"},
    )
    assert client.get("/api/v1/cover-letters").json() == []
    assert client.get(f"/api/v1/cover-letters/by-job/{job.id}").status_code == 404
    assert (
        client.get(f"/api/v1/cover-letters/versions/{v1['id']}/download?format=pdf").status_code
        == 404
    )
