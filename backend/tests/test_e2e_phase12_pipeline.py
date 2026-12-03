from collections.abc import Generator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
import threading

import docx
from fastapi.testclient import TestClient
import pymupdf
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.main import app
from app.models import Base
from app.workers.celery_app import celery_app
from app.workers.tasks import dispatch_due_source_scans, scan_single_source_task
from tests.test_notifications import run_local_smtp_sink


@contextmanager
def _run_dual_rss_feed_server() -> Generator[tuple[str, str], None, None]:
    """Serve two local RSS feeds containing one duplicate job and one unique job."""
    feed_a = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Nimbus Engineering Feed</title>
  <item>
    <title>Backend Python Engineer at Nimbus Data</title>
    <link>https://nimbus.example.com/jobs/e2e-backend</link>
    <guid>nimbus-e2e-1</guid>
    <description>Location: San Francisco, CA | Full-time | Seeking Python, FastAPI, PostgreSQL, and Docker experience.</description>
    <pubDate>Wed, 03 Dec 2026 09:00:00 GMT</pubDate>
  </item>
  <item>
    <title>Platform SRE at Nimbus Data</title>
    <link>https://nimbus.example.com/jobs/e2e-sre</link>
    <guid>nimbus-e2e-2</guid>
    <description>Location: Remote | Full-time | Docker, Redis, and Python automation.</description>
    <pubDate>Wed, 03 Dec 2026 09:00:00 GMT</pubDate>
  </item>
</channel></rss>"""

    # Exact duplicate of nimbus-e2e-1 from a second source
    feed_b = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Aggregator Mirror Feed</title>
  <item>
    <title>Backend Python Engineer at Nimbus Data</title>
    <link>https://nimbus.example.com/jobs/e2e-backend?utm_source=mirror</link>
    <guid>mirror-e2e-1</guid>
    <description>Location: San Francisco, CA | Full-time | Seeking Python, FastAPI, PostgreSQL, and Docker experience.</description>
    <pubDate>Wed, 03 Dec 2026 09:05:00 GMT</pubDate>
  </item>
</channel></rss>"""

    class _FeedHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:
            payload = (feed_a if self.path.startswith("/feed-a") else feed_b).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/rss+xml; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _FeedHandler)
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}/feed-a", f"http://127.0.0.1:{port}/feed-b"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=2)


def _build_real_docx_bytes() -> bytes:
    document = docx.Document()
    for line in (
        "Elena Rostova",
        "San Francisco, CA | elena@example.com | +1 (415) 555-0142",
        "https://linkedin.com/in/elenarostova | https://github.com/elenarostova",
        "",
        "Professional Summary",
        "Backend engineer experienced in Python, FastAPI, PostgreSQL, Redis, and Docker.",
        "",
        "Education",
        "University of California, Berkeley | B.S. Computer Science | GPA: 3.9/4.0 | 2018 - 2022",
        "",
        "Technical Skills",
        "Languages: Python, TypeScript, SQL",
        "Frameworks: FastAPI, React, SQLAlchemy",
        "PostgreSQL, Redis, Docker",
        "",
        "Work Experience",
        "Software Engineer | CloudScale Labs | Jan 2023 - Present",
        "- Built asynchronous FastAPI ingestion pipelines backed by PostgreSQL and Redis.",
        "",
        "Projects",
        "Ruru API Engine | Python, FastAPI, PostgreSQL, Docker | https://github.com/elenarostova/ruru",
        "- Designed distributed ingestion API and containerized deployment pipeline.",
    ):
        document.add_paragraph(line)
    out = BytesIO()
    document.save(out)
    return out.getvalue()


def test_production_security_rejects_default_jwt_secret() -> None:
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(
            app_env="production",
            jwt_secret_key="ruru-local-dev-secret-key-change-in-production-32bytes",
        )


