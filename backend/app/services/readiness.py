"""Readiness evaluation: database reachability and schema revision."""

import logging
from functools import lru_cache
from pathlib import Path
from time import perf_counter

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.schemas.health import DatabaseCheck, MigrationCheck, ReadinessResponse

logger = logging.getLogger(__name__)

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


@lru_cache
def expected_revision() -> str | None:
    """Newest migration shipped with this build."""
    return ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_current_head()


def check_readiness(engine: Engine) -> ReadinessResponse:
    expected = expected_revision()
    try:
        with engine.connect() as connection:
            # Timed after checkout so the figure is a round trip, not connection setup.
            started = perf_counter()
            server_version = connection.scalar(text("SHOW server_version"))
            latency_ms = round((perf_counter() - started) * 1000, 2)
            current = MigrationContext.configure(connection).get_current_revision()
    except SQLAlchemyError as error:
        # Driver messages can carry host and user names: log the type only, return neither.
        logger.warning("database_unavailable", extra={"error_type": type(error).__name__})
        return ReadinessResponse(
            status="not_ready",
            database=DatabaseCheck(status="unavailable"),
            migrations=MigrationCheck(status="unknown", expected_revision=expected),
        )

    up_to_date = current == expected
    return ReadinessResponse(
        status="ready" if up_to_date else "not_ready",
        database=DatabaseCheck(status="ok", latency_ms=latency_ms, server_version=server_version),
        migrations=MigrationCheck(
            status="ok" if up_to_date else "out_of_date",
            current_revision=current,
            expected_revision=expected,
        ),
    )
