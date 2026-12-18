"""Alembic environment. Online mode only: OPIP always migrates a live database."""

from alembic import context
from sqlalchemy import create_engine, pool, text

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.models import Base

# Arbitrary constant identifying the OPIP migration lock.
MIGRATION_LOCK_ID = 7_041_001


def run_migrations() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_engine(settings.database_url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection, target_metadata=Base.metadata, compare_server_default=True
        )
        with context.begin_transaction():
            # Serialises concurrent migration runs; released when the transaction ends.
            connection.execute(
                text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": MIGRATION_LOCK_ID}
            )
            context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("Offline migrations are not supported")
run_migrations()
