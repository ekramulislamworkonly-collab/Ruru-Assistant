from collections.abc import Generator
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import app
from app.models import Base
from app.models.job import Job, JobScanLog, JobSourceLink
from app.models.job_source import JobSource
from app.services.discovery.engine import is_source_due
from app.workers import tasks as worker_tasks
from app.workers.celery_app import celery_app


@pytest.fixture()
def discovery_env() -> Generator[tuple[TestClient, Session], None, None]:
    """Provide an isolated SQLite DB, TestClient, and Session for discovery tests."""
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


def _register_and_auth(client: TestClient, email: str, name: str = "Job Hunter") -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": "Password123"},
    )
    assert res.status_code == 201


def test_configurable_scanning_interval_due_check() -> None:
    now = datetime.now(timezone.utc)
    src_new = JobSource(
        name="New",
        url="https://example.com/jobs",
        source_type="rss_feed",
        monitoring_interval_minutes=30,
        is_enabled=True,
        last_tested_at=None,
    )
    assert is_source_due(src_new, now=now) is True

    src_recent = JobSource(
        name="Recent",
        url="https://example.com/jobs",
        source_type="rss_feed",
        monitoring_interval_minutes=60,
        is_enabled=True,
        last_tested_at=now - timedelta(minutes=20),
    )
    assert is_source_due(src_recent, now=now) is False

    src_due = JobSource(
        name="Due",
        url="https://example.com/jobs",
        source_type="rss_feed",
        monitoring_interval_minutes=30,
        is_enabled=True,
        last_tested_at=now - timedelta(minutes=35),
    )
    assert is_source_due(src_due, now=now) is True

    src_disabled = JobSource(
        name="Disabled",
        url="https://example.com/jobs",
        source_type="rss_feed",
        monitoring_interval_minutes=30,
        is_enabled=False,
        last_tested_at=None,
    )
    assert is_source_due(src_disabled, now=now) is False


