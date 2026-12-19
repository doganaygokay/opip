"""Latest values, history and export of measurements."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import AwareDatetime

from app.api.deps import SessionDep
from app.auth.dependencies import Require
from app.auth.permissions import Permission
from app.schemas.data import ClusterSummary
from app.schemas.history import MetricHistory, NodeState
from app.services import history, observations
from app.services.clusters import get_cluster

router = APIRouter(tags=["metrics"])


def _selection(
    cluster_id: Annotated[list[str], Query(min_length=1, max_length=20)],
    metric: Annotated[
        list[str],
        Query(min_length=1, max_length=14, description="A metric name, or `metric/metric`"),
    ],
    node: Annotated[str | None, Query(max_length=253)] = None,
    start: AwareDatetime | None = None,
    end: Annotated[AwareDatetime | None, Query(description="Exclusive")] = None,
    days: Annotated[
        int | None, Query(ge=1, le=4000, description="Length of the period before its end")
    ] = None,
) -> history.Selection:
    return history.Selection(cluster_id, metric, node, start, end, days)


SelectionDep = Annotated[history.Selection, Depends(_selection)]


@router.get(
    "/metrics/summary",
    summary="Latest cluster-level values",
    dependencies=[Require(Permission.CAPACITY_VIEW)],
)
def metrics_summary(session: SessionDep, cluster_id: str | None = None) -> list[ClusterSummary]:
    return observations.summaries(session, cluster_id)


@router.get(
    "/metrics/history",
    summary="Measurements over time, reduced for charts",
    dependencies=[Require(Permission.CAPACITY_VIEW)],
)
def metrics_history(
    selection: SelectionDep,
    session: SessionDep,
    max_points: Annotated[int, Query(ge=10, le=2000)] = 600,
) -> MetricHistory:
    return history.history(session, selection, max_points)


@router.get(
    "/metrics/export",
    summary="Single measurements as CSV",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}}},
    dependencies=[Require(Permission.CAPACITY_VIEW)],
)
def metrics_export(selection: SelectionDep, session: SessionDep) -> StreamingResponse:
    name = "-".join(sorted(set(selection.cluster_ids)))[:100]
    stamp = datetime.now().strftime("%Y%m%d")
    return StreamingResponse(
        history.export_csv(session, selection),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="opip-{name}-{stamp}.csv"'},
    )


@router.get(
    "/clusters/{cluster_id}/nodes",
    summary="Latest state of every node",
    dependencies=[Require(Permission.CAPACITY_VIEW)],
)
def cluster_nodes(cluster_id: str, session: SessionDep) -> list[NodeState]:
    return history.nodes(session, get_cluster(session, cluster_id))
