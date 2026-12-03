from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from pathlib import Path
import socket
import threading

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
from app.schemas.resume import ExperienceItem, PersonalInformation, StructuredResumeData


@contextmanager
def run_local_smtp_sink() -> Generator[tuple[str, int, list[dict]], None, None]:
    """Minimal real RFC-5321 local TCP SMTP sink capturing delivered MIME emails."""
    captured: list[dict] = []
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(16)
    srv.settimeout(0.2)
    port = srv.getsockname()[1]
    stop_event = threading.Event()

    def _handle_client(conn: socket.socket) -> None:
        conn.settimeout(2.0)
        try:
            conn.sendall(b"220 localhost Ruru Mock SMTP Ready\r\n")
            mail_from = ""
            rcpt_to: list[str] = []
            buf = b""
            in_data = False
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                buf += chunk
                if not in_data:
                    while b"\r\n" in buf:
                        line_bytes, buf = buf.split(b"\r\n", 1)
                        line = line_bytes.decode("utf-8", errors="replace")
                        upper = line.upper()
                        if upper.startswith("EHLO") or upper.startswith("HELO"):
                            conn.sendall(b"250-localhost\r\n250 OK\r\n")
                        elif upper.startswith("MAIL FROM:"):
                            mail_from = line[10:].strip()
                            conn.sendall(b"250 OK\r\n")
                        elif upper.startswith("RCPT TO:"):
                            rcpt_to.append(line[8:].strip())
                            conn.sendall(b"250 OK\r\n")
                        elif upper == "DATA":
                            in_data = True
                            conn.sendall(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                            break
                        elif upper == "QUIT":
                            conn.sendall(b"221 Bye\r\n")
                            return
                        else:
                            conn.sendall(b"250 OK\r\n")
                if in_data and b"\r\n.\r\n" in buf:
                    raw_email, _rest = buf.split(b"\r\n.\r\n", 1)
                    msg = BytesParser(policy=policy.default).parsebytes(raw_email)
                    captured.append(
                        {
                            "mail_from": mail_from,
                            "rcpt_to": rcpt_to,
                            "subject": msg["Subject"],
                            "to": msg["To"],
                            "text": msg.get_body(preferencelist=("plain",)).get_content()
                            if msg.get_body(preferencelist=("plain",))
                            else "",
                            "html": msg.get_body(preferencelist=("html",)).get_content()
                            if msg.get_body(preferencelist=("html",))
                            else "",
                        }
                    )
                    conn.sendall(b"250 2.0.0 Ok: queued\r\n")
                    in_data = False
                    buf = b""
        finally:
            conn.close()

    def _serve() -> None:
        while not stop_event.is_set():
            try:
                conn, _ = srv.accept()
                threading.Thread(target=_handle_client, args=(conn,), daemon=True).start()
            except socket.timeout:
                continue
            except OSError:
                break

    thread = threading.Thread(target=_serve, daemon=True)
    thread.start()
    try:
        yield "127.0.0.1", port, captured
    finally:
        stop_event.set()
        srv.close()
        thread.join(timeout=2)


def _build_master_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 40
    for line in (
        "Elena Rostova",
        "San Francisco, CA | elena@example.com | +1 (415) 555-0142",
        "Technical Skills: Python, FastAPI, PostgreSQL, Docker",
        "Software Engineer | CloudScale Labs | Jan 2023 - Present",
    ):
        page.insert_text((45, y), line, fontsize=10)
        y += 14
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture()
def notification_env(
    tmp_path: Path,
    monkeypatch,
) -> Generator[tuple[TestClient, Session, list[dict]], None, None]:
    with run_local_smtp_sink() as (smtp_host, smtp_port, captured_emails):
        storage_dir = tmp_path / "resume_storage"
        storage_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("RESUME_STORAGE_DIR", str(storage_dir))
        monkeypatch.setenv("AI_PROVIDER", "local")
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.setenv("SMTP_HOST", smtp_host)
        monkeypatch.setenv("SMTP_PORT", str(smtp_port))
        monkeypatch.setenv("SMTP_USE_TLS", "false")
        monkeypatch.setenv("SMTP_USE_SSL", "false")
        monkeypatch.setenv("EMAIL_FROM_ADDRESS", "ruru-noreply@localhost.test")
        monkeypatch.setenv("EMAIL_FROM_NAME", "Ruru AI Test")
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
                yield client, session, captured_emails
        finally:
            app.dependency_overrides.clear()
            session.close()
            Base.metadata.drop_all(bind=engine)
            get_settings.cache_clear()


def test_smtp_email_notifications_all_types_preferences_history_and_daily_summary(
    notification_env: tuple[TestClient, Session, list[dict]],
    monkeypatch,
) -> None:
    client, session, captured = notification_env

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

    # 1. Verify SMTP config reflection & set test recipient account
    pref_get = client.get("/api/v1/notifications/preferences")
    assert pref_get.status_code == 200
    assert pref_get.json()["smtp_configured"] is True

    pref_put = client.put(
        "/api/v1/notifications/preferences",
        json={
            "email_enabled": True,
            "recipient_email": "test-account@example.org",
            "new_relevant_job": True,
            "job_matching_completed": True,
            "customized_resume_generated": True,
            "application_awaiting_approval": True,
            "application_submitted": True,
            "application_failed": True,
            "interview_reminder": True,
            "daily_discovery_summary": True,
        },
    )
    assert pref_put.status_code == 200
    assert pref_put.json()["effective_recipient"] == "test-account@example.org"

    # Seed verified master resume & discovered job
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
        professional_summary="Backend Python & FastAPI engineer.",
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
    job = Job(
        user_id=user.id,
        title="Backend Python Engineer",
        company_name="Nimbus Data",
        description="Python FastAPI PostgreSQL Docker backend role.",
        required_skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
        employment_type="Full-time",
        location="San Francisco, CA",
        application_deadline="2026-12-31",
        application_url="https://nimbus.example.com/jobs/123",
        normalized_url="https://nimbus.example.com/jobs/123",
        primary_source_name="Nimbus Careers",
        canonical_fingerprint="fp-notif-1",
        discovered_at=now,
        last_seen_at=now,
    )
    session.add(job)
    session.commit()
    session.refresh(job)

    # 2. Automatic trigger on matching -> job_matching_completed
    match_res = client.post(f"/api/v1/matching/jobs/{job.id}/analyze")
    assert match_res.status_code == 200
    expected_score = match_res.json()["overall_score"]
    assert len(captured) == 1
    matching_mail = captured[-1]
    assert matching_mail["to"] == "test-account@example.org"
    assert "Nimbus Data" in matching_mail["text"]
    assert "Backend Python Engineer" in matching_mail["text"]
    assert f"{expected_score}%" in matching_mail["text"]
    assert "San Francisco, CA" in matching_mail["text"]
    assert "https://nimbus.example.com/jobs/123" in matching_mail["text"]
    assert "2026-12-31" in matching_mail["text"]
    assert "Nimbus Data" in matching_mail["html"]

    # 3. Disable customized_resume_generated -> should log skipped_disabled & NOT send SMTP email
    client.put(
        "/api/v1/notifications/preferences",
        json={
            "email_enabled": True,
            "recipient_email": "test-account@example.org",
            "new_relevant_job": True,
            "job_matching_completed": True,
            "customized_resume_generated": False,
            "application_awaiting_approval": True,
            "application_submitted": True,
            "application_failed": True,
            "interview_reminder": True,
            "daily_discovery_summary": True,
        },
    )
    count_before = len(captured)
    cust_res = client.post(
        "/api/v1/customized-resumes/generate",
        json={"job_id": str(job.id), "template_name": "ats_classic"},
    )
    assert cust_res.status_code == 200
    assert len(captured) == count_before  # skipped!

    # 4. Prepare -> approve -> submit application triggers application_awaiting_approval & application_submitted
    prep_res = client.post(
        "/api/v1/applications/prepare",
        json={"job_id": str(job.id), "test_mode": True, "mock_scenario": "standard"},
    )
    assert prep_res.status_code == 200
    app_id = prep_res.json()["id"]
    assert len(captured) == count_before + 1
    assert "Awaiting Approval" in captured[-1]["text"]

    client.post(
        f"/api/v1/applications/{app_id}/approve",
        json={
            "answers": {
                "why_join": "Strong FastAPI & PostgreSQL alignment.",
                "onsite_availability": "Yes, comfortable with listed schedule",
            },
            "accepted_legal_keys": ["legal_accuracy_cert"],
            "approve": True,
        },
    )
    sub_res = client.post(f"/api/v1/applications/{app_id}/submit")
    assert sub_res.status_code == 200
    assert "Submitted" in captured[-1]["text"]

    # 5. Interview reminder endpoint + status trigger
    rem_res = client.post(
        "/api/v1/notifications/interview-reminder",
        json={
            "application_id": app_id,
            "interview_date": "2026-12-10 10:00 AM PST",
            "note": "System design round with VP Engineering",
        },
    )
    assert rem_res.status_code == 200
    assert rem_res.json()["delivery_status"] == "sent"
    assert "2026-12-10 10:00 AM PST" in captured[-1]["text"]

    # 6. Test explicit types: new_relevant_job & application_failed & daily_discovery_summary
    t_new = client.post(
        "/api/v1/notifications/test",
        json={"notification_type": "new_relevant_job", "job_id": str(job.id)},
    )
    assert t_new.status_code == 200
    assert t_new.json()["delivery_status"] == "sent"
    assert t_new.json()["related_job_id"] == str(job.id)

    t_fail = client.post(
        "/api/v1/notifications/test",
        json={"notification_type": "application_failed", "application_id": app_id},
    )
    assert t_fail.status_code == 200
    assert t_fail.json()["delivery_status"] == "sent"
    assert t_fail.json()["related_application_id"] == app_id

    daily = client.post("/api/v1/notifications/daily-summary")
    assert daily.status_code == 200
    assert daily.json()["delivery_status"] == "sent"
    assert daily.json()["notification_type"] == "daily_discovery_summary"
    assert "Nimbus Data" in captured[-1]["text"]
    assert "Backend Python Engineer" in captured[-1]["text"]

    # 7. Verify Notification History fields & cross-user isolation
    hist = client.get("/api/v1/notifications/history").json()
    statuses_by_type = {h["notification_type"]: h["delivery_status"] for h in hist}
    assert statuses_by_type["customized_resume_generated"] == "skipped_disabled"
    assert statuses_by_type["job_matching_completed"] == "sent"
    assert statuses_by_type["application_awaiting_approval"] == "sent"
    assert statuses_by_type["application_submitted"] == "sent"
    assert statuses_by_type["interview_reminder"] == "sent"
    assert statuses_by_type["new_relevant_job"] == "sent"
    assert statuses_by_type["application_failed"] == "sent"
    assert statuses_by_type["daily_discovery_summary"] == "sent"

    # Gracefully logs failed delivery if SMTP port is unreachable
    monkeypatch.setenv("SMTP_PORT", "1")
    get_settings.cache_clear()
    fail_send = client.post(
        "/api/v1/notifications/test",
        json={"notification_type": "new_relevant_job", "job_id": str(job.id)},
    )
    assert fail_send.status_code == 200
    assert fail_send.json()["delivery_status"] == "failed"
    assert fail_send.json()["error_message"] is not None

    # Another user cannot see first user's notification history
    client.post(
        "/api/v1/auth/register",
        json={"full_name": "Other User", "email": "other@example.com", "password": "Password123"},
    )
    assert client.get("/api/v1/notifications/history").json() == []
