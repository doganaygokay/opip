"""Behaviour while PostgreSQL is unreachable: the API degrades, it does not crash."""

import logging
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import __version__
from app.core import middleware
from app.core.config import get_settings
from app.main import create_app


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> Iterator[FastAPI]:
    monkeypatch.setenv("OPIP_DB_HOST", "127.0.0.1")
    monkeypatch.setenv("OPIP_DB_PORT", "1")  # nothing listens here
    get_settings.cache_clear()
    yield create_app()
    get_settings.cache_clear()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url="http://localhost") as test_client:
        yield test_client


def test_health_is_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["version"] == __version__


def test_ready_reports_unavailable_database(client: TestClient) -> None:
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["database"]["status"] == "unavailable"
    assert body["migrations"]["status"] == "unknown"


def test_database_errors_do_not_leak_connection_details(client: TestClient) -> None:
    response = client.get("/api/v1/clusters")
    assert response.status_code == 503
    assert response.json() == {"detail": "Database is unavailable"}


def test_valid_request_id_is_echoed_and_invalid_one_replaced(client: TestClient) -> None:
    echoed = client.get("/api/v1/health", headers={"X-Request-ID": "abc-123"})
    replaced = client.get("/api/v1/health", headers={"X-Request-ID": "bad id!"})
    assert echoed.headers["X-Request-ID"] == "abc-123"
    assert replaced.headers["X-Request-ID"] != "bad id!"


def test_unexpected_error_returns_generic_500(app: FastAPI) -> None:
    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("internal detail")

    with TestClient(app, base_url="http://localhost") as client:
        response = client.get("/boom")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}


def test_slow_and_failed_requests_are_warnings(
    client: TestClient, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    caplog.set_level(logging.INFO)
    client.get("/api/v1/clusters")
    monkeypatch.setattr(middleware, "SLOW_REQUEST_MS", 0)
    client.get("/api/v1/health")
    messages = [
        (record.levelname, record.message)
        for record in caplog.records
        if record.name == "app.access"
    ]
    assert messages == [("WARNING", "request"), ("WARNING", "slow_request")]
