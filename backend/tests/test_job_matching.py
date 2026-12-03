from collections.abc import Generator
from datetime import datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
import httpx
from openai import AuthenticationError, RateLimitError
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
from app.models.job_match import JobMatchAnalysis


SAMPLE_RESUME_LINES = [
    "Elena Rostova",
    "San Francisco, CA | elena.rostova@example.com | +1 (415) 555-0142",
    "https://linkedin.com/in/elenarostova | https://github.com/elenarostova",
    "",
    "Professional Summary",
    "Backend engineer focused on Python, FastAPI, PostgreSQL, and Docker.",
    "",
    "Education",
    "University of California, Berkeley | B.S. Computer Science | 2018 - 2022",
    "",
    "Technical Skills",
    "Languages: Python, TypeScript, SQL",
    "Frameworks: FastAPI, React, Next.js, SQLAlchemy",
    "PostgreSQL, Redis, Docker",
    "",
    "Work Experience",
    "Software Engineer | CloudScale Labs | Jan 2023 - Present",
    "- Built asynchronous FastAPI ingestion pipelines.",
    "",
    "Projects",
    "Ruru Resume Engine | Python, FastAPI, PostgreSQL, Docker | https://github.com/elenarostova/ruru",
    "- Designed structured document extraction pipeline.",
]


