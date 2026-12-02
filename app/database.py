"""
database.py — SQLAlchemy engine + session factory.

Reads DATABASE_URL from the environment (via .env).
The TEST_DATABASE_URL override is used by tests (see tests/conftest.py).
"""

import os
from typing import Dict
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from dotenv import load_dotenv
from backend.config import get_settings

load_dotenv()  # loads .env if present


def _parse_int_env(key: str, default: int, minimum: int) -> int:
    raw = os.getenv(key)
    if raw is None or not str(raw).strip():
        return default
    try:
        val = int(str(raw).strip())
    except ValueError:
        raise ValueError(f"Configuration Error: '{key}' must be an integer, got '{raw}'.")
    if val < minimum:
        raise ValueError(
            f"Configuration Error: '{key}' must be >= {minimum}, got {val}."
        )
    return val


def resolve_db_pool_config() -> Dict[str, int]:
    """
    Resolve SQLAlchemy connection pool sizing from environment variables.
    Preserves native host defaults (pool_size=30, max_overflow=20) when unset,
    while letting containerized services bound combined connections safely below
    PostgreSQL's default max_connections=100.
    """
    return {
        "pool_size": _parse_int_env("DB_POOL_SIZE", default=30, minimum=1),
        "max_overflow": _parse_int_env("DB_MAX_OVERFLOW", default=20, minimum=0),
        "pool_timeout": _parse_int_env("DB_POOL_TIMEOUT", default=30, minimum=1),
        "pool_recycle": _parse_int_env("DB_POOL_RECYCLE", default=1800, minimum=1),
    }


class Base(DeclarativeBase):
    """Shared declarative base for all ORM models."""
    pass


settings = get_settings()
DATABASE_URL = settings.database_url
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

# connect_args only needed for SQLite (thread-safety)
_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

_engine_kwargs = {
    "connect_args": _connect_args,
    "pool_pre_ping": True,
}
if not DATABASE_URL.startswith("sqlite"):
    _engine_kwargs.update(resolve_db_pool_config())

engine = create_engine(DATABASE_URL, **_engine_kwargs)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """
    FastAPI dependency that yields a database session and
    ensures it is closed after each request.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
