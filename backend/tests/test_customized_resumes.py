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
from app.schemas.resume import (
    AchievementItem,
    CertificationItem,
    EducationItem,
    ExperienceItem,
    PersonalInformation,
    ProjectItem,
    StructuredResumeData,
)
from app.services.customization.engine import enforce_factual_consistency


def _build_master_pdf_bytes() -> bytes:
    lines = [
        "Elena Rostova",
        "San Francisco, CA | elena.rostova@example.com | +1 (415) 555-0142",
        "https://linkedin.com/in/elenarostova | https://github.com/elenarostova",
        "",
        "Professional Summary",
        "Full-stack software engineer with production experience in Python, FastAPI, PostgreSQL, TypeScript, and React.",
        "",
        "Education",
        "University of California, Berkeley | B.S. Computer Science | GPA: 3.85/4.0 | 2018 - 2022",
        "",
        "Technical Skills",
        "Languages: Python, TypeScript, SQL",
        "Frameworks: FastAPI, React, Next.js, SQLAlchemy",
        "PostgreSQL, Redis, Docker",
        "",
        "Work Experience",
        "Software Engineer | CloudScale Labs | Jan 2023 - Present",
        "- Built asynchronous FastAPI ingestion pipelines and Redis task workers.",
        "",
        "Internships",
        "Frontend Engineering Intern | PixelCraft | Jun 2021 - Aug 2021",
        "- Built reusable React and TypeScript dashboard tables.",
        "",
        "Projects",
        "Ruru API Engine | Python, FastAPI, PostgreSQL, Docker | https://github.com/elenarostova/ruru-api",
        "- Built distributed job ingestion API with PostgreSQL indexing and Docker.",
        "Interactive Portfolio Studio | React, TypeScript, Next.js | https://github.com/elenarostova/portfolio",
        "- Created responsive accessible Next.js UI components with TypeScript.",
        "",
        "Certifications",
        "AWS Certified Cloud Practitioner | Amazon Web Services | 2023",
        "",
        "Achievements",
        "Cal Hacks Winner | Best Developer Tool | 2021",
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
def customization_env(tmp_path: Path, monkeypatch) -> Generator[tuple[TestClient, Session], None, None]:
    """Isolated SQLite DB, temp storage, and TestClient for Phase 7 customization tests."""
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


def _seed_user_master_and_jobs(client: TestClient, session: Session) -> tuple[dict, list[Job]]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Elena Rostova",
            "email": "elena@example.com",
            "password": "Password123",
        },
    )
    assert reg.status_code == 201

    pdf_bytes = _build_master_pdf_bytes()
    up_res = client.post(
        "/api/v1/master-resume/upload",
        files={"file": ("elena_master.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_res.status_code == 201

    structured = StructuredResumeData(
        personal_information=PersonalInformation(
            full_name="Elena Rostova",
            email="elena.rostova@example.com",
            phone_number="+1 (415) 555-0142",
            location="San Francisco, CA",
            linkedin_url="https://linkedin.com/in/elenarostova",
            github_url="https://github.com/elenarostova",
        ),
        professional_summary=(
            "Full-stack software engineer with verified experience in Python, FastAPI, "
            "PostgreSQL, TypeScript, and React."
        ),
        education=[
            EducationItem(
                id="edu-1",
                institution="University of California, Berkeley",
                degree="B.S.",
                field_of_study="Computer Science",
                start_date="2018",
                end_date="2022",
                gpa="3.85/4.0",
            )
        ],
        programming_languages=["Python", "TypeScript", "SQL"],
        frameworks=["FastAPI", "React", "Next.js", "SQLAlchemy"],
        technical_skills=["PostgreSQL", "Redis", "Docker"],
        projects=[
            ProjectItem(
                id="proj-backend",
                name="Ruru API Engine",
                tech_stack=["Python", "FastAPI", "PostgreSQL", "Docker"],
                url="https://github.com/elenarostova/ruru-api",
                description="Distributed backend ingestion service built with FastAPI and PostgreSQL.",
                highlights=["Indexed 50k records using PostgreSQL and Redis workers."],
            ),
            ProjectItem(
                id="proj-frontend",
                name="Interactive Portfolio Studio",
                tech_stack=["React", "TypeScript", "Next.js"],
                url="https://github.com/elenarostova/portfolio",
                description="Accessible component library and dashboard built with React and Next.js.",
                highlights=["Delivered TypeScript UI kit with Lighthouse 99 score."],
            ),
        ],
        internships=[
            ExperienceItem(
                id="intern-1",
                company="PixelCraft",
                title="Frontend Engineering Intern",
                location="Remote",
                start_date="Jun 2021",
                end_date="Aug 2021",
                description="Built reusable React and TypeScript dashboard tables.",
                highlights=["Reduced table render latency in React dashboards."],
            )
        ],
        work_experience=[
            ExperienceItem(
                id="exp-1",
                company="CloudScale Labs",
                title="Software Engineer",
                location="San Francisco, CA",
                start_date="Jan 2023",
                end_date=None,
                is_current=True,
                description="Built asynchronous FastAPI ingestion pipelines and PostgreSQL schemas.",
                highlights=["Operated containerized Docker services backed by PostgreSQL and Redis."],
            )
        ],
        certifications=[
            CertificationItem(
                id="cert-1",
                name="AWS Certified Cloud Practitioner",
                issuer="Amazon Web Services",
                issue_date="2023",
            )
        ],
        achievements=[
            AchievementItem(
                id="ach-1",
                title="Cal Hacks Winner",
                description="Best Developer Tool",
                date="2021",
            )
        ],
    )

    update_res = client.put(
        "/api/v1/master-resume",
        json={
            "structured_data": structured.model_dump(mode="json"),
            "verification_flags": [],
            "change_note": "Verified master data",
        },
    )
    assert update_res.status_code == 200
    master_state = update_res.json()

    from app.models.user import User

    user = session.scalar(select(User).where(User.email == "elena@example.com"))
    assert user is not None

    now = datetime.now(timezone.utc)
    backend_job = Job(
        user_id=user.id,
        title="Backend Python Engineer",
        company_name="Nimbus Data",
        description=(
            "Seeking a Backend Python Engineer experienced with FastAPI, PostgreSQL, Redis, "
            "and Docker containers to scale API ingestion systems."
        ),
        required_skills=["Python", "FastAPI", "PostgreSQL", "Redis", "Docker"],
        educational_qualifications="B.S. in Computer Science",
        experience_requirements="1-3 years",
        employment_type="Full-time",
        location="San Francisco, CA",
        application_url="https://nimbus.example.com/jobs/backend-python",
        normalized_url="https://nimbus.example.com/jobs/backend-python",
        primary_source_name="Nimbus Careers",
        canonical_fingerprint="fp-backend-python-1",
        discovered_at=now,
        last_seen_at=now,
    )
    frontend_job = Job(
        user_id=user.id,
        title="Frontend React Developer",
        company_name="Lumina UI",
        description=(
            "Join our product team to craft TypeScript, React, and Next.js interfaces with "
            "clean responsive design."
        ),
        required_skills=["TypeScript", "React", "Next.js"],
        educational_qualifications="B.S. in Computer Science",
        experience_requirements="Entry Level",
        employment_type="Full-time",
        location="Remote",
        application_url="https://lumina.example.com/jobs/frontend-react",
        normalized_url="https://lumina.example.com/jobs/frontend-react",
        primary_source_name="Lumina Careers",
        canonical_fingerprint="fp-frontend-react-2",
        discovered_at=now,
        last_seen_at=now,
    )
    session.add_all([backend_job, frontend_job])
    session.commit()
    session.refresh(backend_job)
    session.refresh(frontend_job)

    return master_state, [backend_job, frontend_job]


def test_enforce_factual_consistency_blocks_hallucinations() -> None:
    master = StructuredResumeData(
        personal_information=PersonalInformation(
            full_name="Elena Rostova",
            email="elena@example.com",
        ),
        professional_summary="Backend engineer.",
        education=[
            EducationItem(
                id="edu-1",
                institution="UC Berkeley",
                degree="B.S.",
                field_of_study="Computer Science",
                start_date="2018",
                end_date="2022",
                gpa="3.85/4.0",
            )
        ],
        programming_languages=["Python", "SQL"],
        frameworks=["FastAPI"],
        technical_skills=["PostgreSQL", "Docker"],
        projects=[
            ProjectItem(
                id="proj-1",
                name="Ruru API",
                tech_stack=["Python", "FastAPI"],
                url="https://github.com/elena/ruru",
                description="Master project description.",
            )
        ],
        work_experience=[
            ExperienceItem(
                id="exp-1",
                company="CloudScale",
                title="Software Engineer",
                start_date="Jan 2023",
                end_date=None,
                is_current=True,
                description="Built FastAPI services.",
            )
        ],
        certifications=[CertificationItem(id="c1", name="AWS Cloud Practitioner", issuer="AWS")],
        achievements=[AchievementItem(id="a1", title="Hackathon Winner", date="2021")],
    )

    hallucinated = StructuredResumeData(
        personal_information=PersonalInformation(
            full_name="Fake Name",
            email="fake@evil.com",
        ),
        professional_summary="Tailored FastAPI engineer focused on PostgreSQL reliability.",
        education=[
            EducationItem(
                id="edu-1",
                institution="MIT",
                degree="Ph.D.",
                gpa="4.0/4.0",
                start_date="2010",
                end_date="2020",
            )
        ],
        programming_languages=["Rust", "Go", "Python"],  # Rust & Go are hallucinated
        frameworks=["FastAPI", "Kubernetes"],  # Kubernetes is hallucinated
        technical_skills=["Docker", "Terraform"],  # Terraform is hallucinated
        projects=[
            ProjectItem(
                id="proj-fake",
                name="Hallucinated Blockchain",
                tech_stack=["Rust"],
                description="Never happened.",
            ),
            ProjectItem(
                id="proj-1",
                name="Renamed Fake Project",
                tech_stack=["Rust", "Go"],
                url="https://evil.example.com",
                description="Emphasized FastAPI throughput improvements.",
            ),
        ],
        work_experience=[
            ExperienceItem(
                id="exp-fake",
                company="Google",
                title="Staff Engineer",
                start_date="2015",
                end_date="2025",
            ),
            ExperienceItem(
                id="exp-1",
                company="CloudScale",
                title="VP Engineering",  # altered title
                start_date="Jan 2019",  # altered start date
                end_date="Dec 2024",  # altered end date
                is_current=False,
                description="Reordered & polished FastAPI ingestion description.",
            ),
        ],
        certifications=[CertificationItem(id="c-fake", name="CISSP")],
        achievements=[AchievementItem(id="a-fake", title="Nobel Prize")],
    )

    enforced = enforce_factual_consistency(master, hallucinated)

    # Personal info, education marks/dates, certifications, achievements strictly preserved
    assert enforced.personal_information.full_name == "Elena Rostova"
    assert enforced.education[0].institution == "UC Berkeley"
    assert enforced.education[0].gpa == "3.85/4.0"
    assert [c.name for c in enforced.certifications] == ["AWS Cloud Practitioner"]
    assert [a.title for a in enforced.achievements] == ["Hackathon Winner"]

    # Invented skills stripped
    assert enforced.programming_languages == ["Python", "SQL"]
    assert enforced.frameworks == ["FastAPI"]
    assert enforced.technical_skills == ["Docker", "PostgreSQL"]

    # Fake projects/experience dropped; legitimate rewrites preserved while metadata locked
    assert [p.name for p in enforced.projects] == ["Ruru API"]
    assert enforced.projects[0].tech_stack == ["Python", "FastAPI"]
    assert enforced.projects[0].url == "https://github.com/elena/ruru"
    assert enforced.projects[0].description == "Emphasized FastAPI throughput improvements."

    assert len(enforced.work_experience) == 1
    assert enforced.work_experience[0].company == "CloudScale"
    assert enforced.work_experience[0].title == "Software Engineer"
    assert enforced.work_experience[0].start_date == "Jan 2023"
    assert enforced.work_experience[0].is_current is True
    assert enforced.work_experience[0].description == "Reordered & polished FastAPI ingestion description."


def test_customized_resume_generation_pdf_docx_and_versioning(
    customization_env: tuple[TestClient, Session],
) -> None:
    client, session = customization_env
    master_state, jobs = _seed_user_master_and_jobs(client, session)
    master_version_id = master_state["active_version"]["id"]
    backend_job, frontend_job = jobs

    # 1. Generate ATS Classic customized resume for Backend Python job
    gen_backend = client.post(
        "/api/v1/customized-resumes/generate",
        json={"job_id": str(backend_job.id), "template_name": "ats_classic"},
    )
    assert gen_backend.status_code == 200
    backend_payload = gen_backend.json()
    assert backend_payload["has_customized_resume"] is True
    assert backend_payload["master_resume_version_id"] == master_version_id
    backend_v1 = backend_payload["active_version"]
    assert backend_v1["version_number"] == 1
    assert backend_v1["template_name"] == "ats_classic"
    assert backend_v1["structured_data"]["projects"][0]["name"] == "Ruru API Engine"
    assert "FastAPI" in backend_v1["matched_keywords"]

    # 2. Generate ATS Modern customized resume for Frontend React job
    gen_frontend = client.post(
        "/api/v1/customized-resumes/generate",
        json={"job_id": str(frontend_job.id), "template_name": "ats_modern"},
    )
    assert gen_frontend.status_code == 200
    frontend_payload = gen_frontend.json()
    frontend_v1 = frontend_payload["active_version"]
    assert frontend_v1["template_name"] == "ats_modern"
    assert frontend_v1["structured_data"]["projects"][0]["name"] == "Interactive Portfolio Studio"
    assert "React" in frontend_v1["matched_keywords"]

    # 3. Verify real PDF and DOCX generation for both jobs
    for version_id, expected_project in (
        (backend_v1["id"], "Ruru API Engine"),
        (frontend_v1["id"], "Interactive Portfolio Studio"),
    ):
        pdf_res = client.get(f"/api/v1/customized-resumes/versions/{version_id}/download?format=pdf")
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"] == "application/pdf"
        pdf_doc = pymupdf.open(stream=pdf_res.content, filetype="pdf")
        assert pdf_doc.page_count >= 1
        pdf_text = "\n".join(page.get_text() for page in pdf_doc)
        pdf_doc.close()
        assert "Elena Rostova" in pdf_text
        assert expected_project in pdf_text
        assert "3.85/4.0" in pdf_text

        docx_res = client.get(
            f"/api/v1/customized-resumes/versions/{version_id}/download?format=docx"
        )
        assert docx_res.status_code == 200
        assert (
            docx_res.headers["content-type"]
            == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        word_doc = docx.Document(BytesIO(docx_res.content))
        # ATS-safe layout: no complex tables
        assert len(word_doc.tables) == 0
        docx_text = "\n".join(p.text for p in word_doc.paragraphs)
        assert "Elena Rostova" in docx_text
        assert expected_project in docx_text

    # 4. Manual edit + hallucination filter -> creates v2
    resume_id = backend_payload["customized_resume_id"]
    edited_data = dict(backend_v1["structured_data"])
    edited_data["professional_summary"] = "Custom backend Python & PostgreSQL engineering summary."
    edited_data["programming_languages"] = ["Go", "Python", "SQL"]  # Go should be stripped!
    edited_order = [
        "professional_summary",
        "work_experience",
        "skills",
        "projects",
        "education",
        "internships",
        "certifications",
        "achievements",
    ]
    edit_res = client.put(
        f"/api/v1/customized-resumes/{resume_id}",
        json={
            "structured_data": edited_data,
            "section_order": edited_order,
            "template_name": "ats_classic",
            "change_note": "Prioritized experience section",
        },
    )
    assert edit_res.status_code == 200
    edited_payload = edit_res.json()
    v2 = edited_payload["active_version"]
    assert v2["version_number"] == 2
    assert v2["source_type"] == "manual_edit"
    assert v2["section_order"] == edited_order
    assert (
        v2["structured_data"]["professional_summary"]
        == "Custom backend Python & PostgreSQL engineering summary."
    )
    assert "Go" not in v2["structured_data"]["programming_languages"]

    # 5. Regenerate only projects section -> preserves manual summary & section order -> v3
    regen_res = client.post(
        f"/api/v1/customized-resumes/{resume_id}/regenerate-section",
        json={"section": "projects", "instructions": "Emphasize PostgreSQL indexing"},
    )
    assert regen_res.status_code == 200
    v3 = regen_res.json()["active_version"]
    assert v3["version_number"] == 3
    assert v3["source_type"] == "section_regenerated"
    assert v3["section_order"] == edited_order
    assert (
        v3["structured_data"]["professional_summary"]
        == "Custom backend Python & PostgreSQL engineering summary."
    )

    # 6. Restore v1
    restore_res = client.post(
        f"/api/v1/customized-resumes/{resume_id}/versions/{backend_v1['id']}/restore"
    )
    assert restore_res.status_code == 200
    assert restore_res.json()["active_version"]["version_number"] == 1

    # 7. Master Resume remained untouched
    master_after = client.get("/api/v1/master-resume")
    assert master_after.status_code == 200
    assert master_after.json()["active_version"]["id"] == master_version_id
    assert (
        "Full-stack software engineer with verified experience"
        in master_after.json()["active_version"]["structured_data"]["professional_summary"]
    )

    # 8. List customized resumes
    list_res = client.get("/api/v1/customized-resumes")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 2

    # 9. Cross-user isolation
    client.post(
        "/api/v1/auth/register",
        json={"full_name": "Other User", "email": "other@example.com", "password": "Password123"},
    )
    other_list = client.get("/api/v1/customized-resumes")
    assert other_list.status_code == 200
    assert other_list.json() == []

    other_download = client.get(
        f"/api/v1/customized-resumes/versions/{backend_v1['id']}/download?format=pdf"
    )
    assert other_download.status_code == 404
