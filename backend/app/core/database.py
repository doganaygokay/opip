"""Engine and session management."""

from collections.abc import Iterator

import psycopg
from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings


def create_database_engine(settings: Settings, statement_timeout_ms: int | None = None) -> Engine:
    """Create a pooled engine. No connection is opened until first use."""
    timeout = settings.db_statement_timeout_ms
    if statement_timeout_ms is not None:
        timeout = statement_timeout_ms  # 0 disables the limit
    return create_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=5,
        pool_pre_ping=True,
        connect_args={
            "connect_timeout": settings.db_connect_timeout_seconds,
            "options": f"-c timezone=UTC -c statement_timeout={timeout}",
        },
    )


def connection_lost(error: BaseException) -> bool:
    """Whether the database went away, as opposed to refusing a statement."""
    if not isinstance(error, DBAPIError) or not isinstance(error.orig, psycopg.OperationalError):
        return False
    # No code: the connection broke. 08: connection failure. 57P: shutdown, crash or start.
    return (error.orig.sqlstate or "08").startswith(("08", "57P"))


def disk_full(error: BaseException) -> bool:
    return isinstance(error, DBAPIError) and isinstance(error.orig, psycopg.errors.DiskFull)


def get_engine(request: Request) -> Engine:
    engine: Engine = request.app.state.engine
    return engine


def get_session(request: Request) -> Iterator[Session]:
    factory: sessionmaker[Session] = request.app.state.session_factory
    with factory() as session:
        yield session
