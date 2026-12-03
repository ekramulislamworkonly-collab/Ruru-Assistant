from collections.abc import Generator
import hashlib
from io import BytesIO
from pathlib import Path

import docx
import pymupdf
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.db.session import get_db
from app.main import app
from app.models import Base
from app.schemas.resume import StructuredResumeData
from app.services.resume_ai_parser import _sanitize_ai_payload, parse_resume_to_structured_json
from app.services.resume_extractor import process_and_extract_resume


def build_real_pdf_bytes(lines: list[str]) -> bytes:
    """Create a genuine multi-line PDF document in memory using PyMuPDF."""
    doc = pymupdf.open()
    page = doc.new_page()
    y = 50
    for line in lines:
        page.insert_text((50, y), line, fontsize=10)
        y += 14
        if y > 780:
            page = doc.new_page()
            y = 50
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def build_real_docx_bytes(lines: list[str], table_rows: list[list[str]] | None = None) -> bytes:
    """Create a genuine DOCX document in memory using python-docx."""
    document = docx.Document()
    for line in lines:
        document.add_paragraph(line)
    if table_rows:
        table = document.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r_idx, row in enumerate(table_rows):
            for c_idx, cell_val in enumerate(row):
                table.cell(r_idx, c_idx).text = cell_val
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


SAMPLE_RESUME_LINES = [
    "Elena Rostova",
    "San Francisco, CA | elena.rostova@example.com | +1 (415) 555-0142",
    "https://linkedin.com/in/elenarostova | https://github.com/elenarostova | https://elenarostova.dev",
    "",
    "Professional Summary",
    "Backend and full-stack software engineer focused on reliable distributed APIs and developer tooling.",
    "",
    "Education",
    "University of California, Berkeley | B.S. Computer Science | 2018 - 2022",
    "GPA: 3.9/4.0",
    "",
    "Technical Skills",
    "Languages: Python, TypeScript, SQL",
    "Frameworks: FastAPI, React, Next.js, SQLAlchemy",
    "PostgreSQL, Redis, Docker",
    "",
    "Work Experience",
    "Software Engineer | CloudScale Labs | Jan 2023 - Present",
    "- Built asynchronous FastAPI ingestion pipelines handling 50k requests/day.",
    "- Reduced PostgreSQL query latency by 40% via indexing and query optimization.",
    "",
    "Internships",
    "Software Engineering Intern | ByteCraft | Jun 2021 - Aug 2021",
    "- Implemented automated PDF text extraction tools in Python.",
    "",
    "Projects",
    "Ruru Resume Engine | Python, FastAPI, PostgreSQL | https://github.com/elenarostova/ruru",
    "- Designed structured document extraction pipeline with zero fabrication.",
    "",
    "Certifications",
    "AWS Certified Developer - Associate | Amazon Web Services | 2023",
    "",
    "Achievements",
    "Dean's Honors List (2020 - 2022)",
]


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch) -> Generator[TestClient, None, None]:
    """Provide an isolated SQLite DB, temp file storage, and TestClient."""
    storage_dir = tmp_path / "resume_storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("RESUME_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("AI_PROVIDER", "local")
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
            yield client
    finally:
        app.dependency_overrides.clear()
        session.close()
        Base.metadata.drop_all(bind=engine)
        get_settings.cache_clear()


