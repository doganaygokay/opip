"""PostgreSQL job queue. Jobs are claimed with SKIP LOCKED and kept alive by a heartbeat."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import Engine, delete, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Job, JobStatus, JobType

# Calculations that take seconds to minutes. They get their own worker, so that nobody waits for a
# generator run of half an hour. Everything else writes measurements and runs one at a time.
ANALYSIS_JOBS = frozenset({JobType.FORECAST, JobType.BACKTEST, JobType.OPTIMIZE})
DATA_JOBS = frozenset(JobType) - ANALYSIS_JOBS

HEARTBEAT_TIMEOUT_SECONDS = 60
MAX_ATTEMPTS = 3


class JobAlreadyActiveError(Exception):
    """An equal job is queued or running."""


@dataclass(frozen=True, slots=True)
class ClaimedJob:
    id: UUID
    type: JobType
    params: dict[str, Any]


def enqueue(
    session: Session, job_type: JobType, params: Mapping[str, Any], *, dedupe_key: str
) -> Job:
    """Add a job to the caller's transaction."""
    job = Job(type=job_type, params=dict(params), dedupe_key=dedupe_key, status=JobStatus.QUEUED)
    try:
        with session.begin_nested():
            session.add(job)
    except IntegrityError as error:
        if "uq_jobs_active_dedupe_key" in str(error.orig):
            raise JobAlreadyActiveError from error
        raise
    return job


def claim(
    engine: Engine, worker_id: str, types: Collection[JobType] = frozenset(JobType)
) -> ClaimedJob | None:
    """Take the oldest queued job of these types."""
    with Session(engine) as session, session.begin():
        job = session.scalars(
            select(Job)
            .where(Job.status == JobStatus.QUEUED, Job.type.in_(types))
            .order_by(Job.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if job is None:
            return None
        job.status = JobStatus.RUNNING
        job.worker_id = worker_id
        job.attempts += 1
        job.started_at = job.started_at or func.now()
        job.heartbeat_at = func.now()
        return ClaimedJob(job.id, JobType(job.type), job.params)


def recover_stale(engine: Engine) -> int:
    """Requeue jobs whose worker died, and give up on those that keep failing that way."""
    with engine.begin() as connection:
        return connection.execute(
            text(
                """
                UPDATE jobs SET
                    status = CASE WHEN cancel_requested THEN 'cancelled'
                                  WHEN attempts >= :max_attempts THEN 'failed'
                                  ELSE 'queued' END,
                    error = CASE WHEN attempts >= :max_attempts AND NOT cancel_requested
                                 THEN :reason END,
                    finished_at = CASE WHEN cancel_requested OR attempts >= :max_attempts
                                       THEN now() END,
                    worker_id = NULL
                WHERE status = 'running'
                  AND heartbeat_at < now() - make_interval(secs => :timeout)
                """
            ),
            {
                "max_attempts": MAX_ATTEMPTS,
                "timeout": HEARTBEAT_TIMEOUT_SECONDS,
                "reason": "The worker or the database stopped unexpectedly several times",
            },
        ).rowcount


def prune(engine: Engine) -> None:
    """Forget finished jobs after 30 days. Import history is kept in import_batches."""
    with engine.begin() as connection:
        connection.execute(
            delete(Job).where(Job.finished_at < func.now() - text("interval '30 days'"))
        )


def heartbeat(engine: Engine, job_id: UUID, worker_id: str) -> None:
    _update_own(engine, job_id, worker_id, heartbeat_at=func.now())


def report_progress(
    engine: Engine, job_id: UUID, worker_id: str, progress: float, message: str
) -> bool | None:
    """Save progress. Returns whether cancellation was requested; None if the job was lost."""
    with engine.begin() as connection:
        return connection.execute(
            update(Job)
            .where(Job.id == job_id, Job.worker_id == worker_id, Job.status == JobStatus.RUNNING)
            .values(progress=progress, message=message, heartbeat_at=func.now())
            .returning(Job.cancel_requested)
        ).scalar()


def finish(
    engine: Engine,
    job_id: UUID,
    worker_id: str,
    status: JobStatus,
    *,
    result: Mapping[str, Any] | None = None,
    error: str | None = None,
) -> None:
    values: dict[str, Any] = {"status": status, "finished_at": func.now(), "error": error}
    if result is not None:
        values["result"] = dict(result)
    if status is JobStatus.COMPLETED:
        values |= {"progress": 1, "message": None}
    _update_own(engine, job_id, worker_id, **values)


def release(engine: Engine, job_id: UUID, worker_id: str) -> None:
    """Return a job to the queue because the worker is shutting down. Not a failed attempt."""
    _update_own(
        engine,
        job_id,
        worker_id,
        status=JobStatus.QUEUED,
        worker_id=None,
        attempts=Job.attempts - 1,
    )


def request_cancel(session: Session, job: Job) -> None:
    """Cancel a queued job now, or ask the worker to stop a running one."""
    session.execute(
        update(Job)
        .where(Job.id == job.id, Job.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]))
        .values(
            cancel_requested=True,
            status=text("CASE WHEN status = 'queued' THEN 'cancelled' ELSE status END"),
            finished_at=text("CASE WHEN status = 'queued' THEN now() END"),
        )
    )
    session.commit()
    session.refresh(job)


def _update_own(engine: Engine, job_id: UUID, owner: str, **values: Any) -> None:
    """Change a job only while this worker owns it: another one may have taken over."""
    with engine.begin() as connection:
        connection.execute(
            update(Job)
            .where(Job.id == job_id, Job.worker_id == owner, Job.status == JobStatus.RUNNING)
            .values(**values)
        )
