"""Command line access to the generator.

docker compose exec backend python -m app.cli presets
docker compose exec backend python -m app.cli generate --scenario slow_growth --days 90 --wait
"""

import argparse
import sys
import time
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import create_database_engine
from app.core.errors import ConflictError, InvalidInputError
from app.models import Job, JobStatus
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
    args = parser.parse_args(argv)

    if args.command == "presets":
        for preset in presets():
            print(f"{preset.scenario:24} {preset.description}")
        return 0
    try:
        return _generate(args)
    except (ValidationError, ConflictError, InvalidInputError, OSError) as error:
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
        while args.wait and job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
            time.sleep(1)
            session.rollback()
            job = session.get_one(Job, job.id, populate_existing=True)
            print(f"{job.progress:4.0%} {job.message or job.status}")
        if args.wait:
            print(job.error or job.result)
            return 0 if job.status == JobStatus.COMPLETED else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
