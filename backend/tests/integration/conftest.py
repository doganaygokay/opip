"""Fixtures for tests that run against a disposable PostgreSQL (see compose.test.yaml)."""

import os
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import create_database_engine
from app.ingestion.importer import import_folder
from app.main import create_app
from app.models import Cluster
from app.services.readiness import ALEMBIC_INI
from app.workers.main import Worker
from tests.factories import START, record, write_batch

GIB = 1024**3
Store = Callable[..., None]


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    # These tests drop tables, so they require an explicit opt-in and a dedicated database name.
    if os.environ.get("OPIP_RUN_INTEGRATION_TESTS") != "1":
        pytest.skip("OPIP_RUN_INTEGRATION_TESTS is not set")
    if not get_settings().db_name.endswith("_test"):
        pytest.fail("Integration tests refuse to run against a database not named *_test")
    return Config(str(ALEMBIC_INI))


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Settings]:
    """Settings whose data folders are temporary and exist."""
    for name in ("import", "synthetic", "ground_truth"):
        (tmp_path / name).mkdir()
        monkeypatch.setenv(f"OPIP_{name.upper()}_DIR", str(tmp_path / name))
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


@pytest.fixture
def engine(alembic_config: Config) -> Iterator[Engine]:
    command.upgrade(alembic_config, "head")
    database_engine = create_database_engine(get_settings())
    yield database_engine
    with database_engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE clusters, cluster_groups, datasets, jobs, ip_pools"
                " RESTART IDENTITY CASCADE"
            )
        )
        # The administrator role comes from the migration and stays.
        connection.execute(text("TRUNCATE auth_users, audit_events CASCADE"))
        connection.execute(text("DELETE FROM auth_role_groups"))
        connection.execute(text("DELETE FROM auth_roles WHERE NOT built_in"))
    database_engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with Session(engine) as database_session:
        yield database_session


@pytest.fixture
def worker(engine: Engine, settings: Settings) -> Worker:
    return Worker(engine, settings)


@pytest.fixture
def client(engine: Engine, settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(), base_url="http://localhost") as test_client:
        yield test_client


def at(day: float) -> datetime:
    return START + timedelta(days=day)


@pytest.fixture
def store(engine: Engine, settings: Settings, session: Session) -> Store:
    """Import hourly data of a real cluster: CPU request 300 cores plus growth per day, and a
    lasting change from a day on."""

    def run(
        days: int = 28,
        growth: float = 2.0,
        without: tuple[str, ...] = (),
        step: tuple[int, float] = (0, 0.0),
    ) -> None:
        folder = settings.import_dir / "real-01"
        cluster = Cluster(
            cluster_id="real-01",
            display_name="Real",
            environment="TEST",
            source_type="local_folder",
            folder_path=str(folder),
            cpu_warning_pct=85,
        )
        session.add(cluster)
        session.commit()
        constant = {
            "cluster_cpu_allocatable": (480, "cores"),
            "cluster_memory_allocatable": (8 * 240 * GIB, "bytes"),
            "cluster_memory_request": (900 * GIB, "bytes"),
            "cluster_memory_working_set": (600 * GIB, "bytes"),
            "cluster_pods_max": (2000, "count"),
            "cluster_pods_running": (1000, "count"),
            "cluster_workers_total": (8, "count"),
        }
        records = []
        for hour in range(days * 24):
            demand = round(300 + growth * (hour + 0.5) / 24, 6)
            if hour >= step[0] * 24:
                demand += step[1]
            records.append(record(hour, value=demand))
            records.append(record(hour, metric_name="cluster_cpu_usage", value=demand / 2))
            records += [
                record(hour, metric_name=name, value=value, unit=unit)
                for name, (value, unit) in constant.items()
            ]
        write_batch(
            folder,
            "history",
            [item for item in records if item["metric_name"] not in without],
            file={"period_end": at(days).isoformat()},
        )
        summary = import_folder(
            engine,
            settings,
            cluster_pk=cluster.id,
            folder=folder,
            job_id=None,
            progress=lambda *_: None,
        )
        assert (summary.batches_imported, summary.records_invalid) == (1, 0)

    return run
