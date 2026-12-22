"""Background worker: runs one job at a time.

Start with: python -m app.workers.main [data|analysis|all]
Two of them run next to each other: one for imports and generated data, one for calculations.
"""

import argparse
import logging
import signal
import socket
import threading
import time
from collections.abc import Collection
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import connection_lost, create_database_engine, disk_full
from app.core.logging import configure_logging
from app.ingestion import namespace_hours
from app.models import JobStatus, JobType
from app.workers import queue
from app.workers.handlers import HANDLERS, JobFailedError

logger = logging.getLogger(__name__)

# Touched while the worker is alive; the container health check looks at its age.
ALIVE_FILE = Path("/tmp/opip-worker-alive")  # noqa: S108
LANES: dict[str, Collection[JobType]] = {
    "data": queue.DATA_JOBS,
    "analysis": queue.ANALYSIS_JOBS,
    "all": frozenset(JobType),
}
POLL_SECONDS = 1.0
HEARTBEAT_SECONDS = 10.0
PROGRESS_SECONDS = 0.5


class _JobCancelledError(Exception):
    pass


class _ShutdownError(Exception):
    pass


class Worker:
    def __init__(
        self, engine: Engine, settings: Settings, types: Collection[JobType] = LANES["all"]
    ) -> None:
        self._engine = engine
        self._settings = settings
        self._types = types
        self._id = f"{socket.gethostname()}-{uuid4().hex[:8]}"
        self._stop = threading.Event()
        self._current: UUID | None = None

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        logger.info(
            "worker_started", extra={"worker_id": self._id, "job_types": sorted(self._types)}
        )
        threading.Thread(target=self._beat, name="heartbeat", daemon=True).start()
        next_housekeeping = 0.0
        while not self._stop.is_set():
            try:
                if time.monotonic() >= next_housekeeping:
                    queue.recover_stale(self._engine)
                    queue.prune(self._engine)
                    if JobType.IMPORT in self._types:
                        schedule_imports(self._engine)
                    next_housekeeping = time.monotonic() + 15
                if self.run_next():
                    continue
                # Between jobs: earlier hours of application groups, one day at a time.
                if JobType.IMPORT in self._types and namespace_hours.fill_next(self._engine):
                    continue
            except SQLAlchemyError as error:
                logger.warning("database_unavailable", extra={"error_type": type(error).__name__})
                self._stop.wait(5)
            self._stop.wait(POLL_SECONDS)
        logger.info("worker_stopped")

    def run_next(self) -> bool:
        """Run one queued job. Returns False when the queue is empty."""
        job = queue.claim(self._engine, self._id, self._types)
        if job is None:
            return False
        fields = {"job_id": str(job.id), "job_type": job.type}
        logger.info("job_started", extra=fields)
        self._current = job.id
        started = time.monotonic()
        status, result, message = JobStatus.COMPLETED, None, None
        try:
            progress = _ProgressReporter(self._engine, job.id, self._id, self._stop)
            result = HANDLERS[job.type](self._engine, self._settings, job.id, job.params, progress)
        except _ShutdownError:
            queue.release(self._engine, job.id, self._id)
            logger.info("job_released", extra=fields)
            return False
        except _JobCancelledError:
            status = JobStatus.CANCELLED
        except JobFailedError as error:
            status, message = JobStatus.FAILED, str(error)
        except Exception as error:
            if connection_lost(error):
                # Not a fault of the job. It is repeated when its heartbeat is too old.
                logger.warning("job_interrupted", extra=fields)
                raise
            if disk_full(error):
                logger.exception("database_disk_full", extra=fields)
                status, message = JobStatus.FAILED, "The database has no disk space left"
            else:
                logger.exception("job_crashed", extra=fields)
                status, message = JobStatus.FAILED, "Unexpected error; see the worker log"
        finally:
            self._current = None
        queue.finish(self._engine, job.id, self._id, status, result=result, error=message)
        seconds = round(time.monotonic() - started, 1)
        logger.info("job_finished", extra={**fields, "status": status, "seconds": seconds})
        return True

    def _beat(self) -> None:
        while True:
            try:
                ALIVE_FILE.touch()
                if current := self._current:
                    queue.heartbeat(self._engine, current, self._id)
            except (OSError, SQLAlchemyError) as error:
                logger.warning("heartbeat_failed", extra={"error_type": type(error).__name__})
            if self._stop.wait(HEARTBEAT_SECONDS):
                return


class _ProgressReporter:
    """Saves progress at most twice a second, and stops the job when it has to end."""

    def __init__(self, engine: Engine, job_id: UUID, worker_id: str, stop: threading.Event) -> None:
        self._args = (engine, job_id, worker_id)
        self._stop = stop
        self._next = 0.0

    def __call__(self, fraction: float, message: str) -> None:
        if self._stop.is_set():
            raise _ShutdownError
        if time.monotonic() < self._next:
            return
        self._next = time.monotonic() + PROGRESS_SECONDS
        cancel = queue.report_progress(*self._args, min(max(fraction, 0.0), 1.0), message)
        if cancel is None:  # another worker took over
            raise _ShutdownError
        if cancel:
            raise _JobCancelledError


def schedule_imports(engine: Engine) -> None:
    """Queue an import for every cluster whose interval has passed since its last import job."""
    with Session(engine) as session, session.begin():
        due = session.execute(
            text(
                """
                SELECT c.id, c.cluster_id FROM clusters c
                WHERE c.enabled AND c.auto_import AND c.source_type <> 'synthetic'
                  AND NOT EXISTS (
                    SELECT 1 FROM jobs j
                    WHERE j.dedupe_key = 'import:' || c.id
                      AND (j.status IN ('queued', 'running') OR j.created_at
                           > now() - make_interval(mins => c.import_interval_minutes)))
                """
            )
        ).all()
        for cluster_pk, slug in due:
            try:
                queue.enqueue(
                    session,
                    JobType.IMPORT,
                    {"cluster_pk": cluster_pk, "subject": slug},
                    dedupe_key=f"import:{cluster_pk}",
                )
            except queue.JobAlreadyActiveError:
                continue


def main() -> None:
    parser = argparse.ArgumentParser(description="OPIP worker")
    parser.add_argument("jobs", nargs="?", default="all", choices=LANES)
    types = LANES[parser.parse_args().jobs]
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_database_engine(settings, statement_timeout_ms=0)
    worker = Worker(engine, settings, types)
    for signal_number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signal_number, lambda *_: worker.stop())
    try:
        worker.run()
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