def test_extraction_deduplication_and_consolidation_across_sources(
    discovery_env: tuple[TestClient, Session],
    monkeypatch,
) -> None:
    client, db = discovery_env
    _register_and_auth(client, "dedup@example.com")

    # Source 1: JSON API
    src1 = client.post(
        "/api/v1/job-sources",
        json={
            "name": "Board API",
            "url": "https://board.example.com/api/jobs",
            "source_type": "job_website",
            "monitoring_interval_minutes": 60,
        },
    ).json()

    # Source 2: RSS Feed containing a duplicate of the Board API job + 1 unique job
    src2 = client.post(
        "/api/v1/job-sources",
        json={
            "name": "Partner RSS",
            "url": "https://partner.example.com/feed.xml",
            "source_type": "rss_feed",
            "monitoring_interval_minutes": 60,
        },
    ).json()

    api_payload = {
        "jobs": [
            {
                "id": "job-101",
                "title": "Senior Backend Engineer",
                "company_name": "Acme Cloud",
                "url": "https://acme.example.com/careers/101?utm_source=board",
                "job_type": "full_time",
                "candidate_required_location": "Remote",
                "tags": ["Python", "FastAPI", "PostgreSQL"],
                "description": (
                    "<p>We need 4+ years of experience in Python, FastAPI, and Docker. "
                    "Bachelor's degree in Computer Science preferred. Apply by Dec 31, 2026.</p>"
                ),
                "publication_date": "2026-12-01T10:00:00Z",
            }
        ]
    }

    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Partner Jobs</title>
      <item>
        <title>Senior Backend Engineer at Acme Cloud</title>
        <link>https://acme.example.com/careers/101?utm_source=rss</link>
        <description>Salary: $140,000 - $175,000/year. Requires Python, FastAPI, Redis, and Kubernetes.</description>
        <pubDate>Tue, 02 Dec 2026 12:00:00 GMT</pubDate>
      </item>
      <item>
        <title>Frontend React Developer at PixelWorks</title>
        <link>https://pixelworks.example.com/jobs/frontend</link>
        <description>Full-time React and TypeScript engineer with 2+ years of experience.</description>
        <pubDate>Wed, 03 Dec 2026 08:00:00 GMT</pubDate>
      </item>
    </channel></rss>"""

    def mock_fetch(url: str) -> httpx.Response:
        if "board.example.com" in url:
            return httpx.Response(
                200,
                json=api_payload,
                headers={"content-type": "application/json"},
                request=httpx.Request("GET", url),
            )
        return httpx.Response(
            200,
            text=rss_xml,
            headers={"content-type": "application/rss+xml"},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr("app.services.sources.job_website.fetch_authorized_url", mock_fetch)
    monkeypatch.setattr("app.services.sources.rss_feed.fetch_authorized_url", mock_fetch)

    scan_res = client.post("/api/v1/jobs/scan", json={"mode": "sync"})
    assert scan_res.status_code == 200
    logs = scan_res.json()["logs"]
    assert len(logs) == 2

    # 2 unique jobs total (1 duplicate consolidated!)
    jobs_res = client.get("/api/v1/jobs")
    assert jobs_res.status_code == 200
    jobs_data = jobs_res.json()
    assert jobs_data["total"] == 2

    backend_job = next(j for j in jobs_data["items"] if j["title"] == "Senior Backend Engineer")
    assert backend_job["company_name"] == "Acme Cloud"
    assert backend_job["employment_type"] == "Full-time"
    assert backend_job["location"] == "Remote"
    assert backend_job["experience_requirements"] is not None
    assert "Bachelor's degree" in (backend_job["educational_qualifications"] or "")
    assert backend_job["salary"] == "$140,000 - $175,000/year"
    assert backend_job["application_deadline"] == "Dec 31, 2026."
    assert "Redis" in backend_job["required_skills"]
    assert "Python" in backend_job["required_skills"]

    # Both original source references preserved
    ref_names = {ref["source_name"] for ref in backend_job["source_references"]}
    assert ref_names == {src1["name"], src2["name"]}

    # Search, filter, and sort
    search_res = client.get("/api/v1/jobs?q=PixelWorks&sort_by=title&sort_order=asc")
    assert search_res.status_code == 200
    assert search_res.json()["total"] == 1
    assert search_res.json()["items"][0]["company_name"] == "PixelWorks"

    # Re-scanning should not create duplicates
    rescan = client.post("/api/v1/jobs/scan", json={"mode": "sync"})
    assert rescan.status_code == 200
    assert len(db.scalars(select(Job)).all()) == 2
    assert len(db.scalars(select(JobSourceLink)).all()) == 3


def test_source_failure_isolation_and_retry_logging(
    discovery_env: tuple[TestClient, Session],
    monkeypatch,
) -> None:
    client, db = discovery_env
    _register_and_auth(client, "isolation@example.com")

    client.post(
        "/api/v1/job-sources",
        json={
            "name": "Failing Source",
            "url": "https://down.example.com/api",
            "source_type": "job_website",
            "monitoring_interval_minutes": 60,
        },
    )
    client.post(
        "/api/v1/job-sources",
        json={
            "name": "Healthy Source",
            "url": "https://healthy.example.com/feed.xml",
            "source_type": "rss_feed",
            "monitoring_interval_minutes": 60,
        },
    )

    attempts = {"down": 0}

    def mock_web_fetch(url: str) -> httpx.Response:
        attempts["down"] += 1
        raise httpx.ConnectTimeout("Timed out")

    def mock_rss_fetch(url: str) -> httpx.Response:
        return httpx.Response(
            200,
            text="""<rss version="2.0"><channel><title>Good</title>
              <item><title>Data Engineer at NorthStar</title><link>https://northstar.example.com/1</link><description>SQL and Python</description></item>
            </channel></rss>""",
            headers={"content-type": "application/rss+xml"},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr("app.services.sources.job_website.fetch_authorized_url", mock_web_fetch)
    monkeypatch.setattr("app.services.sources.rss_feed.fetch_authorized_url", mock_rss_fetch)
    monkeypatch.setattr("app.services.discovery.engine.time.sleep", lambda _sec: None)

    res = client.post("/api/v1/jobs/scan", json={"mode": "sync"})
    assert res.status_code == 200
    logs = res.json()["logs"]
    assert len(logs) == 2

    failed_log = next(l for l in logs if l["source_name"] == "Failing Source")
    healthy_log = next(l for l in logs if l["source_name"] == "Healthy Source")

    assert failed_log["status"] == "failed"
    assert failed_log["retry_count"] == 2
    assert attempts["down"] == 3
    assert failed_log["error_message"] is not None

    # Failing Source did NOT stop Healthy Source
    assert healthy_log["status"] == "success"
    assert healthy_log["jobs_created"] == 1
    assert client.get("/api/v1/jobs").json()["total"] == 1

    # Scan logs endpoint returns persisted audit entries
    logs_res = client.get("/api/v1/jobs/scans/logs")
    assert logs_res.status_code == 200
    assert len(logs_res.json()) == 2
    assert len(db.scalars(select(JobScanLog)).all()) == 2


def test_celery_eager_task_dispatch_and_user_isolation(
    discovery_env: tuple[TestClient, Session],
    monkeypatch,
) -> None:
    client, db = discovery_env
    _register_and_auth(client, "celery@example.com")

    client.post(
        "/api/v1/job-sources",
        json={
            "name": "Celery Feed",
            "url": "https://celery.example.com/feed.xml",
            "source_type": "rss_feed",
            "monitoring_interval_minutes": 15,
        },
    )

    monkeypatch.setattr(
        "app.services.sources.rss_feed.fetch_authorized_url",
        lambda url: httpx.Response(
            200,
            text="""<rss version="2.0"><channel><title>CeleryJobs</title>
              <item><title>Platform Engineer at QueueCo</title><link>https://queueco.example.com/jobs/1</link><description>Celery and Redis</description></item>
            </channel></rss>""",
            headers={"content-type": "application/rss+xml"},
            request=httpx.Request("GET", url),
        ),
    )

    # Wire Celery task session to test DB and enable eager execution
    class _NonClosingSessionProxy:
        def __init__(self, inner: Session) -> None:
            self._inner = inner

        def __getattr__(self, item: str):
            return getattr(self._inner, item)

        def close(self) -> None:
            pass

    monkeypatch.setattr(worker_tasks, "SessionLocal", lambda: _NonClosingSessionProxy(db))
    monkeypatch.setattr(celery_app.conf, "task_always_eager", True)

    result = worker_tasks.dispatch_due_source_scans()
    assert result["dispatched"] == 1

    jobs_payload = client.get("/api/v1/jobs").json()
    assert jobs_payload["total"] == 1
    job_id = jobs_payload["items"][0]["id"]

    # Cross-user isolation
    client.post("/api/v1/auth/logout")
    _register_and_auth(client, "stranger@example.com", "Stranger")
    assert client.get("/api/v1/jobs").json()["total"] == 0
    assert client.get(f"/api/v1/jobs/{job_id}").status_code == 404


def test_public_joined_telegram_channel_discovery_without_bot_token(
    discovery_env: tuple[TestClient, Session],
    monkeypatch,
) -> None:
    client, _ = discovery_env
    _register_and_auth(client, "tgpublic@example.com")

    client.post(
        "/api/v1/job-sources",
        json={
            "name": "Joined Tech Jobs Channel",
            "url": "https://t.me/techjobs_public",
            "source_type": "telegram",
            "monitoring_interval_minutes": 30,
        },
    )

    public_tg_html = """
    <html><head><meta property="og:title" content="Tech Jobs Public"></head><body>
      <div class="tgme_channel_info_header_title"><span>Tech Jobs Public</span></div>
      <div class="tgme_widget_message_wrap">
        <div class="tgme_widget_message" data-post="techjobs_public/99">
          <div class="tgme_widget_message_text">Backend Python Developer (Full-time)<br/>Requires 3+ years of experience with FastAPI and PostgreSQL.<br/><a href="https://company.example.com/apply/99">Apply Here</a></div>
          <a class="tgme_widget_message_date" href="https://t.me/techjobs_public/99"><time datetime="2026-12-03T11:00:00+00:00">11:00</time></a>
        </div>
      </div>
    </body></html>
    """
    monkeypatch.setattr(
        "app.services.sources.telegram._fetch_public_preview_page",
        lambda preview_url: httpx.Response(
            200,
            text=public_tg_html,
            request=httpx.Request("GET", preview_url),
        ),
    )

    scan = client.post("/api/v1/jobs/scan", json={"mode": "sync"})
    assert scan.status_code == 200
    assert scan.json()["logs"][0]["status"] == "success"
    assert scan.json()["logs"][0]["jobs_created"] == 1

    jobs = client.get("/api/v1/jobs").json()
    assert jobs["total"] == 1
    job = jobs["items"][0]
    assert job["title"] == "Backend Python Developer (Full-time)"
    assert job["application_url"] == "https://company.example.com/apply/99"
    assert "FastAPI" in job["required_skills"]
    assert "PostgreSQL" in job["required_skills"]
