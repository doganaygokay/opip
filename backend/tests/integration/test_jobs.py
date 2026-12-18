from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.models import Cluster, Job, JobStatus, JobType
from app.workers import handlers, queue
from app.workers.main import Worker, schedule_imports

pytestmark = pytest.mark.integration


def add_job(session: Session, key: str = "k") -> Job:
    job = queue.enqueue(session, JobType.IMPORT, {}, dedupe_key=key)
    session.commit()
    return job


@pytest.fixture
def handle(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Replace the import handler."""
    return lambda handler: monkeypatch.setitem(handlers.HANDLERS, JobType.IMPORT, handler)


def test_equal_job_is_refused_until_the_first_has_finished(
    session: Session, worker: Worker, handle: Any
) -> None:
    add_job(session)
    with pytest.raises(queue.JobAlreadyActiveError):
        add_job(session)
    session.rollback()
    handle(lambda *_: {"done": True})
    assert worker.run_next()
    add_job(session)


def test_job_is_claimed_by_one_worker(engine: Engine, session: Session) -> None:
    job = add_job(session)
    claimed = queue.claim(engine, "a")
    assert claimed and claimed.id == job.id
    assert queue.claim(engine, "b") is None


def test_result_and_failure_are_stored(session: Session, worker: Worker, handle: Any) -> None:
    good, bad, crash = (add_job(session, key) for key in "abc")
    bad_id, crash_id = bad.id, crash.id

    def run(_engine: Engine, _settings: Any, job_id: Any, *_: Any) -> dict[str, Any]:
        if job_id == bad_id:
            raise handlers.JobFailedError("readable reason")
        if job_id == crash_id:
            raise RuntimeError("secret detail")
        return {"records": 1}

    handle(run)
    while worker.run_next():
        pass
    for job in (good, bad, crash):
        session.refresh(job)
    assert (good.status, good.result, good.progress) == ("completed", {"records": 1}, 1)
    assert (bad.status, bad.error) == ("failed", "readable reason")
    assert crash.status == "failed" and "secret" not in (crash.error or "")


def test_queued_job_is_cancelled_at_once(session: Session, worker: Worker) -> None:
    job = add_job(session)
    queue.request_cancel(session, job)
    assert job.status == JobStatus.CANCELLED and job.finished_at
    assert not worker.run_next()


def test_running_job_stops_at_the_next_progress_report(
    session: Session, worker: Worker, handle: Any
) -> None:
    job = add_job(session)

    def run(*args: Any) -> None:
        queue.request_cancel(session, job)
        args[-1](0.5, "half")
        pytest.fail("the job continued after cancellation")

    handle(run)
    worker.run_next()
    session.refresh(job)
    assert job.status == JobStatus.CANCELLED


def test_shutdown_returns_the_job_without_counting_an_attempt(
    session: Session, worker: Worker, handle: Any
) -> None:
    job = add_job(session)

    def run(*args: Any) -> None:
        worker.stop()
        args[-1](0.5, "half")

    handle(run)
    worker.run_next()
    session.refresh(job)
    assert (job.status, job.attempts, job.worker_id) == ("queued", 0, None)


def test_job_of_a_dead_worker_is_retried_a_limited_number_of_times(
    engine: Engine, session: Session
) -> None:
    job = add_job(session)
    for attempt in range(1, queue.MAX_ATTEMPTS + 1):
        assert queue.claim(engine, "dead")
        assert queue.recover_stale(engine) == 0  # still within the timeout
        session.execute(text("UPDATE jobs SET heartbeat_at = now() - interval '1 hour'"))
        session.commit()
        assert queue.recover_stale(engine) == 1
        session.refresh(job)
        assert job.status == ("failed" if attempt == queue.MAX_ATTEMPTS else "queued")
        session.commit()


def test_late_worker_cannot_change_a_job_it_lost(engine: Engine, session: Session) -> None:
    job = add_job(session)
    job_id = job.id
    session.commit()
    queue.claim(engine, "old")
    session.execute(text("UPDATE jobs SET worker_id = 'new'"))
    session.commit()
    assert queue.report_progress(engine, job_id, "old", 0.9, "late") is None
    queue.finish(engine, job_id, "old", JobStatus.FAILED, error="late")
    session.refresh(job)
    assert (job.status, job.progress) == ("running", 0)


def test_automatic_imports_follow_the_interval(engine: Engine, session: Session) -> None:
    def add(slug: str, **values: Any) -> None:
        defaults = {"source_type": "local_folder", "folder_path": "/x", "auto_import": True}
        session.add(
            Cluster(cluster_id=slug, display_name=slug, environment="TEST", **(defaults | values))
        )

    add("due")
    add("disabled", enabled=False)
    add("manual", auto_import=False)
    add("synthetic", source_type="synthetic", folder_path=None)
    session.commit()

    def count_after(change: str | None = None) -> int:
        if change:
            session.execute(text(change))
            session.commit()
        schedule_imports(engine)
        total = session.execute(text("SELECT count(*) FROM jobs")).scalar_one()
        session.rollback()
        return int(total)

    assert count_after() == 1
    assert count_after() == 1  # already queued
    assert count_after("UPDATE jobs SET status = 'completed'") == 1  # 15 minutes have not passed
    assert count_after("UPDATE jobs SET created_at = now() - interval '16 minutes'") == 2


def test_calculations_do_not_wait_for_data_jobs(engine: Engine, session: Session) -> None:
    for job_type in (JobType.GENERATE, JobType.IMPORT, JobType.FORECAST):
        queue.enqueue(session, job_type, {}, dedupe_key=job_type)
    session.commit()
    analysis = queue.claim(engine, "analysis", queue.ANALYSIS_JOBS)
    assert analysis
    assert analysis.type is JobType.FORECAST
    assert queue.claim(engine, "analysis", queue.ANALYSIS_JOBS) is None
    data = queue.claim(engine, "data", queue.DATA_JOBS)
    assert data
    assert data.type is JobType.GENERATE
    assert set(JobType) == queue.ANALYSIS_JOBS | queue.DATA_JOBS


def test_a_lost_database_connection_does_not_fail_the_job(
    engine: Engine, session: Session, worker: Worker, handle: Any
) -> None:
    job = add_job(session)

    def lose(*_: Any) -> dict[str, Any]:
        with engine.begin() as connection:
            connection.execute(text("SELECT pg_terminate_backend(pg_backend_pid())"))
        raise AssertionError("unreachable")

    handle(lose)
    with pytest.raises(OperationalError):
        worker.run_next()
    session.refresh(job)
    assert job.status == "running"  # its heartbeat stops now

    session.execute(text("UPDATE jobs SET heartbeat_at = now() - interval '2 minutes'"))
    session.commit()
    assert queue.recover_stale(engine) == 1
    handle(lambda *_: {"done": True})
    assert worker.run_next()
    session.refresh(job)
    assert (job.status, job.attempts) == ("completed", 2)