def build_real_pdf_bytes(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 50
    for line in lines:
        page.insert_text((50, y), line, fontsize=10)
        y += 14
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.fixture()
def matching_env(tmp_path: Path, monkeypatch) -> Generator[tuple[TestClient, Session], None, None]:
    """Isolated SQLite DB, temp resume storage, and TestClient for Phase 6 tests."""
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


def _setup_user_resume_and_jobs(client: TestClient, monkeypatch) -> list[dict]:
    client.post(
        "/api/v1/auth/register",
        json={"full_name": "Elena Rostova", "email": "elena@example.com", "password": "Password123"},
    )

    # Upload a real verified PDF resume
    pdf_bytes = build_real_pdf_bytes(SAMPLE_RESUME_LINES)
    up_res = client.post(
        "/api/v1/master-resume/upload",
        files={"file": ("elena.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_res.status_code == 201

    # Add a job source returning 3 realistic diverse job descriptions
    client.post(
        "/api/v1/job-sources",
        json={
            "name": "Real Jobs Board",
            "url": "https://jobs.example.com/api/list",
            "source_type": "job_website",
            "monitoring_interval_minutes": 60,
        },
    )

    real_jobs_payload = {
        "jobs": [
            {
                "id": "j1",
                "title": "Senior Python FastAPI Engineer",
                "company_name": "CloudScale AI",
                "url": "https://cloudscale.example.com/jobs/1",
                "job_type": "full_time",
                "candidate_required_location": "Remote",
                "salary": "$140,000 - $165,000/year",
                "tags": ["Python", "FastAPI", "PostgreSQL", "Docker"],
                "description": (
                    "Seeking a backend engineer with 2+ years of experience building Python and FastAPI "
                    "services backed by PostgreSQL, Redis, and Docker. Bachelor's degree in Computer Science."
                ),
                "publication_date": "2026-12-01T10:00:00Z",
            },
            {
                "id": "j2",
                "title": "Principal Rust & Kubernetes Architect",
                "company_name": "InfraCore",
                "url": "https://infracore.example.com/jobs/2",
                "job_type": "full_time",
                "candidate_required_location": "New York, NY",
                "salary": "$200,000/year",
                "tags": ["Rust", "Kubernetes", "Terraform", "Go"],
                "description": (
                    "Looking for 8+ years of experience designing distributed systems in Rust, Go, "
                    "Kubernetes, and Terraform. Master's degree required."
                ),
                "publication_date": "2026-12-02T10:00:00Z",
            },
            {
                "id": "j3",
                "title": "Software Engineering Intern",
                "company_name": "ExcludedCorp",
                "url": "https://excluded.example.com/jobs/3",
                "job_type": "internship",
                "candidate_required_location": "Remote",
                "tags": ["Python", "React"],
                "description": "Summer internship working on Python and React web dashboards.",
                "publication_date": "2026-12-03T10:00:00Z",
            },
        ]
    }

    monkeypatch.setattr(
        "app.services.sources.job_website.fetch_authorized_url",
        lambda url: httpx.Response(
            200,
            json=real_jobs_payload,
            headers={"content-type": "application/json"},
            request=httpx.Request("GET", url),
        ),
    )
    scan_res = client.post("/api/v1/jobs/scan", json={"mode": "sync"})
    assert scan_res.status_code == 200
    return client.get("/api/v1/jobs").json()["items"]


def test_matching_multiple_real_jobs_duplicate_prevention_and_preferences(
    matching_env: tuple[TestClient, Session],
    monkeypatch,
) -> None:
    client, db = matching_env
    _setup_user_resume_and_jobs(client, monkeypatch)

    # 1. Run matching against verified sample resume
    run1 = client.post("/api/v1/matching/run", json={"force_reanalyze": False})
    assert run1.status_code == 200
    payload1 = run1.json()
    assert payload1["analyzed_count"] == 3
    assert payload1["skipped_existing_count"] == 0
    assert payload1["failed_count"] == 0

    analyses = payload1["analyses"]
    by_title = {item["job"]["title"]: item for item in analyses}

    fastapi_match = by_title["Senior Python FastAPI Engineer"]
    rust_match = by_title["Principal Rust & Kubernetes Architect"]

    # Strong Python/FastAPI match should outscore Principal Rust/Go role
    assert fastapi_match["overall_score"] > rust_match["overall_score"]
    assert set(fastapi_match["analysis"]["technical_skills_match"]["matched_skills"]) >= {
        "Python",
        "FastAPI",
        "PostgreSQL",
        "Docker",
    }
    assert fastapi_match["analysis"]["missing_required_skills"] == []
    assert len(fastapi_match["analysis"]["preferred_skills_possessed"]) > 0
    assert any(
        proj["project_name"] == "Ruru Resume Engine"
        for proj in fastapi_match["analysis"]["relevant_projects"]
    )
    assert fastapi_match["analysis"]["educational_qualification_match"]["status"] == "matched"
    assert len(fastapi_match["analysis"]["score_explanation"]) >= 10

    # Principal Rust role must list missing skills & experience gap concerns
    assert set(rust_match["analysis"]["missing_required_skills"]) == {
        "Rust",
        "Kubernetes",
        "Terraform",
        "Go",
    }
    assert rust_match["analysis"]["experience_match"]["status"] in {"insufficient", "partial"}
    assert len(rust_match["analysis"]["eligibility_concerns"]) > 0

    # 2. Duplicate analysis prevention: second run skips all 3 cached analyses
    run2 = client.post("/api/v1/matching/run", json={"force_reanalyze": False})
    assert run2.status_code == 200
    assert run2.json()["analyzed_count"] == 0
    assert run2.json()["skipped_existing_count"] == 3
    assert len(db.scalars(select(JobMatchAnalysis)).all()) == 3

    # 3. Configurable filtering preferences
    pref_res = client.put(
        "/api/v1/matching/preferences",
        json={
            "preferred_job_titles": ["Engineer"],
            "preferred_industries": [],
            "preferred_locations": ["Remote"],
            "remote_jobs": True,
            "entry_level_positions": True,
            "internship_opportunities": False,
            "minimum_match_score": 60,
            "maximum_experience_years": 5,
            "salary_preferences": "$120,000",
            "excluded_companies": ["ExcludedCorp"],
        },
    )
    assert pref_res.status_code == 200

    filtered = client.get("/api/v1/matching/analyses?apply_preferences=true").json()
    assert len(filtered) == 1
    assert filtered[0]["job"]["title"] == "Senior Python FastAPI Engineer"


def test_openai_controlled_retries_and_anti_inflation_guards(
    matching_env: tuple[TestClient, Session],
    monkeypatch,
) -> None:
    client, db = matching_env
    jobs = _setup_user_resume_and_jobs(client, monkeypatch)
    rust_job = next(j for j in jobs if "Rust" in j["title"])

    # Switch to a sparse resume (no education, no work experience, only Python)
    sparse_pdf = build_real_pdf_bytes(["Sparse Candidate", "Skills", "Python"])
    client.post(
        "/api/v1/master-resume/upload",
        files={"file": ("sparse.pdf", sparse_pdf, "application/pdf")},
    )

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-key")
    monkeypatch.setenv("OPENAI_MAX_RETRIES", "3")
    get_settings.cache_clear()
    monkeypatch.setattr("app.services.matching.engine.time.sleep", lambda _s: None)

    call_counter = {"count": 0}

    # Simulated inflated/hallucinated LLM response that tries to claim Rust & FakeProject & 96% score
    inflated_json = json.dumps(
        {
            "overall_score": 96,
            "technical_skills_match": {
                "matched_skills": ["Rust", "Python"],
                "score": 95,
                "summary": "Matched skills.",
            },
            "educational_qualification_match": {
                "status": "matched",
                "candidate_education": [],
                "required_education": "Master's degree",
                "summary": "Assumed degree.",
            },
            "experience_match": {
                "status": "matched",
                "candidate_experience_summary": "Assumed 8 years.",
                "required_experience": "8+ years",
                "summary": "Matched.",
            },
            "relevant_projects": [
                {
                    "project_name": "InventedHallucinatedProject",
                    "matched_technologies": ["Rust"],
                    "relevance_reason": "Hallucinated.",
                }
            ],
            "missing_required_skills": [],
            "preferred_skills_possessed": ["Go"],
            "eligibility_concerns": [],
            "score_explanation": "LLM returned inflated score that must be clamped by guards.",
        }
    )

    class _FakeCompletions:
        def create(self, **kwargs):
            call_counter["count"] += 1
            if call_counter["count"] <= 2:
                req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
                resp = httpx.Response(429, request=req)
                raise RateLimitError("Rate limited", response=resp, body=None)
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=inflated_json))]
            )

    class _FakeOpenAI:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=_FakeCompletions())

    monkeypatch.setattr("app.services.matching.engine.OpenAI", _FakeOpenAI)

    res = client.post(f"/api/v1/matching/jobs/{rust_job['id']}/analyze?force_reanalyze=true")
    assert res.status_code == 200
    body = res.json()

    assert call_counter["count"] == 3
    assert body["analysis_provider"] == "openai"
    assert body["retry_count"] == 2

    # Anti-inflation & missing-info guards must strip fabricated Rust/Go/project & cap score
    assert "Rust" not in body["analysis"]["technical_skills_match"]["matched_skills"]
    assert "Rust" in body["analysis"]["missing_required_skills"]
    assert "Go" not in body["analysis"]["preferred_skills_possessed"]
    assert body["analysis"]["relevant_projects"] == []
    assert body["analysis"]["experience_match"]["status"] == "missing_or_unverified"
    assert body["analysis"]["educational_qualification_match"]["status"] == "missing_or_unverified"
    assert body["overall_score"] <= 40

    # Non-retryable AuthenticationError must fail fast (1 attempt)
    auth_calls = {"count": 0}

    class _BadAuthCompletions:
        def create(self, **kwargs):
            auth_calls["count"] += 1
            req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
            resp = httpx.Response(401, request=req)
            raise AuthenticationError("Invalid API key", response=resp, body=None)

    class _BadAuthOpenAI:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=_BadAuthCompletions())

    monkeypatch.setattr("app.services.matching.engine.OpenAI", _BadAuthOpenAI)
    fail_run = client.post("/api/v1/matching/run", json={"force_reanalyze": True})
    assert fail_run.status_code == 200
    assert fail_run.json()["failed_count"] == 3
    assert auth_calls["count"] == 3  # 1 attempt per job, zero retries on 401

    # Verify cross-user isolation
    client.post("/api/v1/auth/logout")
    client.post(
        "/api/v1/auth/register",
        json={"full_name": "Other User", "email": "other@example.com", "password": "Password123"},
    )
    assert client.get("/api/v1/matching/analyses").json() == []
    assert client.post(f"/api/v1/matching/jobs/{rust_job['id']}/analyze").status_code == 400
    assert len(db.scalars(select(Job)).all()) == 3
