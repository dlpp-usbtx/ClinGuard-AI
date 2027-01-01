"""PostgreSQL connection management (SQLAlchemy 2.x).

The engine is created lazily on first use: importing this module never opens a
network connection, so unit tests that only exercise the deterministic core do
not need a running PostgreSQL server.
"""
from __future__ import annotations

from typing import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from clinguard.core.config import settings


class Base(DeclarativeBase):
    """Declarative base shared by ORM models in both schemas."""


engine: Engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_recycle=1800,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False, future=True)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a request-scoped session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_schemas(bind: Engine | None = None) -> None:
    """Create the logical schemas if they do not exist yet."""
    target = bind or engine
    with target.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS knowledge"))
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS audit"))
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS clinical"))


def ping_db(bind: Engine | None = None) -> bool:
    """Return True when PostgreSQL answers SELECT 1."""
    target = bind or engine
    try:
        with target.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def reset_session_state() -> None:
    """Dispose pooled connections (used on shutdown and in tests)."""
    engine.dispose()
