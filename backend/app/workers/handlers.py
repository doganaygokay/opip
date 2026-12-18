"""The work behind each job type. Handlers must be safe to run again after an interruption."""

import shutil
from collections.abc import Callable, Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any
from uuid import UUID

from psycopg.errors import ForeignKeyViolation, SerializationFailure
from sqlalchemy import Engine, delete, func, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.analytics.forecasting.models import InsufficientDataError
from app.core.config import Settings
from app.core.errors import InvalidInputError
from app.ingestion.importer import ImportSummary, Progress, import_folder
from app.ingestion.paths import PathError, normalize_folder_path, resolve_inside
from app.models import (
    BacktestRun,
    Cluster,
    DataQualityResult,
    Dataset,
    DatasetKind,
    ForecastRun,
    JobType,
    OptimizationRun,
    SourceType,
)
from app.services import backtests, forecasts, optimization
from app.synthetic.params import SyntheticParams
from app.synthetic.simulation import simulate
from app.synthetic.writer import write_batches, write_ground_truth


class JobFailedError(Exception):
    """The job cannot succeed. The message is shown to the user."""


DATA_CHANGED = "The data was changed or deleted during the calculation. Start it again."

Handler = Callable[[Engine, Settings, UUID, Mapping[str, Any], Progress], dict[str, Any]]


def import_cluster(
    engine: Engine, settings: Settings, job_id: UUID, params: Mapping[str, Any], progress: Progress
) -> dict[str, Any]:
    cluster_pk = int(params["cluster_pk"])
    with Session(engine) as session:
        cluster = session.get(Cluster, cluster_pk)
        if cluster is None or cluster.source_type == SourceType.SYNTHETIC:
            raise JobFailedError("The cluster has no folder to import from")
        configured = cluster.folder_path or ""
    try:
        # Checked again for every import: the folder or a symlink may have changed.
        path = normalize_folder_path(configured, settings.import_dir)
        folder = resolve_inside(settings.import_dir, Path(path))
        summary = import_folder(
            engine,
            settings,
            cluster_pk=cluster_pk,
            folder=folder,
            job_id=job_id,
            progress=progress,
            retry_rejected=bool(params.get("retry_rejected")),
        )
    except PathError as error:
        _record_outcome(engine, cluster_pk, None)
        raise JobFailedError(str(error)) from error
    _record_outcome(engine, cluster_pk, summary)
    return asdict(summary)


def generate_dataset(
    engine: Engine, settings: Settings, job_id: UUID, params: Mapping[str, Any], progress: Progress
) -> dict[str, Any]:
    with Session(engine) as session:
        dataset = session.scalars(
            select(Dataset).where(Dataset.uid == UUID(params["dataset_uid"]))
        ).one()
        uid = dataset.uid
        config = SyntheticParams.model_validate(dataset.parameters)
        clusters = {
            row.cluster_id: row.id
            for row in session.execute(
                select(Cluster.cluster_id, Cluster.id).where(
                    Cluster.cluster_id.in_([c.cluster_id for c in config.clusters]),
                    Cluster.source_type == SourceType.SYNTHETIC,
                )
            )
        }
    if len(clusters) != len(config.clusters):
        raise JobFailedError("A cluster of this dataset no longer uses synthetic data")

    written = 0
    total = ImportSummary()
    part = 1 / len(config.clusters)
    for index, cluster in enumerate(config.clusters):
        slug, base = cluster.cluster_id, index * part

        def step(
            low: float, high: float, message: str, base: float = base
        ) -> Callable[[float], None]:
            return lambda done: progress(base + part * (low + (high - low) * done), message)

        folder = settings.synthetic_dir / str(uid) / slug
        simulation = simulate(config, index, step(0, 0.1, f"Simulating {slug}"))
        written += write_batches(
            simulation, config, index, folder, uid, step(0.1, 0.3, f"Writing files of {slug}")
        )
        write_ground_truth(
            simulation.ground_truth, settings.ground_truth_dir / str(uid) / f"{slug}.json"
        )
        del simulation

        def importing(done: float, message: str, base: float = base) -> None:
            progress(base + part * (0.3 + 0.7 * done), message)

        # From here on synthetic files take the same path as collected ones.
        summary = import_folder(
            engine,
            settings,
            cluster_pk=clusters[slug],
            folder=resolve_inside(settings.synthetic_dir, folder),
            job_id=job_id,
            progress=importing,
            dataset_uid=uid,
            retry_rejected=True,
        )
        _record_outcome(engine, clusters[slug], summary)
        total.add(summary)
    return {"dataset_uid": str(uid), "records_written": written, **asdict(total)}


