"""Starts generator runs and lists their datasets. The work itself runs in the worker."""

from collections import defaultdict
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.models import (
    Cluster,
    ClusterEnvironment,
    Dataset,
    DatasetKind,
    ImportBatch,
    Job,
    JobType,
    SourceType,
)
from app.schemas.data import Estimate, JobRead, SyntheticDataset
from app.services.clusters import get_or_create_group
from app.synthetic.params import BYTES_PER_RECORD, SyntheticParams
from app.workers.queue import JobAlreadyActiveError, enqueue

GROUP_NAME = "synthetic-pair"


def estimate(settings: Settings, params: SyntheticParams) -> Estimate:
    records = params.estimated_records()
    return Estimate(
        records=records,
        database_bytes=records * BYTES_PER_RECORD,
        max_records=settings.synthetic_max_records,
    )


def start_generation(
    session: Session, settings: Settings, params: SyntheticParams
) -> tuple[Dataset, Job]:
    """Create missing clusters, the dataset and its job in one transaction."""
    size = estimate(settings, params)
    if size.records > size.max_records:
        raise InvalidInputError(
            f"This dataset would have about {size.records:,} records; the limit is "
            f"{size.max_records:,}. Use a shorter history, a coarser resolution or fewer workloads."
        )
    _ensure_clusters(session, params)
    dataset = Dataset(
        kind=DatasetKind.SYNTHETIC, name=params.name, parameters=params.model_dump(mode="json")
    )
    session.add(dataset)
    session.flush()
    job = enqueue(
        session,
        JobType.GENERATE,
        {"dataset_uid": str(dataset.uid), "subject": dataset.name},
        dedupe_key=f"dataset:{dataset.uid}",
    )
    dataset.job_id = job.id
    session.commit()
    session.refresh(job)
    return dataset, job


def _ensure_clusters(session: Session, params: SyntheticParams) -> None:
    slugs = [cluster.cluster_id for cluster in params.clusters]
    existing = {
        cluster.cluster_id: cluster
        for cluster in session.scalars(select(Cluster).where(Cluster.cluster_id.in_(slugs)))
    }
    for cluster in existing.values():
        if not SourceType(cluster.source_type).is_synthetic:
            raise ConflictError(
                f"{cluster.cluster_id} reads real data. Choose another identifier for "
                "synthetic data."
            )
    new = [slug for slug in slugs if slug not in existing]
    if not new:
        return
    group_id = get_or_create_group(session, GROUP_NAME) if len(slugs) > 1 else None
    session.execute(
        pg_insert(Cluster).on_conflict_do_nothing(),
        [
            {
                "cluster_id": slug,
                "display_name": f"{slug.upper()} (synthetic)",
                "environment": ClusterEnvironment.NONPROD,
                "source_type": SourceType.SYNTHETIC,
                "timezone": params.timezone,
                "group_id": group_id,
            }
            for slug in new
        ],
    )


def list_datasets(session: Session) -> list[SyntheticDataset]:
    datasets = session.scalars(
        select(Dataset)
        .where(Dataset.kind == DatasetKind.SYNTHETIC)
        .order_by(Dataset.created_at.desc())
        .limit(200)
    ).all()
    jobs = {
        job.id: job
        for job in session.scalars(
            select(Job).where(Job.id.in_([d.job_id for d in datasets if d.job_id]))
        )
    }
    records = {
        dataset_pk: int(total)
        for dataset_pk, total in session.execute(
            select(ImportBatch.dataset_id, func.sum(ImportBatch.records_imported))
            .where(ImportBatch.dataset_id.in_([dataset.id for dataset in datasets]))
            .group_by(ImportBatch.dataset_id)
        )
    }
    active: dict[int, list[str]] = defaultdict(list)
    for dataset_pk, slug in session.execute(
        select(Cluster.active_dataset_id, Cluster.cluster_id).order_by(Cluster.cluster_id)
    ):
        if dataset_pk is not None:
            active[dataset_pk].append(slug)
    return [
        SyntheticDataset(
            uid=dataset.uid,
            name=dataset.name,
            created_at=dataset.created_at,
            parameters=SyntheticParams.model_validate(dataset.parameters),
            job=JobRead.model_validate(jobs[dataset.job_id]) if dataset.job_id in jobs else None,
            records=records.get(dataset.id, 0),
            active_for=active[dataset.id],
        )
        for dataset in datasets
    ]


def start_deletion(session: Session, uid: UUID) -> Job:
    dataset = session.scalars(
        select(Dataset).where(Dataset.uid == uid, Dataset.kind == DatasetKind.SYNTHETIC)
    ).first()
    if dataset is None:
        raise NotFoundError("This synthetic dataset does not exist")
    try:
        # Shares the key of the generator job, so a dataset is never deleted while it is written.
        job = enqueue(
            session,
            JobType.DELETE_DATASET,
            {"dataset_uid": str(uid), "subject": dataset.name},
            dedupe_key=f"dataset:{uid}",
        )
    except JobAlreadyActiveError as error:
        raise ConflictError("Another job is still using this dataset") from error
    session.commit()
    session.refresh(job)
    return job
