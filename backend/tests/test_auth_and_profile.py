from collections.abc import Generator

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.session import get_db
from app.main import app
from app.models import Base, User


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Provide an isolated in-memory SQLite database per test."""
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
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def auth_client(db_session: Session) -> Generator[TestClient, None, None]:
    """Return a FastAPI TestClient wired to the isolated test DB session."""

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def test_register_hashes_password_and_sets_httponly_cookie(
    auth_client: TestClient,
    db_session: Session,
) -> None:
    settings = get_settings()
    response = auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alice Mercer",
            "email": "Alice@Example.com",
            "password": "Password123",
        },
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["user"]["email"] == "alice@example.com"
    assert payload["user"]["full_name"] == "Alice Mercer"
    assert "hashed_password" not in payload["user"]
    assert "password" not in payload["user"]
    assert settings.auth_cookie_name in response.cookies

    stored_user = db_session.scalar(select(User).where(User.email == "alice@example.com"))
    assert stored_user is not None
    assert stored_user.hashed_password != "Password123"
    assert stored_user.hashed_password.startswith("$argon2")


def test_register_duplicate_email_returns_409(auth_client: TestClient) -> None:
    first = auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alice Mercer",
            "email": "alice@example.com",
            "password": "Password123",
        },
    )
    assert first.status_code == 201

    duplicate = auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alice Two",
            "email": "ALICE@example.com",
            "password": "Password123",
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "email_already_registered"


def test_login_logout_and_protected_routes(auth_client: TestClient) -> None:
    # Unauthenticated request must fail
    unauth = auth_client.get("/api/v1/auth/me")
    assert unauth.status_code == 401

    auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Bob Taylor",
            "email": "bob@example.com",
            "password": "Password123",
        },
    )
    auth_client.post("/api/v1/auth/logout")
    assert auth_client.get("/api/v1/users/me").status_code == 401

    bad_login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "WrongPassword9"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["error"]["code"] == "invalid_credentials"

    good_login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "Password123"},
    )
    assert good_login.status_code == 200
    assert good_login.json()["user"]["email"] == "bob@example.com"

    me = auth_client.get("/api/v1/users/me")
    assert me.status_code == 200
    assert me.json()["full_name"] == "Bob Taylor"

    logout_res = auth_client.post("/api/v1/auth/logout")
    assert logout_res.status_code == 200
    assert auth_client.get("/api/v1/users/me").status_code == 401


def test_profile_update_all_fields_and_validation(auth_client: TestClient) -> None:
    auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Carol Danvers",
            "email": "carol@example.com",
            "password": "Password123",
        },
    )

    invalid_url = auth_client.patch(
        "/api/v1/users/me",
        json={"linkedin_url": "not-a-valid-url"},
    )
    assert invalid_url.status_code == 422

    updated = auth_client.patch(
        "/api/v1/users/me",
        json={
            "full_name": "Carol D. Mercer",
            "email": "carol.updated@example.com",
            "phone_number": "+1 (415) 555-0199",
            "location": "San Francisco, CA",
            "linkedin_url": "https://linkedin.com/in/carolmercer",
            "github_url": "https://github.com/carolmercer",
            "portfolio_url": "https://carolmercer.dev",
        },
    )
    assert updated.status_code == 200
    data = updated.json()
    assert data["full_name"] == "Carol D. Mercer"
    assert data["email"] == "carol.updated@example.com"
    assert data["phone_number"] == "+1 (415) 555-0199"
    assert data["location"] == "San Francisco, CA"
    assert data["linkedin_url"] == "https://linkedin.com/in/carolmercer"
    assert data["github_url"] == "https://github.com/carolmercer"
    assert data["portfolio_url"] == "https://carolmercer.dev"


def test_password_change_rotates_token_and_revokes_old_tokens(
    auth_client: TestClient,
    db_session: Session,
) -> None:
    reg = auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Dave Kim",
            "email": "dave@example.com",
            "password": "OldPassword1",
        },
    )
    assert reg.status_code == 201

    user = db_session.scalar(select(User).where(User.email == "dave@example.com"))
    assert user is not None
    stale_bearer = create_access_token(user_id=user.id, token_version=user.token_version)

    wrong_current = auth_client.post(
        "/api/v1/users/me/password",
        json={"current_password": "WrongPassword1", "new_password": "NewPassword2"},
    )
    assert wrong_current.status_code == 400
    assert wrong_current.json()["error"]["code"] == "incorrect_current_password"

    changed = auth_client.post(
        "/api/v1/users/me/password",
        json={"current_password": "OldPassword1", "new_password": "NewPassword2"},
    )
    assert changed.status_code == 200

    # Current cookie session remains valid
    assert auth_client.get("/api/v1/users/me").status_code == 200

    # Previously issued Bearer token must now be revoked
    auth_client.cookies.clear()
    revoked = auth_client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {stale_bearer}"},
    )
    assert revoked.status_code == 401
    assert revoked.json()["error"]["code"] == "token_revoked"

    # Old password fails, new password succeeds
    assert (
        auth_client.post(
            "/api/v1/auth/login",
            json={"email": "dave@example.com", "password": "OldPassword1"},
        ).status_code
        == 401
    )
    assert (
        auth_client.post(
            "/api/v1/auth/login",
            json={"email": "dave@example.com", "password": "NewPassword2"},
        ).status_code
        == 200
    )


def test_user_isolation_between_accounts(
    auth_client: TestClient,
    db_session: Session,
) -> None:
    auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "User One",
            "email": "one@example.com",
            "password": "Password123",
        },
    )
    auth_client.post("/api/v1/auth/logout")

    auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "User Two",
            "email": "two@example.com",
            "password": "Password123",
        },
    )

    # User Two's /users/me only returns User Two
    me = auth_client.get("/api/v1/users/me")
    assert me.status_code == 200
    assert me.json()["email"] == "two@example.com"

    # User Two cannot hijack User One's email
    hijack = auth_client.patch(
        "/api/v1/users/me",
        json={"email": "one@example.com"},
    )
    assert hijack.status_code == 409

    # User One's record remains untouched
    user_one = db_session.scalar(select(User).where(User.email == "one@example.com"))
    assert user_one is not None
    assert user_one.full_name == "User One"
