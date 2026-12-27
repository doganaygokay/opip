"""Command line access to the generator and to imports.

docker compose exec backend python -m app.cli presets
docker compose exec backend python -m app.cli generate --scenario slow_growth --days 90 --wait
docker compose exec backend python -m app.cli import nonprod-01 --wait
oc exec deploy/opip-backend -- python -m app.cli import <cluster_id> --wait
"""

import argparse
import sys
import time
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import create_database_engine
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.models import Job, JobStatus
from app.services.imports import start_import
from app.services.synthetic import start_generation
from app.synthetic.params import Scenario, SyntheticParams
from app.synthetic.presets import presets


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="OPIP commands")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("presets", help="list the scenarios")
    generate = commands.add_parser("generate", help="generate and import a synthetic dataset")
    generate.add_argument("--scenario", choices=[s.value for s in Scenario], default="slow_growth")
    generate.add_argument("--params", type=Path, help="JSON file with all parameters")
    generate.add_argument("--name")
    generate.add_argument("--days", type=int)
    generate.add_argument("--seed", type=int)
    generate.add_argument("--resolution", type=int, dest="resolution_minutes")
    generate.add_argument("--wait", action="store_true", help="wait until the job has finished")
    start = commands.add_parser("import", help="import the new batches of a cluster's folder")
    start.add_argument("cluster_id")
    start.add_argument(
        "--retry-rejected", action="store_true", help="read rejected batches again as well"
    )
    start.add_argument("--wait", action="store_true", help="wait until the job has finished")
    args = parser.parse_args(argv)

    if args.command == "presets":
        for preset in presets():
            print(f"{preset.scenario:24} {preset.description}")
        return 0
    try:
        return _import(args) if args.command == "import" else _generate(args)
    except (ValidationError, ConflictError, InvalidInputError, NotFoundError, OSError) as error:
        print(error, file=sys.stderr)
        return 2


def _generate(args: argparse.Namespace) -> int:
    if args.params:
        values = SyntheticParams.model_validate_json(args.params.read_bytes()).model_dump()
    else:
        values = next(p for p in presets() if p.scenario == args.scenario).params.model_dump()
    for option in ("name", "days", "seed", "resolution_minutes"):
        if getattr(args, option) is not None:
            values[option] = getattr(args, option)
    params = SyntheticParams.model_validate(values)

    settings = get_settings()
    engine = create_database_engine(settings)
    with Session(engine) as session:
        dataset, job = start_generation(session, settings, params)
        print(f"Dataset {dataset.uid}, job {job.id}")
        return _follow(session, job) if args.wait else 0


def _import(args: argparse.Namespace) -> int:
    engine = create_database_engine(get_settings())
    with Session(engine) as session:
        job = start_import(session, args.cluster_id, retry_rejected=args.retry_rejected)
        print(f"Import of {args.cluster_id}, job {job.id}")
        return _follow(session, job) if args.wait else 0


def _follow(session: Session, job: Job, interval: float = 1.0) -> int:
    """Print progress until the job has finished; 0 when it completed."""
    while job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        time.sleep(interval)
        session.rollback()
        job = session.get_one(Job, job.id, populate_existing=True)
        print(f"{job.progress:4.0%} {job.message or job.status}", flush=True)
    print(job.error or job.result)
    return 0 if job.status == JobStatus.COMPLETED else 1


if __name__ == "__main__":
    sys.exit(main())
