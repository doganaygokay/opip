import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, inspect, text

pytestmark = pytest.mark.integration


def test_upgrade_creates_schema_and_is_repeatable(engine: Engine, alembic_config: Config) -> None:
    command.upgrade(alembic_config, "head")
    assert {"clusters", "cluster_groups"} <= set(inspect(engine).get_table_names())


def test_upgrade_keeps_clusters_of_the_first_release(
    engine: Engine, alembic_config: Config
) -> None:
    command.downgrade(alembic_config, "0001")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO clusters (cluster_id, display_name, environment)"
                " VALUES ('old', 'Old', 'TEST')"
            )
        )
    command.upgrade(alembic_config, "head")
    with engine.connect() as connection:
        row = connection.execute(text("SELECT cluster_id, source_type FROM clusters")).one()
    assert tuple(row) == ("old", "synthetic")


def test_upgrade_keeps_stored_forecasts(engine: Engine, alembic_config: Config) -> None:
    command.downgrade(alembic_config, "0003")
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO clusters (cluster_id, display_name, environment)
                VALUES ('old', 'Old', 'TEST');
                INSERT INTO datasets (uid, kind, name)
                VALUES (gen_random_uuid(), 'synthetic', 'D');
                INSERT INTO forecasts (id, cluster_id, dataset_id, model, horizon_days,
                                       headroom_pct, training_start, origin, warnings)
                SELECT gen_random_uuid(), c.id, d.id, 'linear', 7, 20, now(), now(), '[]'
                FROM clusters c, datasets d;
                INSERT INTO forecast_series (forecast_id, metric_name, current, level,
                    growth_per_day, pattern, coverage_pct, interval_days, crossings, warnings)
                SELECT id, 'cluster_cpu_request', 1, 1, 2.5, '[]', 100, 0, '[]', '[]'
                FROM forecasts;
                """
            )
        )
    command.upgrade(alembic_config, "head")
    with engine.connect() as connection:
        row = connection.execute(text("SELECT model, slope, effects FROM forecast_series")).one()
    assert tuple(row) == ("linear", 2.5, [])


def test_models_match_migrations(engine: Engine, alembic_config: Config) -> None:
    command.check(alembic_config)  # raises when autogenerate would emit changes


def test_readiness_tracks_schema_revision(
    engine: Engine, alembic_config: Config, client: TestClient
) -> None:
    ready = client.get("/api/v1/ready")
    assert ready.status_code == 200
    assert ready.json()["migrations"]["status"] == "ok"
    assert ready.json()["database"]["latency_ms"] >= 0

    command.downgrade(alembic_config, "base")
    try:
        assert "clusters" not in inspect(engine).get_table_names()
        stale = client.get("/api/v1/ready")
        assert stale.status_code == 503
        assert stale.json()["migrations"]["status"] == "out_of_date"
    finally:
        command.upgrade(alembic_config, "head")
