from collections.abc import Generator
from typing import Any

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import app
from app.models import Base
from app.services.sources.base import (
    AdapterMetadata,
    BaseSourceAdapter,
    SourceFetchResult,
    SourceTestResult,
)
from app.services.sources.registry import SourceAdapterRegistry, list_source_adapters


@pytest.fixture()
def source_client() -> Generator[TestClient, None, None]:
    """Provide an isolated SQLite DB and TestClient for job source tests."""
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


def _register_and_auth(client: TestClient, email: str, name: str = "Source Tester") -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": "Password123"},
    )
    assert res.status_code == 201


def test_adapter_registry_contains_five_types_and_is_extensible() -> None:
    registered_types = {meta.source_type for meta in list_source_adapters()}
    assert registered_types == {
        "job_website",
        "company_career_page",
        "telegram",
        "rss_feed",
        "other",
    }

    class CustomAdapter(BaseSourceAdapter):
        metadata = AdapterMetadata(
            source_type="other",
            display_name="Custom",
            description="Custom test adapter",
            preferred_methods=["JSON"],
            setup_instructions=[],
        )

        def test_connection(
            self,
            url: str,
            config: dict[str, Any] | None = None,
            bot_token: str | None = None,
        ) -> SourceTestResult:
            return SourceTestResult(ok=True, status="connected", message=f"OK {url}")

        def fetch_jobs(
            self,
            url: str,
            source_name: str,
            config: dict[str, Any] | None = None,
            bot_token: str | None = None,
        ) -> SourceFetchResult:
            return SourceFetchResult(ok=True, status="connected", message=f"Fetched {source_name}")

    custom_registry = SourceAdapterRegistry()
    custom_registry.register(CustomAdapter())
    assert custom_registry.get("other").test_connection("https://example.com").ok is True


