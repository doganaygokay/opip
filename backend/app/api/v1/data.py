"""Jobs, imports, synthetic data and data quality."""

from uuid import UUID

from fastapi import APIRouter, status
from sqlalchemy import func, select

from app.api.deps import Limit, Offset, SessionDep, SettingsDep
from app.auth.dependencies import Require
from app.auth.permissions import Permission
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.models import BatchStatus, Cluster, Dataset, ImportBatch, Job, JobType, SourceType
from app.schemas.cluster import Page
from app.schemas.data import (
    ClusterQuality,
    Estimate,
    GenerateResponse,
    ImportBatchDetail,
    ImportBatchRead,
    ImportRequest,
    JobRead,
    SyntheticDataset,
)
from app.services import observations, synthetic
from app.services.clusters import get_cluster
from app.synthetic.params import SyntheticParams
from app.synthetic.presets import Preset, presets
from app.workers import queue

router = APIRouter()


def _job(session: SessionDep, job_id: UUID) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise NotFoundError("This job does not exist")
    return job


@router.get(
    "/jobs", tags=["jobs"], summary="List recent jobs", dependencies=[Require(Permission.DATA_VIEW)]
)
def list_jobs(session: SessionDep, limit: Limit = 20, type: JobType | None = None) -> list[JobRead]:
    query = select(Job).order_by(Job.created_at.desc()).limit(limit)
    if type:
        query = query.where(Job.type == type)
    return [JobRead.model_validate(job) for job in session.scalars(query)]


@router.get(
    "/jobs/{job_id}",
    tags=["jobs"],
    summary="Get job status and progress",
    dependencies=[Require(None)],
)
def get_job(job_id: UUID, session: SessionDep) -> JobRead:
    return JobRead.model_validate(_job(session, job_id))


@router.post(
    "/jobs/{job_id}/cancel",
    tags=["jobs"],
    summary="Cancel a job",
    dependencies=[Require(Permission.DATA_IMPORT)],
)
def cancel_job(job_id: UUID, session: SessionDep) -> JobRead:
    job = _job(session, job_id)
    queue.request_cancel(session, job)
    return JobRead.model_validate(job)


@router.post(
    "/imports",
    tags=["imports"],
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start an import",
    dependencies=[Require(Permission.DATA_IMPORT)],
)
def start_import(data: ImportRequest, session: SessionDep) -> JobRead:
    cluster = get_cluster(session, data.cluster_id)
    if SourceType(cluster.source_type).is_synthetic:
        raise InvalidInputError("Synthetic datasets are imported when they are generated")
    if not cluster.enabled:
        raise ConflictError("The cluster is disabled")
    try:
        job = queue.enqueue(
            session,
            JobType.IMPORT,
            {
                "cluster_pk": cluster.id,
                "retry_rejected": data.retry_rejected,
                "subject": cluster.cluster_id,
            },
            dedupe_key=f"import:{cluster.id}",
        )
    except queue.JobAlreadyActiveError as error:
        raise ConflictError("An import of this cluster is already queued or running") from error
    session.commit()
    session.refresh(job)
    return JobRead.model_validate(job)


def _batch[T: ImportBatchRead](
    schema: type[T], batch: ImportBatch, slug: str, kind: str | None
) -> T:
    fields = {
        name: getattr(batch, name)
        for name in schema.model_fields
        if name not in ("cluster_id", "source")
    }
    return schema.model_validate(
        {**fields, "cluster_id": slug, "source": kind}, from_attributes=True
    )


@router.get(
    "/imports",
    tags=["imports"],
    summary="List imported and rejected batches",
    dependencies=[Require(Permission.DATA_VIEW)],
)
def list_imports(
    session: SessionDep,
    limit: Limit = 50,
    offset: Offset = 0,
    cluster_id: str | None = None,
    status: BatchStatus | None = None,
) -> Page[ImportBatchRead]:
    query = (
        select(ImportBatch, Cluster.cluster_id, Dataset.kind)
        .join(Cluster, Cluster.id == ImportBatch.cluster_id)
        .outerjoin(Dataset, Dataset.id == ImportBatch.dataset_id)
    )
    if cluster_id:
        query = query.where(Cluster.cluster_id == cluster_id)
    if status:
        query = query.where(ImportBatch.status == status)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.execute(
        query.order_by(ImportBatch.finished_at.desc(), ImportBatch.id.desc())
        .limit(limit)
        .offset(offset)
    )
    items = [_batch(ImportBatchRead, *row) for row in rows]
    return Page[ImportBatchRead].build(items, total, limit, offset)


@router.get(
    "/imports/{import_id}",
    tags=["imports"],
    summary="Get one batch with its problems",
    dependencies=[Require(Permission.DATA_VIEW)],
)
def get_import(import_id: int, session: SessionDep) -> ImportBatchDetail:
    row = session.execute(
        select(ImportBatch, Cluster.cluster_id, Dataset.kind)
        .join(Cluster, Cluster.id == ImportBatch.cluster_id)
        .outerjoin(Dataset, Dataset.id == ImportBatch.dataset_id)
        .where(ImportBatch.id == import_id)
    ).first()
    if row is None:
        raise NotFoundError("This batch does not exist")
    return _batch(ImportBatchDetail, *row)


@router.get(
    "/synthetic/presets",
    tags=["synthetic"],
    summary="List scenarios and their defaults",
    dependencies=[Require(Permission.SYNTHETIC_MANAGE)],
)
def list_presets() -> list[Preset]:
    return presets()


@router.post(
    "/synthetic/estimate",
    tags=["synthetic"],
    summary="Estimate the dataset size",
    dependencies=[Require(Permission.SYNTHETIC_MANAGE)],
)
def estimate(params: SyntheticParams, settings: SettingsDep) -> Estimate:
    return synthetic.estimate(settings, params)


@router.post(
    "/synthetic/generate",
    tags=["synthetic"],
    status_code=status.HTTP_202_ACCEPTED,
    summary="Generate and import a dataset",
    dependencies=[Require(Permission.SYNTHETIC_MANAGE)],
)
def generate(
    params: SyntheticParams, session: SessionDep, settings: SettingsDep
) -> GenerateResponse:
    dataset, job = synthetic.start_generation(session, settings, params)
    return GenerateResponse(dataset_uid=dataset.uid, job=JobRead.model_validate(job))


@router.get(
    "/synthetic/datasets",
    tags=["synthetic"],
    summary="List synthetic datasets",
    dependencies=[Require(Permission.SYNTHETIC_MANAGE)],
)
def list_datasets(session: SessionDep) -> list[SyntheticDataset]:
    return synthetic.list_datasets(session)


@router.delete(
    "/synthetic/datasets/{uid}",
    tags=["synthetic"],
    status_code=status.HTTP_202_ACCEPTED,
    summary="Delete a synthetic dataset",
    dependencies=[Require(Permission.SYNTHETIC_MANAGE)],
)
def delete_dataset(uid: UUID, session: SessionDep) -> JobRead:
    return JobRead.model_validate(synthetic.start_deletion(session, uid))


@router.get(
    "/data-quality",
    tags=["data quality"],
    summary="Completeness of stored data",
    dependencies=[Require(Permission.DATA_VIEW)],
)
def data_quality(session: SessionDep, cluster_id: str | None = None) -> list[ClusterQuality]:
    return observations.data_quality(session, cluster_id)
