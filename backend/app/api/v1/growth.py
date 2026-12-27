"""Application groups and growth scenarios: a view next to the forecasts, never part of them."""

from typing import Annotated

from fastapi import APIRouter, Query, status
from fastapi.responses import StreamingResponse

from app.api.deps import SessionDep
from app.auth.dependencies import Require
from app.auth.permissions import Permission
from app.auth.principal import Principal
from app.schemas.growth import (
    Environment,
    GroupView,
    MappingRead,
    MappingWrite,
    NamespaceView,
    RemainingView,
    ScenarioRequest,
    ScenarioResult,
)
from app.services import growth

router = APIRouter(prefix="/growth/clusters/{cluster_id}", tags=["application growth"])

Days = Annotated[int, Query(ge=1, le=365, description="Counted back from the newest measurement")]
Manager = Annotated[Principal, Require(Permission.CLUSTERS_MANAGE)]


@router.get(
    "/groups",
    summary="Application groups and what they use",
    dependencies=[Require(Permission.GROWTH_VIEW)],
)
def list_groups(
    cluster_id: str, session: SessionDep, days: Days = 30, environment: Environment | None = None
) -> GroupView:
    """A role limited to namespaces sees its namespaces only, and `partial` says so."""
    return growth.groups(session, cluster_id, days=days, environment=environment)


@router.get(
    "/groups.csv",
    summary="Application groups as CSV",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}}},
    dependencies=[Require(Permission.GROWTH_VIEW)],
)
def export_groups(cluster_id: str, session: SessionDep, days: Days = 30) -> StreamingResponse:
    return StreamingResponse(
        growth.export_csv(session, cluster_id, days=days),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="groups-{cluster_id}.csv"'},
    )


@router.get(
    "/namespaces",
    summary="Namespace lifecycles, opening rates and how many more namespaces fit",
    dependencies=[Require(Permission.GROWTH_VIEW), Require(Permission.FORECASTS_VIEW)],
)
def namespace_capacity(
    cluster_id: str,
    session: SessionDep,
    days: Days = 30,
    window_days: Annotated[
        int, Query(ge=7, le=365, description="Days of creation history for the rate")
    ] = 90,
    threshold_pct: Annotated[int, Query(ge=1, le=100)] = 80,
    reserve_pct: Annotated[int, Query(ge=0, le=99)] = 0,
) -> NamespaceView:
    """`days`: period of the consumption per namespace. Calculated on request, not stored."""
    return growth.namespace_capacity(
        session,
        cluster_id,
        days=days,
        window_days=window_days,
        threshold_pct=threshold_pct,
        reserve_pct=reserve_pct,
    )


@router.get(
    "/remaining",
    summary="How many more application groups and namespaces fit",
    dependencies=[Require(Permission.GROWTH_VIEW), Require(Permission.FORECASTS_VIEW)],
)
def remaining_capacity(
    cluster_id: str,
    session: SessionDep,
    maturity_days: Annotated[
        int, Query(ge=1, le=3650, description="Groups at least this old give the reference")
    ] = 30,
    window_days: Annotated[
        int, Query(ge=1, le=365, description="Days of the reference average, from the newest hour")
    ] = 30,
    safety_pct: Annotated[
        float, Query(ge=0, lt=100, description="Share of allocatable capacity kept free")
    ] = 20,
) -> RemainingView:
    """Calculated on request from stored hourly totals, not stored (ADR 017)."""
    return growth.remaining_capacity(
        session,
        cluster_id,
        maturity_days=maturity_days,
        window_days=window_days,
        safety_pct=safety_pct,
    )


@router.post(
    "/scenario",
    summary="Project demand under a growth scenario",
    dependencies=[Require(Permission.FORECASTS_VIEW)],
)
def run_scenario(cluster_id: str, data: ScenarioRequest, session: SessionDep) -> ScenarioResult:
    """Calculated on request and not stored; stored forecasts are not changed."""
    return growth.scenario(session, cluster_id, data)


@router.get(
    "/mappings",
    summary="Namespaces put into groups by hand",
    dependencies=[Require(Permission.GROWTH_VIEW)],
)
def list_mappings(cluster_id: str, session: SessionDep) -> list[MappingRead]:
    return [MappingRead.model_validate(item) for item in growth.list_mappings(session, cluster_id)]


@router.put("/mappings", summary="Put a namespace into a group")
def save_mapping(
    cluster_id: str, data: MappingWrite, session: SessionDep, principal: Manager
) -> MappingRead:
    return MappingRead.model_validate(
        growth.save_mapping(session, principal.username, cluster_id, data)
    )


@router.delete(
    "/mappings/{namespace}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Return a namespace to the suffix rule",
)
def delete_mapping(
    cluster_id: str, namespace: str, session: SessionDep, principal: Manager
) -> None:
    growth.delete_mapping(session, principal.username, cluster_id, namespace)
