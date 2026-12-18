"""Cluster configuration."""

from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.ingestion.paths import PathError, normalize_folder_path
from app.models import (
    Cluster,
    ClusterGroup,
    Job,
    JobStatus,
    JobType,
    MetricSeries,
    SourceType,
)
from app.schemas.cluster import ClusterCreate, ClusterUpdate


def get_cluster(session: Session, slug: str) -> Cluster:
    cluster = session.scalars(select(Cluster).where(Cluster.cluster_id == slug)).first()
    if cluster is None:
        raise NotFoundError(f"Cluster {slug} does not exist")
    return cluster


def create_cluster(session: Session, settings: Settings, data: ClusterCreate) -> Cluster:
    values = data.model_dump()
    cluster = Cluster(cluster_id=values.pop("cluster_id"))
    _apply(session, cluster, values, settings.import_dir)
    session.add(cluster)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        if "uq_clusters_cluster_id" in str(error.orig):
            raise ConflictError(f"Cluster {data.cluster_id} already exists") from error
        raise
    session.refresh(cluster)
    return cluster


def update_cluster(session: Session, settings: Settings, slug: str, data: ClusterUpdate) -> Cluster:
    cluster = get_cluster(session, slug)
    values = data.model_dump(exclude_unset=True)
    new_type = values.get("source_type", cluster.source_type)
    was_synthetic = SourceType(cluster.source_type).is_synthetic
    if SourceType(new_type).is_synthetic != was_synthetic and _has_data(session, cluster):
        raise ConflictError(
            "This cluster already has data. Synthetic and real data must not mix, so create a "
            "separate cluster for the other source."
        )
    _apply(session, cluster, values, settings.import_dir)
    session.commit()
    session.refresh(cluster)
    return cluster


def delete_cluster(session: Session, slug: str) -> None:
    """Remove a cluster without measurements. A history that may not exist elsewhere stays."""
    cluster = get_cluster(session, slug)
    if _has_data(session, cluster):
        raise ConflictError(
            "This cluster has measurements. Delete its synthetic datasets first. Real data cannot "
            "be deleted here; disable the cluster instead."
        )
    working = session.scalars(
        select(Job.id)
        .where(
            Job.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]),
            (Job.dedupe_key == f"import:{cluster.id}") | (Job.type == JobType.GENERATE),
        )
        .limit(1)
    ).first()
    if working:
        raise ConflictError("Data is being imported or generated. Try again when it has finished.")
    session.delete(cluster)
    session.commit()


def _has_data(session: Session, cluster: Cluster) -> bool:
    return (
        session.scalars(
            select(MetricSeries.id).where(MetricSeries.cluster_id == cluster.id).limit(1)
        ).first()
        is not None
    )


def get_or_create_group(session: Session, name: str) -> int:
    session.execute(pg_insert(ClusterGroup).values(name=name).on_conflict_do_nothing())
    return session.scalars(select(ClusterGroup.id).where(ClusterGroup.name == name)).one()


def _apply(session: Session, cluster: Cluster, values: dict[str, Any], import_dir: Path) -> None:
    if "group_name" in values:
        name = values.pop("group_name")
        cluster.group_id = get_or_create_group(session, name) if name else None
    for field, value in values.items():
        setattr(cluster, field, value)

    if SourceType(cluster.source_type).is_synthetic:
        cluster.folder_path = None
        cluster.auto_import = False
        return
    try:
        cluster.folder_path = normalize_folder_path(cluster.folder_path or "", import_dir)
    except PathError as error:
        raise InvalidInputError(str(error)) from error
