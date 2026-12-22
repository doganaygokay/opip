"""EgressIP pools defined by hand. OPIP never assigns an address and never reads a cluster."""

from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import SessionDep
from app.auth.dependencies import Require
from app.auth.permissions import Permission
from app.auth.principal import Principal
from app.schemas.network import (
    PoolForecast,
    PoolRead,
    PoolWrite,
    SnapshotCsv,
    SnapshotRead,
    SnapshotWrite,
)
from app.services import network

router = APIRouter(prefix="/network/pools", tags=["egress ip pools"])

Manager = Annotated[Principal, Require(Permission.NETWORK_MANAGE)]
Rate = Annotated[float | None, Query(ge=0, le=100_000)]


@router.get("", summary="List pools", dependencies=[Require(Permission.CAPACITY_VIEW)])
def list_pools(session: SessionDep) -> list[PoolRead]:
    return network.list_pools(session)


@router.post("", status_code=status.HTTP_201_CREATED, summary="Add a pool")
def create_pool(data: PoolWrite, session: SessionDep, principal: Manager) -> PoolRead:
    return network.create_pool(session, principal.username, data)


@router.get("/{pool_id}", summary="Get a pool", dependencies=[Require(Permission.CAPACITY_VIEW)])
def get_pool(pool_id: int, session: SessionDep) -> PoolRead:
    return network.get_pool(session, pool_id)


@router.put("/{pool_id}", summary="Change a pool; new addresses become a new version")
def update_pool(pool_id: int, data: PoolWrite, session: SessionDep, principal: Manager) -> PoolRead:
    return network.update_pool(session, principal.username, pool_id, data)


@router.delete("/{pool_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a pool")
def delete_pool(pool_id: int, session: SessionDep, principal: Manager) -> None:
    network.delete_pool(session, principal.username, pool_id)


@router.get(
    "/{pool_id}/snapshots",
    summary="Snapshots of a pool, newest first",
    dependencies=[Require(Permission.CAPACITY_VIEW)],
)
def list_snapshots(pool_id: int, session: SessionDep) -> list[SnapshotRead]:
    return network.list_snapshots(session, pool_id)


@router.post("/{pool_id}/snapshots", summary="Enter a snapshot; the same moment replaces it")
def add_snapshot(
    pool_id: int, data: SnapshotWrite, session: SessionDep, principal: Manager
) -> SnapshotRead:
    return network.add_snapshot(session, principal.username, pool_id, data)


@router.post("/{pool_id}/snapshots/csv", summary="Import snapshots from a CSV prepared in-house")
def import_snapshots(
    pool_id: int, data: SnapshotCsv, session: SessionDep, principal: Manager
) -> list[SnapshotRead]:
    return network.import_csv(session, principal.username, pool_id, data)


@router.delete(
    "/{pool_id}/snapshots/{snapshot_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a snapshot",
)
def delete_snapshot(
    pool_id: int, snapshot_id: int, session: SessionDep, principal: Manager
) -> None:
    network.delete_snapshot(session, principal.username, pool_id, snapshot_id)


@router.get(
    "/{pool_id}/forecast",
    summary="When the pool reaches its thresholds",
    dependencies=[Require(Permission.CAPACITY_VIEW)],
)
def forecast(
    pool_id: int,
    session: SessionDep,
    horizon_days: Annotated[int, Query(ge=7, le=730)] = 365,
    new_groups_per_month: Rate = None,
    ips_per_new_group: Rate = None,
    existing_groups_ips_per_month: Annotated[float, Query(ge=0, le=100_000)] = 0,
    reclaimed_per_month: Annotated[float, Query(ge=0, le=100_000)] = 0,
) -> PoolForecast:
    """The direct rate from snapshots and a rate from new groups are compared, never added."""
    return network.forecast(
        session,
        pool_id,
        horizon_days=horizon_days,
        new_groups_per_month=new_groups_per_month,
        ips_per_new_group=ips_per_new_group,
        existing_groups_ips_per_month=existing_groups_ips_per_month,
        reclaimed_per_month=reclaimed_per_month,
    )
