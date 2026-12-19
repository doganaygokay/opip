"""Recommended requests for containers. Read only for clusters: nothing is ever applied."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import StreamingResponse

from app.analytics.rightsizing.engine import Decision, Risk
from app.api.deps import Limit, Offset, SessionDep
from app.auth.dependencies import Require
from app.auth.permissions import Permission
from app.models import ClusterEnvironment, DatasetKind
from app.schemas.cluster import Page
from app.schemas.data import JobRead
from app.schemas.optimization import (
    ContainerUsage,
    Issue,
    OptimizationRequest,
    OptimizationSummary,
    RecommendationDetail,
    RecommendationRead,
    SortBy,
)
from app.services import optimization

router = APIRouter(prefix="/optimization", tags=["resource optimization"])


def _filters(
    cluster_id: str | None = None,
    kind: Annotated[
        DatasetKind | None, Query(description="Required without a cluster; never mixed")
    ] = None,
    environment: ClusterEnvironment | None = None,
    namespace: Annotated[str | None, Query(max_length=63)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    resource: Literal["cpu", "memory"] | None = None,
    decision: Decision | None = None,
    risk: Risk | None = None,
    min_gain: Annotated[
        float | None, Query(ge=0, description="Cores or bytes, for all replicas")
    ] = None,
    min_coverage_pct: Annotated[float | None, Query(ge=0, le=100)] = None,
    issue: Issue | None = None,
) -> optimization.Filters:
    return optimization.Filters(
        cluster_id=cluster_id,
        kind=kind,
        environment=environment,
        namespace=namespace,
        search=search,
        resource=resource,
        decision=decision,
        risk=risk,
        min_gain=min_gain,
        min_coverage_pct=min_coverage_pct,
        issue=issue,
    )


FiltersDep = Annotated[optimization.Filters, Depends(_filters)]


@router.post(
    "/runs",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Analyse all workloads",
    dependencies=[Require(Permission.OPTIMIZATION_RUN)],
)
def start_run(data: OptimizationRequest, session: SessionDep) -> JobRead:
    """Replaces the recommendations of the cluster when it has finished."""
    return JobRead.model_validate(optimization.start(session, data))


@router.delete(
    "/runs/{run_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete recommendations",
    dependencies=[Require(Permission.OPTIMIZATION_RUN)],
)
def delete_run(run_id: UUID, session: SessionDep) -> None:
    optimization.delete_run(session, run_id)


@router.get(
    "/summary",
    summary="Totals of the chosen recommendations",
    dependencies=[Require(Permission.OPTIMIZATION_VIEW)],
)
def get_summary(filters: FiltersDep, session: SessionDep) -> OptimizationSummary:
    return optimization.summary(session, filters)


@router.get(
    "/recommendations",
    summary="List recommendations, one per container",
    dependencies=[Require(Permission.OPTIMIZATION_VIEW)],
)
def list_recommendations(
    filters: FiltersDep,
    session: SessionDep,
    sort: SortBy = SortBy.CPU_GAIN,
    limit: Limit = 25,
    offset: Offset = 0,
) -> Page[RecommendationRead]:
    return optimization.recommendations(session, filters, sort, limit, offset)


@router.get(
    "/recommendations/{recommendation_id}",
    summary="Get one recommendation with its YAML",
    dependencies=[Require(Permission.OPTIMIZATION_VIEW)],
)
def get_recommendation(recommendation_id: int, session: SessionDep) -> RecommendationDetail:
    return optimization.get_recommendation(session, recommendation_id)


@router.get(
    "/recommendations/{recommendation_id}/usage",
    summary="Usage over time, for a chart",
    dependencies=[Require(Permission.OPTIMIZATION_VIEW)],
)
def get_usage(
    recommendation_id: int,
    session: SessionDep,
    max_points: Annotated[int, Query(ge=10, le=2000)] = 400,
) -> ContainerUsage:
    return optimization.container_usage(session, recommendation_id, max_points)


def _attachment(filters: optimization.Filters, extension: str) -> dict[str, str]:
    name = filters.cluster_id or f"{filters.kind}-clusters"
    stamp = datetime.now().strftime("%Y%m%d")
    return {
        "Content-Disposition": f'attachment; filename="opip-requests-{name}-{stamp}.{extension}"'
    }


@router.get(
    "/export.csv",
    summary="The chosen recommendations as CSV",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}}},
    dependencies=[Require(Permission.OPTIMIZATION_VIEW)],
)
def export_csv(
    filters: FiltersDep, session: SessionDep, sort: SortBy = SortBy.CPU_GAIN
) -> StreamingResponse:
    return StreamingResponse(
        optimization.export_csv(session, filters, sort),
        media_type="text/csv",
        headers=_attachment(filters, "csv"),
    )


@router.get(
    "/export.yaml",
    summary="Patches for the chosen recommendations of one cluster",
    response_class=Response,
    responses={200: {"content": {"application/yaml": {}}}},
    dependencies=[Require(Permission.OPTIMIZATION_VIEW)],
)
def export_yaml(
    filters: FiltersDep, session: SessionDep, include_high_risk: bool = False
) -> Response:
    return Response(
        optimization.export_yaml(session, filters, include_high_risk=include_high_risk),
        media_type="application/yaml",
        headers=_attachment(filters, "yaml"),
    )