def test_real_pdf_and_docx_extraction_and_structuring(monkeypatch) -> None:
    monkeypatch.setenv("AI_PROVIDER", "local")
    get_settings.cache_clear()

    pdf_bytes = build_real_pdf_bytes(SAMPLE_RESUME_LINES)
    pdf_extracted = process_and_extract_resume("elena_resume.pdf", pdf_bytes)
    assert pdf_extracted.file_format == "pdf"
    assert "Elena Rostova" in pdf_extracted.extracted_text
    assert "CloudScale Labs" in pdf_extracted.extracted_text

    parsed_pdf = parse_resume_to_structured_json(pdf_extracted.extracted_text)
    data = parsed_pdf.structured_data
    assert data.personal_information.full_name == "Elena Rostova"
    assert data.personal_information.email == "elena.rostova@example.com"
    assert data.personal_information.linkedin_url == "https://linkedin.com/in/elenarostova"
    assert data.personal_information.github_url == "https://github.com/elenarostova"
    assert data.personal_information.portfolio_url == "https://elenarostova.dev"
    assert data.professional_summary is not None
    assert "Python" in data.programming_languages
    assert "FastAPI" in data.frameworks
    assert "PostgreSQL" in data.technical_skills
    assert len(data.education) == 1
    assert len(data.work_experience) == 1
    assert len(data.internships) == 1
    assert len(data.projects) == 1
    assert len(data.certifications) == 1
    assert len(data.achievements) == 1

    docx_bytes = build_real_docx_bytes(
        SAMPLE_RESUME_LINES,
        table_rows=[["Additional Tool", "Kubernetes"]],
    )
    docx_extracted = process_and_extract_resume("elena_resume.docx", docx_bytes)
    assert docx_extracted.file_format == "docx"
    assert "Elena Rostova" in docx_extracted.extracted_text
    assert "Kubernetes" in docx_extracted.extracted_text
    get_settings.cache_clear()


def test_anti_hallucination_and_missing_field_flags(monkeypatch) -> None:
    monkeypatch.setenv("AI_PROVIDER", "local")
    get_settings.cache_clear()

    sparse_pdf = build_real_pdf_bytes(["Minimal Candidate", "Skills", "Python"])
    extracted = process_and_extract_resume("minimal.pdf", sparse_pdf)
    parsed = parse_resume_to_structured_json(extracted.extracted_text)

    # Missing fields must remain None/empty — never fabricated
    assert parsed.structured_data.personal_information.email is None
    assert parsed.structured_data.personal_information.phone_number is None
    assert parsed.structured_data.education == []
    assert parsed.structured_data.work_experience == []

    flag_fields = {(f.section, f.field) for f in parsed.verification_flags}
    assert ("personal_information", "email") in flag_fields
    assert ("personal_information", "phone_number") in flag_fields
    assert ("education", None) in flag_fields
    assert ("work_experience", None) in flag_fields

    # Sanitizer must strip any email/URL invented by an LLM that is absent from source text
    sanitized = _sanitize_ai_payload(
        {
            "personal_information": {
                "full_name": "Minimal Candidate",
                "email": "invented@fake.com",
                "linkedin_url": "https://linkedin.com/in/invented",
            }
        },
        extracted.extracted_text,
    )
    assert isinstance(sanitized, StructuredResumeData)
    assert sanitized.personal_information.email is None
    assert sanitized.personal_information.linkedin_url is None
    get_settings.cache_clear()


