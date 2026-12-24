"""Writes a simulation as weekly batches in the format of DATA_CONTRACT.md."""

import gzip
import hashlib
import json
import os
from collections.abc import Callable
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID

import numpy as np

from app.ingestion.catalog import CATALOG
from app.ingestion.contract import SCHEMA_VERSION, Manifest
from app.synthetic.params import Scenario, SyntheticParams
from app.synthetic.simulation import Frame, Simulation

BATCH_DAYS = 7
_DECIMALS = {"cores": 4, "bytes": 0, "count": 0, "ratio": 4, "seconds": 0}


def write_batches(
    simulation: Simulation,
    params: SyntheticParams,
    index: int,
    folder: Path,
    dataset_uid: UUID,
    progress: Callable[[float], None] = lambda _: None,
) -> int:
    """Write every batch of params.clusters[index] to folder. Returns the number of records."""
    cluster_id = params.clusters[index].cluster_id
    rng = np.random.default_rng(np.random.SeedSequence([params.seed, index + 1, 99]))
    weeks = -(-params.days // BATCH_DAYS)
    total = 0
    for week in range(weeks):
        start = simulation.start + timedelta(days=week * BATCH_DAYS)
        end = min(
            start + timedelta(days=BATCH_DAYS), simulation.start + timedelta(days=params.days)
        )
        batch_id = f"{start:%Y%m%dT%H%M%SZ}-{str(dataset_uid)[:8]}"
        files = []
        for frame in simulation.frames:
            offset = int((start - simulation.start).total_seconds()) // frame.interval_seconds
            steps = int((end - start).total_seconds()) // frame.interval_seconds
            lines = _lines(frame, cluster_id, start, offset, steps)
            lines = _add_faults(lines, params, rng)
            name = f"metrics/{start:%Y/%m/%d}/{batch_id}.{frame.level}.jsonl.gz"
            data = _compress(lines)
            _publish(folder / name, data)
            total += len(lines)
            files.append(
                {
                    "path": name,
                    "level": frame.level,
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "bytes": len(data),
                    "record_count": len(lines),
                    "interval_seconds": frame.interval_seconds,
                    "period_start": start,
                    "period_end": end,
                }
            )
        manifest = Manifest.model_validate(
            {
                "schema_version": SCHEMA_VERSION,
                "batch_id": batch_id,
                "cluster_id": cluster_id,
                "source": "synthetic",
                "dataset_id": str(dataset_uid),
                "collection_started_at": end,
                "collection_finished_at": end,
                "status": "complete",
                "record_count": sum(int(str(file["record_count"])) for file in files),
                "files": files,
            }
        )
        if params.scenario is Scenario.DATA_QUALITY_PROBLEMS and week == weeks // 2:
            # Simulates a lost file: the manifest still lists it.
            (folder / str(files[0]["path"])).unlink()
        _publish(
            folder / "manifests" / f"{batch_id}.json", manifest.model_dump_json(indent=2).encode()
        )
        progress((week + 1) / weeks)
    return total


def write_ground_truth(truth: dict[str, Any], path: Path) -> None:
    _publish(path, json.dumps(truth, indent=2).encode())


def _lines(frame: Frame, cluster_id: str, start: datetime, offset: int, steps: int) -> list[str]:
    stamps = [
        f"{start + timedelta(seconds=step * frame.interval_seconds):%Y-%m-%dT%H:%M:%SZ}"
        for step in range(steps)
    ]
    lines = []
    for series in frame.series:
        unit = CATALOG[series.metric].unit
        head = f'{{"schema_version":"{SCHEMA_VERSION}","cluster_id":"{cluster_id}","timestamp":"'
        middle = f'","metric_name":"{series.metric}","value":'
        labels = json.dumps(series.labels, separators=(",", ":"))
        tail = f',"unit":"{unit}","labels":{labels},"quality":"valid"}}\n'
        values = np.round(series.values[offset : offset + steps], _DECIMALS[unit])
        whole = _DECIMALS[unit] == 0
        lines += [
            f"{head}{stamp}{middle}{int(value) if whole else value}{tail}"
            for stamp, value in zip(stamps, values.tolist(), strict=True)
            if value == value  # NaN: the observation is missing, so there is no record
        ]
    return lines


def _add_faults(lines: list[str], params: SyntheticParams, rng: np.random.Generator) -> list[str]:
    """Damage some records and repeat others, as configured."""
    if params.invalid_pct:
        for position in np.flatnonzero(rng.random(len(lines)) < params.invalid_pct / 100):
            record = json.loads(lines[position])
            match int(rng.integers(0, 4)):
                case 0:
                    record["value"] = -1
                case 1:
                    record["value"] = None
                case 2:
                    record["unit"] = "unknown"
                case _:
                    record["timestamp"] = "not-a-timestamp"
            lines[position] = json.dumps(record, separators=(",", ":")) + "\n"
    if params.duplicate_pct:
        repeated = np.flatnonzero(rng.random(len(lines)) < params.duplicate_pct / 100)
        lines = lines + [lines[position] for position in repeated]
    return lines


def _compress(lines: list[str]) -> bytes:
    buffer = BytesIO()
    # No name and time in the header: equal content gives an equal checksum.
    with gzip.GzipFile(filename="", fileobj=buffer, mode="wb", compresslevel=3, mtime=0) as stream:
        stream.write("".join(lines).encode())
    return buffer.getvalue()


def _publish(path: Path, data: bytes) -> None:
    """Write to a temporary name first, so a reader never sees a partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)