def _analysis(
    calculate: Callable[
        [Session, UUID, Mapping[str, Any], Progress], ForecastRun | BacktestRun | OptimizationRun
    ],
    result_key: str,
) -> Handler:
    """A calculation that reads stored measurements and stores one result."""

    def run(
        engine: Engine,
        _settings: Settings,
        job_id: UUID,
        params: Mapping[str, Any],
        progress: Progress,
    ) -> dict[str, Any]:
        # One snapshot: the other worker may import, delete or exchange the data meanwhile.
        stable = engine.execution_options(isolation_level="REPEATABLE READ")
        with Session(stable) as session:
            try:
                return {result_key: str(calculate(session, job_id, params, progress).id)}
            except (InsufficientDataError, InvalidInputError) as error:
                raise JobFailedError(str(error)) from error
            except DBAPIError as error:
                if isinstance(error.orig, SerializationFailure | ForeignKeyViolation):
                    raise JobFailedError(DATA_CHANGED) from error
                raise

    return run


def delete_dataset(
    engine: Engine, settings: Settings, _job_id: UUID, params: Mapping[str, Any], progress: Progress
) -> dict[str, Any]:
    uid = UUID(params["dataset_uid"])
    progress(0.1, "Deleting measurements")
    with Session(engine) as session, session.begin():
        affected = list(
            session.scalars(
                select(Cluster.id)
                .join(Dataset, Dataset.id == Cluster.active_dataset_id)
                .where(Dataset.uid == uid)
            )
        )
        # Series, points, batches and quality results follow through foreign keys.
        session.execute(
            delete(Dataset).where(Dataset.uid == uid, Dataset.kind == DatasetKind.SYNTHETIC)
        )
        _activate_latest(session, affected)
    progress(0.9, "Deleting files")
    for root in (settings.synthetic_dir, settings.ground_truth_dir):
        shutil.rmtree(root / str(uid), ignore_errors=True)
    return {"dataset_uid": str(uid)}


def _activate_latest(session: Session, cluster_pks: list[int]) -> None:
    """Show the newest remaining dataset of clusters whose dataset was deleted."""
    for cluster_pk in cluster_pks:
        latest = session.scalar(
            select(func.max(DataQualityResult.dataset_id)).where(
                DataQualityResult.cluster_id == cluster_pk
            )
        )
        session.execute(
            update(Cluster).where(Cluster.id == cluster_pk).values(active_dataset_id=latest)
        )


def _record_outcome(engine: Engine, cluster_pk: int, summary: ImportSummary | None) -> None:
    """A run can be both: some batches imported and others rejected. None: it did not start."""
    values = {}
    if summary and (summary.batches_imported or not summary.batches_rejected):
        values["last_import_success_at"] = func.now()
    if not summary or summary.batches_rejected:
        values["last_import_failure_at"] = func.now()
    with engine.begin() as connection:
        connection.execute(update(Cluster).where(Cluster.id == cluster_pk).values(values))


HANDLERS: dict[str, Handler] = {
    JobType.IMPORT: import_cluster,
    JobType.GENERATE: generate_dataset,
    JobType.DELETE_DATASET: delete_dataset,
    JobType.FORECAST: _analysis(forecasts.calculate, "forecast_id"),
    JobType.BACKTEST: _analysis(backtests.calculate, "backtest_id"),
    JobType.OPTIMIZE: _analysis(optimization.calculate, "run_id"),
}