def test_upload_validation_rejects_invalid_and_oversized_files(
    isolated_env: TestClient,
    monkeypatch,
) -> None:
    isolated_env.post(
        "/api/v1/auth/register",
        json={"full_name": "Test User", "email": "val@example.com", "password": "Password123"},
    )

    bad_ext = isolated_env.post(
        "/api/v1/master-resume/upload",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert bad_ext.status_code == 400
    assert bad_ext.json()["error"]["code"] == "unsupported_file_type"

    spoofed_pdf = isolated_env.post(
        "/api/v1/master-resume/upload",
        files={"file": ("fake.pdf", b"not actually a pdf", "application/pdf")},
    )
    assert spoofed_pdf.status_code == 400
    assert spoofed_pdf.json()["error"]["code"] == "invalid_pdf_signature"

    spoofed_docx = isolated_env.post(
        "/api/v1/master-resume/upload",
        files={"file": ("fake.docx", b"not a zip archive", "application/octet-stream")},
    )
    assert spoofed_docx.status_code == 400
    assert spoofed_docx.json()["error"]["code"] == "invalid_docx_signature"

    monkeypatch.setenv("MAX_RESUME_FILE_SIZE_MB", "1")
    get_settings.cache_clear()
    oversized = isolated_env.post(
        "/api/v1/master-resume/upload",
        files={"file": ("big.pdf", b"%PDF-" + (b"0" * (1024 * 1024 + 50)), "application/pdf")},
    )
    assert oversized.status_code == 413
    assert oversized.json()["error"]["code"] == "file_too_large"


def test_master_resume_lifecycle_versioning_download_and_isolation(
    isolated_env: TestClient,
) -> None:
    # Protected endpoint requires auth
    assert isolated_env.get("/api/v1/master-resume").status_code == 401

    isolated_env.post(
        "/api/v1/auth/register",
        json={"full_name": "Elena Rostova", "email": "elena@example.com", "password": "Password123"},
    )

    # Empty initial state
    initial = isolated_env.get("/api/v1/master-resume")
    assert initial.status_code == 200
    assert initial.json()["has_master_resume"] is False

    # 1. Upload real PDF -> v1
    pdf_bytes = build_real_pdf_bytes(SAMPLE_RESUME_LINES)
    up_pdf = isolated_env.post(
        "/api/v1/master-resume/upload",
        files={"file": ("elena_v1.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_pdf.status_code == 201
    v1_state = up_pdf.json()
    assert v1_state["has_master_resume"] is True
    v1_id = v1_state["active_version"]["id"]
    assert v1_state["active_version"]["version_number"] == 1
    assert v1_state["active_version"]["file_format"] == "pdf"

    # Download v1 original PDF -> exact byte-for-byte match
    dl_v1 = isolated_env.get(f"/api/v1/master-resume/versions/{v1_id}/download")
    assert dl_v1.status_code == 200
    assert hashlib.sha256(dl_v1.content).hexdigest() == hashlib.sha256(pdf_bytes).hexdigest()

    # 2. Edit sections -> creates v2
    edited_data = v1_state["active_version"]["structured_data"]
    edited_data["technical_skills"].append("GraphQL")
    edit_res = isolated_env.put(
        "/api/v1/master-resume",
        json={
            "structured_data": edited_data,
            "verification_flags": [],
            "change_note": "Added GraphQL to skills",
        },
    )
    assert edit_res.status_code == 200
    v2_state = edit_res.json()
    assert v2_state["active_version"]["version_number"] == 2
    assert v2_state["active_version"]["source_type"] == "manual_edit"
    assert "GraphQL" in v2_state["active_version"]["structured_data"]["technical_skills"]

    # 3. Replace with real DOCX -> creates v3
    docx_bytes = build_real_docx_bytes(SAMPLE_RESUME_LINES)
    up_docx = isolated_env.post(
        "/api/v1/master-resume/upload",
        files={
            "file": (
                "elena_v2.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert up_docx.status_code == 201
    v3_state = up_docx.json()
    assert v3_state["active_version"]["version_number"] == 3
    assert v3_state["active_version"]["file_format"] == "docx"
    assert len(v3_state["versions"]) == 3

    dl_v3 = isolated_env.get(
        f"/api/v1/master-resume/versions/{v3_state['active_version']['id']}/download"
    )
    assert dl_v3.status_code == 200
    assert hashlib.sha256(dl_v3.content).hexdigest() == hashlib.sha256(docx_bytes).hexdigest()

    # 4. Restore v1 -> creates v4
    restored = isolated_env.post(f"/api/v1/master-resume/versions/{v1_id}/restore")
    assert restored.status_code == 200
    v4_state = restored.json()
    assert v4_state["active_version"]["version_number"] == 4
    assert v4_state["active_version"]["source_type"] == "restore"
    assert v4_state["active_version"]["file_format"] == "pdf"

    # 5. Cross-user isolation: another user cannot access or download User 1's version
    isolated_env.post("/api/v1/auth/logout")
    isolated_env.post(
        "/api/v1/auth/register",
        json={"full_name": "Other User", "email": "other@example.com", "password": "Password123"},
    )
    other_state = isolated_env.get("/api/v1/master-resume")
    assert other_state.status_code == 200
    assert other_state.json()["has_master_resume"] is False
    assert isolated_env.get(f"/api/v1/master-resume/versions/{v1_id}").status_code == 404
    assert isolated_env.get(f"/api/v1/master-resume/versions/{v1_id}/download").status_code == 404
    assert isolated_env.post(f"/api/v1/master-resume/versions/{v1_id}/restore").status_code == 404
