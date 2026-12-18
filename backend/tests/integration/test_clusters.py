import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Cluster, ClusterGroup, Job, JobStatus, JobType
from app.workers import queue
from tests.integration.conftest import Store

pytestmark = pytest.mark.integration


def make_cluster(cluster_id: str, **overrides: object) -> Cluster:
    values: dict[str, object] = {"display_name": cluster_id, "environment": "NONPROD"}
    return Cluster(cluster_id=cluster_id, **(values | overrides))


def test_empty_database_returns_empty_page(client: TestClient) -> None:
    response = client.get("/api/v1/clusters")
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 50, "offset": 0}


def test_clusters_are_ordered_paginated_and_grouped(client: TestClient, session: Session) -> None:
    group = ClusterGroup(name="pair")
    session.add_all([make_cluster(f"c-{n}", group=group) for n in (3, 1, 2)])
    session.commit()

    body = client.get("/api/v1/clusters", params={"limit": 2, "offset": 1}).json()
    assert body["total"] == 3
    assert [item["cluster_id"] for item in body["items"]] == ["c-2", "c-3"]
    assert body["items"][0]["group"]["name"] == "pair"
    assert body["items"][0]["enabled"] is True


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 201}, {"offset": -1}])
def test_invalid_pagination_is_rejected(client: TestClient, params: dict[str, int]) -> None:
    assert client.get("/api/v1/clusters", params=params).status_code == 422


@pytest.mark.parametrize(
    ("cluster_id", "environment"),
    [("../etc", "TEST"), ("Upper", "TEST"), ("trailing-", "TEST"), ("ok", "STAGING")],
)
def test_database_rejects_invalid_clusters(
    session: Session, cluster_id: str, environment: str
) -> None:
    session.add(make_cluster(cluster_id, environment=environment))
    with pytest.raises(IntegrityError):
        session.commit()


def test_cluster_id_is_unique(session: Session) -> None:
    session.add_all([make_cluster("same"), make_cluster("same")])
    with pytest.raises(IntegrityError, match="uq_clusters_cluster_id"):
        session.commit()


def test_a_cluster_is_deleted_only_without_measurements(
    client: TestClient, session: Session, store: Store
) -> None:
    store(days=1)
    refused = client.delete("/api/v1/clusters/real-01")
    assert refused.status_code == 409
    assert "has measurements" in refused.json()["detail"]
    assert client.get("/api/v1/clusters/real-01").status_code == 200

    session.add(make_cluster("empty", folder_path="/data/incoming/empty"))
    session.commit()
    queue.enqueue(session, JobType.GENERATE, {}, dedupe_key="generate")
    session.commit()
    assert client.delete("/api/v1/clusters/empty").status_code == 409
    session.execute(update(Job).values(status=JobStatus.COMPLETED))
    session.commit()
    assert client.delete("/api/v1/clusters/empty").status_code == 204
    assert client.delete("/api/v1/clusters/empty").status_code == 404
