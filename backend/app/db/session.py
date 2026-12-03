import logging
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger("ruru.db")

settings = get_settings()
BACKEND_DIR = Path(__file__).resolve().parents[2]
SQLITE_FALLBACK_PATH = BACKEND_DIR / "ruru_dev.db"

is_sqlite_fallback = False


def _create_primary_engine():
    url = settings.sqlalchemy_database_url
    if url.startswith("sqlite"):
        return create_engine(
            url,
            echo=settings.db_echo,
            connect_args={"check_same_thread": False},
        )
    return create_engine(
        url,
        echo=settings.db_echo,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        connect_args={"connect_timeout": 2},
    )


engine = _create_primary_engine()

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def init_database() -> None:
    """Verify PostgreSQL connectivity; in development, fall back to local SQLite if offline."""
    global engine, is_sqlite_fallback

    ok, err = check_database_connection()
    if ok:
        logger.info("Database connection verified (%s).", engine.dialect.name)
        return

    if settings.app_env == "development" and settings.db_auto_fallback_sqlite:
        sqlite_url = f"sqlite:///{SQLITE_FALLBACK_PATH.as_posix()}"
        logger.warning(
            "PostgreSQL not reachable (%s). Falling back to local SQLite at %s for development.",
            err,
            SQLITE_FALLBACK_PATH,
        )
        engine = create_engine(
            sqlite_url,
            echo=settings.db_echo,
            connect_args={"check_same_thread": False},
        )
        SessionLocal.configure(bind=engine)
        is_sqlite_fallback = True

        from app.models import Base

        Base.metadata.create_all(bind=engine)
        logger.info("Local SQLite development database initialized.")
    else:
        logger.warning("PostgreSQL not reachable on startup (%s).", err)


def get_db() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session per request and ensure cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_connection() -> tuple[bool, str | None]:
    """Verify active database connectivity by executing a lightweight SELECT 1 query."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True, None
    except SQLAlchemyError as exc:
        logger.warning("Database connectivity check failed: %s", exc)
        return False, str(exc.__class__.__name__)
    except Exception as exc:
        logger.warning("Unexpected error during database check: %s", exc)
        return False, str(exc.__class__.__name__)
