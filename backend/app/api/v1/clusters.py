from fastapi import APIRouter, status

from app.api.deps import Limit, Offset, SessionDep, SettingsDep
from app.auth.dependencies import Require
from app.auth.permissions import Permission
from app.repositories import clusters as cluster_repository
from app.schemas.cluster import (
    ClusterCreate,
    ClusterRead,
    ClusterUpdate,
    FolderListing,
    Page,
    SourceCheck,
)
from app.services import clusters as service
from app.services import sources

router = APIRouter(tags=["clusters"])


@router.get("/clusters", summary="List configured clusters", dependencies=[Require(None)])
def list_clusters(session: SessionDep, limit: Limit = 50, offset: Offset = 0) -> Page[ClusterRead]:
    clusters, total = cluster_repository.list_clusters(session, limit=limit, offset=offset)
    items = [ClusterRead.model_validate(cluster) for cluster in clusters]
    return Page[ClusterRead].build(items, total, limit, offset)


@router.post(
    "/clusters",
    status_code=status.HTTP_201_CREATED,
    summary="Add a cluster",
    dependencies=[Require(Permission.CLUSTERS_MANAGE)],
)
def create_cluster(data: ClusterCreate, session: SessionDep, settings: SettingsDep) -> ClusterRead:
    return ClusterRead.model_validate(service.create_cluster(session, settings, data))


@router.get("/clusters/{cluster_id}", summary="Get one cluster", dependencies=[Require(None)])
def get_cluster(cluster_id: str, session: SessionDep) -> ClusterRead:
    return ClusterRead.model_validate(service.get_cluster(session, cluster_id))


@router.patch(
    "/clusters/{cluster_id}",
    summary="Change a cluster",
    dependencies=[Require(Permission.CLUSTERS_MANAGE)],
)
def update_cluster(
    cluster_id: str, data: ClusterUpdate, session: SessionDep, settings: SettingsDep
) -> ClusterRead:
    return ClusterRead.model_validate(service.update_cluster(session, settings, cluster_id, data))


@router.delete(
    "/clusters/{cluster_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a cluster without measurements",
    dependencies=[Require(Permission.CLUSTERS_MANAGE)],
)
def delete_cluster(cluster_id: str, session: SessionDep) -> None:
    service.delete_cluster(session, cluster_id)


@router.post(
    "/clusters/{cluster_id}/test-source",
    summary="Check the data folder of a cluster",
    dependencies=[Require(Permission.CLUSTERS_MANAGE)],
)
def test_source(cluster_id: str, session: SessionDep, settings: SettingsDep) -> SourceCheck:
    return sources.check_source(session, settings, service.get_cluster(session, cluster_id))


@router.get(
    "/folders",
    summary="List folders below the import root",
    dependencies=[Require(Permission.CLUSTERS_MANAGE)],
)
def list_folders(settings: SettingsDep, path: str | None = None) -> FolderListing:
    return sources.list_folders(settings, path)