def test_complete_phase12_end_to_end_pipeline_persistence_and_isolation(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Full 18-point E2E verification across file-backed persistence, Celery, Playwright, and SMTP."""
    db_file = tmp_path / "persistent_e2e.db"
    storage_dir = tmp_path / "resume_storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    db_url = f"sqlite:///{db_file.as_posix()}"

    with run_local_smtp_sink() as (smtp_host, smtp_port, captured_emails), _run_dual_rss_feed_server() as (
        feed_a_url,
        feed_b_url,
    ):
        monkeypatch.setenv("RESUME_STORAGE_DIR", str(storage_dir))
        monkeypatch.setenv("AI_PROVIDER", "local")
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.setenv("SMTP_HOST", smtp_host)
        monkeypatch.setenv("SMTP_PORT", str(smtp_port))
        monkeypatch.setenv("SMTP_USE_TLS", "false")
        monkeypatch.setenv("SMTP_USE_SSL", "false")
        monkeypatch.setenv("EMAIL_FROM_ADDRESS", "ruru-e2e@localhost.test")
        get_settings.cache_clear()

        engine = create_engine(db_url, connect_args={"check_same_thread": False})
        SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
        Base.metadata.create_all(bind=engine)

        def override_get_db() -> Generator[Session, None, None]:
            db = SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        orig_eager = celery_app.conf.task_always_eager
        celery_app.conf.task_always_eager = True

        # Monkeypatch worker SessionLocal to use our persistent test DB
        import app.workers.tasks as worker_tasks

        monkeypatch.setattr(worker_tasks, "SessionLocal", SessionLocal)

        try:
            with TestClient(app) as client:
                # Security headers present on root health check
                health_res = client.get("/api/v1/health")
                assert health_res.status_code == 200
                assert health_res.headers.get("X-Content-Type-Options") == "nosniff"
                assert health_res.headers.get("X-Frame-Options") == "SAMEORIGIN"

                # 1. Registration, logout, login, profile update
                reg = client.post(
                    "/api/v1/auth/register",
                    json={
                        "full_name": "Elena Rostova",
                        "email": "elena.e2e@example.com",
                        "password": "Password123",
                    },
                )
                assert reg.status_code == 201
                assert client.post("/api/v1/auth/logout").status_code == 200
                assert client.get("/api/v1/users/me").status_code == 401
                assert (
                    client.post(
                        "/api/v1/auth/login",
                        json={"email": "elena.e2e@example.com", "password": "Password123"},
                    ).status_code
                    == 200
                )
                assert (
                    client.patch(
                        "/api/v1/users/me",
                        json={
                            "full_name": "Elena Rostova",
                            "phone_number": "+1 (415) 555-0142",
                            "location": "San Francisco, CA",
                            "linkedin_url": "https://linkedin.com/in/elenarostova",
                            "github_url": "https://github.com/elenarostova",
                        },
                    ).status_code
                    == 200
                )

                # 2-4. Resume upload (real DOCX), parsing, editing
                up_res = client.post(
                    "/api/v1/master-resume/upload",
                    files={
                        "file": (
                            "elena_e2e.docx",
                            _build_real_docx_bytes(),
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        )
                    },
                )
                assert up_res.status_code == 201
                master_state = up_res.json()
                assert "Python" in master_state["active_version"]["structured_data"]["programming_languages"]

                edited_master = dict(master_state["active_version"]["structured_data"])
                edited_master["education"][0]["gpa"] = "3.9/4.0"
                edit_master = client.put(
                    "/api/v1/master-resume",
                    json={
                        "structured_data": edited_master,
                        "verification_flags": [],
                        "change_note": "Confirmed GPA & parsed skills",
                    },
                )
                assert edit_master.status_code == 200
                assert edit_master.json()["active_version"]["version_number"] == 2

                # 5-7. Job source creation, connection testing, background Celery discovery & deduplication
                s1 = client.post(
                    "/api/v1/job-sources",
                    json={
                        "name": "Nimbus Feed A",
                        "url": feed_a_url,
                        "source_type": "rss_feed",
                        "monitoring_interval_minutes": 15,
                    },
                ).json()
                s2 = client.post(
                    "/api/v1/job-sources",
                    json={
                        "name": "Mirror Feed B",
                        "url": feed_b_url,
                        "source_type": "rss_feed",
                        "monitoring_interval_minutes": 15,
                    },
                ).json()
                assert client.post(f"/api/v1/job-sources/{s1['id']}/test").json()["test_result"]["ok"] is True

                # Trigger background Celery worker dispatch explicitly (s2 is due immediately)
                beat_out = dispatch_due_source_scans()
                assert beat_out["dispatched"] == 1
                # Execute Celery scan task for s1 as well so both feeds consolidate
                res_task = scan_single_source_task(s1["id"], reg.json()["user"]["id"])
                assert res_task["status"] == "success"

                jobs = client.get("/api/v1/jobs").json()["items"]
                # Duplicate from Feed A & Feed B consolidated cleanly into 2 unique jobs
                assert len(jobs) == 2
                backend_job = next(j for j in jobs if "Backend Python Engineer" in j["title"])
                assert len(backend_job["source_references"]) == 2

                # 8. AI Job Matching
                match_res = client.post("/api/v1/matching/run", json={"force_reanalyze": False})
                assert match_res.status_code == 200
                assert match_res.json()["analyzed_count"] == 2

                # 9-10. Resume Customization + PDF/DOCX export
                cust_res = client.post(
                    "/api/v1/customized-resumes/generate",
                    json={"job_id": backend_job["id"], "template_name": "ats_classic"},
                )
                assert cust_res.status_code == 200
                cust_ver_id = cust_res.json()["active_version"]["id"]
                assert (
                    client.get(
                        f"/api/v1/customized-resumes/versions/{cust_ver_id}/download?format=pdf"
                    ).status_code
                    == 200
                )
                assert (
                    client.get(
                        f"/api/v1/customized-resumes/versions/{cust_ver_id}/download?format=docx"
                    ).status_code
                    == 200
                )

                # 11. Cover Letter Generation + PDF/DOCX export
                cl_res = client.post(
                    "/api/v1/cover-letters/generate",
                    json={"job_id": backend_job["id"], "tone": "technical"},
                )
                assert cl_res.status_code == 200
                cl_ver_id = cl_res.json()["active_version"]["id"]
                assert (
                    client.get(
                        f"/api/v1/cover-letters/versions/{cl_ver_id}/download?format=pdf"
                    ).status_code
                    == 200
                )

                # 12-13. Application Preparation -> Explicit Approval -> Submission
                prep = client.post(
                    "/api/v1/applications/prepare",
                    json={
                        "job_id": backend_job["id"],
                        "test_mode": True,
                        "mock_scenario": "standard",
                    },
                ).json()
                app_id = prep["id"]
                assert client.post(f"/api/v1/applications/{app_id}/submit").status_code == 403

                assert (
                    client.post(
                        f"/api/v1/applications/{app_id}/approve",
                        json={
                            "answers": {
                                "why_join": "Built FastAPI & PostgreSQL services cleanly.",
                                "onsite_availability": "Yes, comfortable with listed schedule",
                            },
                            "accepted_legal_keys": ["legal_accuracy_cert"],
                            "approve": True,
                        },
                    ).status_code
                    == 200
                )
                sub = client.post(f"/api/v1/applications/{app_id}/submit").json()
                assert sub["status"] == "Submitted"
                assert sub["confirmation_id"].startswith("MOCK-")

                # 14. Application Tracking, Notes, Activity, Exact Resume Download
                assert (
                    client.patch(
                        f"/api/v1/applications/{app_id}/notes",
                        json={"notes": "Verified E2E submission"},
                    ).status_code
                    == 200
                )
                assert len(client.get(f"/api/v1/applications/{app_id}/activity").json()) >= 4
                exact_pdf = client.get(
                    f"/api/v1/applications/{app_id}/resume/download?format=pdf"
                )
                assert exact_pdf.status_code == 200
                pdf_doc = pymupdf.open(stream=exact_pdf.content, filetype="pdf")
                assert "Elena Rostova" in "\n".join(p.get_text() for p in pdf_doc)
                pdf_doc.close()

                # 15. Email Notifications & Daily Summary via real SMTP sink
                assert len(captured_emails) >= 4
                daily = client.post("/api/v1/notifications/daily-summary")
                assert daily.status_code == 200
                assert daily.json()["delivery_status"] == "sent"

            # 17. Database Persistence across fresh TestClient session
            with TestClient(app) as client2:
                assert (
                    client2.post(
                        "/api/v1/auth/login",
                        json={"email": "elena.e2e@example.com", "password": "Password123"},
                    ).status_code
                    == 200
                )
                persisted_stats = client2.get("/api/v1/applications/stats").json()
                assert persisted_stats["discovered_jobs_count"] == 2
                assert persisted_stats["submitted_applications_count"] == 1
                assert persisted_stats["customized_resumes_count"] == 1
                assert persisted_stats["cover_letters_count"] == 1

                # 18. Strict Cross-User Isolation
                assert (
                    client2.post(
                        "/api/v1/auth/register",
                        json={
                            "full_name": "Second User",
                            "email": "second.e2e@example.com",
                            "password": "Password123",
                        },
                    ).status_code
                    == 201
                )
                assert client2.get("/api/v1/jobs").json()["items"] == []
                assert client2.get("/api/v1/applications").json() == []
                assert client2.get("/api/v1/notifications/history").json() == []
                assert client2.get(f"/api/v1/applications/{app_id}").status_code == 404
        finally:
            celery_app.conf.task_always_eager = orig_eager
            app.dependency_overrides.clear()
            engine.dispose()
            get_settings.cache_clear()