def test_job_source_crud_toggle_and_validation(source_client: TestClient) -> None:
    assert source_client.get("/api/v1/job-sources").status_code == 401
    _register_and_auth(source_client, "sources1@example.com")

    # Reject non-http URL and metadata IP
    bad_scheme = source_client.post(
        "/api/v1/job-sources",
        json={
            "name": "Bad FTP",
            "url": "ftp://example.com/jobs",
            "source_type": "rss_feed",
            "monitoring_interval_minutes": 60,
        },
    )
    assert bad_scheme.status_code == 422

    bad_metadata_ip = source_client.post(
        "/api/v1/job-sources",
        json={
            "name": "Metadata",
            "url": "http://169.254.169.254/latest/meta-data",
            "source_type": "other",
            "monitoring_interval_minutes": 60,
        },
    )
    assert bad_metadata_ip.status_code == 422

    # Create RSS source
    created = source_client.post(
        "/api/v1/job-sources",
        json={
            "name": "Remotive Feed",
            "url": "https://remotive.com/remote-jobs/feed",
            "source_type": "rss_feed",
            "monitoring_interval_minutes": 30,
            "is_enabled": True,
        },
    )
    assert created.status_code == 201
    src = created.json()
    src_id = src["id"]
    assert src["connection_status"] == "untested"
    assert src["monitoring_interval_minutes"] == 30

    # List & filter
    listed = source_client.get("/api/v1/job-sources?source_type=rss_feed")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    # Update
    updated = source_client.patch(
        f"/api/v1/job-sources/{src_id}",
        json={"name": "Remotive RSS Updated", "monitoring_interval_minutes": 120},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Remotive RSS Updated"
    assert updated.json()["monitoring_interval_minutes"] == 120

    # Disable & enable toggle
    disabled = source_client.post(
        f"/api/v1/job-sources/{src_id}/toggle",
        json={"is_enabled": False},
    )
    assert disabled.status_code == 200
    assert disabled.json()["is_enabled"] is False
    assert disabled.json()["connection_status"] == "disabled"

    enabled = source_client.post(
        f"/api/v1/job-sources/{src_id}/toggle",
        json={"is_enabled": True},
    )
    assert enabled.status_code == 200
    assert enabled.json()["is_enabled"] is True
    assert enabled.json()["connection_status"] == "untested"

    # Delete
    deleted = source_client.delete(f"/api/v1/job-sources/{src_id}")
    assert deleted.status_code == 200
    assert source_client.get(f"/api/v1/job-sources/{src_id}").status_code == 404


def test_source_connection_testing_rss_json_captcha_and_telegram(
    source_client: TestClient,
    monkeypatch,
) -> None:
    _register_and_auth(source_client, "tester@example.com")

    # 1. RSS Feed success
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Jobs</title>
      <item><title>Python Engineer</title></item>
      <item><title>Frontend Engineer</title></item>
    </channel></rss>"""

    monkeypatch.setattr(
        "app.services.sources.rss_feed.fetch_authorized_url",
        lambda url: httpx.Response(
            200,
            text=rss_xml,
            headers={"content-type": "application/rss+xml"},
            request=httpx.Request("GET", url),
        ),
    )

    rss_src = source_client.post(
        "/api/v1/job-sources",
        json={
            "name": "RSS Board",
            "url": "https://example.com/jobs.xml",
            "source_type": "rss_feed",
            "monitoring_interval_minutes": 60,
        },
    ).json()

    rss_test = source_client.post(f"/api/v1/job-sources/{rss_src['id']}/test")
    assert rss_test.status_code == 200
    body = rss_test.json()
    assert body["test_result"]["ok"] is True
    assert body["test_result"]["detected_format"] == "rss"
    assert body["source"]["connection_status"] == "connected"
    assert body["source"]["last_successful_scan_at"] is not None
    assert body["source"]["last_error"] is None

    # 2. Website CAPTCHA restriction detection (never bypassed)
    monkeypatch.setattr(
        "app.services.sources.job_website.fetch_authorized_url",
        lambda url: httpx.Response(
            200,
            text="<html><body><div class='cf-turnstile'>Verify you are human</div></body></html>",
            headers={"content-type": "text/html"},
            request=httpx.Request("GET", url),
        ),
    )

    web_src = source_client.post(
        "/api/v1/job-sources",
        json={
            "name": "Gated Board",
            "url": "https://gated.example.com/jobs",
            "source_type": "job_website",
            "monitoring_interval_minutes": 60,
        },
    ).json()

    web_test = source_client.post(f"/api/v1/job-sources/{web_src['id']}/test")
    assert web_test.status_code == 200
    wbody = web_test.json()
    assert wbody["test_result"]["ok"] is False
    assert wbody["test_result"]["status"] == "blocked"
    assert wbody["source"]["connection_status"] == "blocked"
    assert "CAPTCHA" in wbody["source"]["last_error"]

    # 3. Telegram Bot API integration + secret masking
    tg_src = source_client.post(
        "/api/v1/job-sources",
        json={
            "name": "Python Jobs TG",
            "url": "@python_jobs_channel",
            "source_type": "telegram",
            "monitoring_interval_minutes": 30,
            "telegram_bot_token": "123456789:SECRET_BOT_TOKEN_XYZ",
        },
    ).json()

    assert tg_src["url"] == "https://t.me/python_jobs_channel"
    assert tg_src["has_telegram_bot_token"] is True
    assert "SECRET_BOT_TOKEN_XYZ" not in str(tg_src)

    monkeypatch.setattr(
        "app.services.sources.telegram.httpx.get",
        lambda url, params=None, timeout=None: httpx.Response(
            200,
            json={
                "ok": True,
                "result": {"id": -100999888, "title": "Python Jobs", "type": "channel"},
            },
            request=httpx.Request("GET", url),
        ),
    )

    tg_test = source_client.post(f"/api/v1/job-sources/{tg_src['id']}/test")
    assert tg_test.status_code == 200
    tbody = tg_test.json()
    assert tbody["test_result"]["ok"] is True
    assert tbody["source"]["connection_status"] == "connected"
    assert "Python Jobs" in tbody["test_result"]["message"]

    # 4. Public Telegram channel you joined (NO Bot Token required)
    public_tg_html = """
    <html><head><meta property="og:title" content="Remote Python Jobs"></head><body>
      <div class="tgme_channel_info_header_title"><span>Remote Python Jobs</span></div>
      <div class="tgme_widget_message_wrap">
        <div class="tgme_widget_message" data-post="remotepythonjobs/12">
          <div class="tgme_widget_message_text">Senior FastAPI Engineer - Remote<br/>Apply: <a href="https://jobs.example.com/fastapi-12">Apply</a></div>
          <a class="tgme_widget_message_date" href="https://t.me/remotepythonjobs/12"><time datetime="2026-12-03T10:00:00+00:00">10:00</time></a>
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

    pub_tg = source_client.post(
        "/api/v1/job-sources",
        json={
            "name": "Joined Public Channel",
            "url": "https://t.me/remotepythonjobs",
            "source_type": "telegram",
            "monitoring_interval_minutes": 30,
        },
    ).json()
    assert pub_tg["has_telegram_bot_token"] is False

    pub_test = source_client.post(f"/api/v1/job-sources/{pub_tg['id']}/test")
    assert pub_test.status_code == 200
    pbody = pub_test.json()
    assert pbody["test_result"]["ok"] is True
    assert pbody["test_result"]["detected_format"] == "telegram_public_preview"
    assert pbody["source"]["connection_status"] == "connected"


def test_job_source_user_isolation(source_client: TestClient) -> None:
    _register_and_auth(source_client, "owner@example.com", "Owner")
    created = source_client.post(
        "/api/v1/job-sources",
        json={
            "name": "Owner Source",
            "url": "https://example.com/feed.xml",
            "source_type": "rss_feed",
            "monitoring_interval_minutes": 60,
        },
    ).json()
    src_id = created["id"]

    source_client.post("/api/v1/auth/logout")
    _register_and_auth(source_client, "other@example.com", "Other")

    assert source_client.get("/api/v1/job-sources").json() == []
    assert source_client.get(f"/api/v1/job-sources/{src_id}").status_code == 404
    assert source_client.patch(f"/api/v1/job-sources/{src_id}", json={"name": "Hack"}).status_code == 404
    assert source_client.post(f"/api/v1/job-sources/{src_id}/test").status_code == 404
    assert source_client.delete(f"/api/v1/job-sources/{src_id}").status_code == 404
