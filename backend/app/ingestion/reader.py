"""Reads and validates metric files. Contains no database code."""

import gzip
import hashlib
import json
import math
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import BinaryIO

from pydantic import ValidationError

from app.ingestion.catalog import CATALOG, DEFAULT_NODE_ROLE, LABELS, NODE_ROLES
from app.ingestion.contract import SUPPORTED_MAJOR, Manifest, ManifestFile
from app.ingestion.paths import PathError, resolve_inside

MAX_MANIFEST_BYTES = 1024**2
MAX_LINE_BYTES = 64 * 1024
MAX_LABEL_LENGTHS = {
    "node": 253,
    "namespace": 63,
    "workload_kind": 63,
    "workload_name": 253,
    "container": 63,
}


class BatchRejectedError(Exception):
    """The whole batch cannot be used. The message is shown to the user."""


class InvalidRecordError(ValueError):
    """One line cannot be used; the rest of the file can."""


# Metric name followed by the values of LABELS ("" when a label does not apply).
SeriesKey = tuple[str, str, str, str, str, str, str]


@dataclass(frozen=True, slots=True)
class Record:
    series: SeriesKey
    timestamp: datetime
    value: float
    suspect: bool


def read_manifest(path: Path, cluster_folder: Path) -> bytes:
    try:
        real = resolve_inside(cluster_folder, path)
        if real.stat().st_size > MAX_MANIFEST_BYTES:
            raise BatchRejectedError("The manifest is larger than 1 MiB")
        return real.read_bytes()
    except (OSError, PathError) as error:
        raise BatchRejectedError("The manifest cannot be read") from error


def parse_manifest(raw: bytes) -> Manifest:
    try:
        manifest = Manifest.model_validate_json(raw)
    except ValidationError as error:
        first = error.errors(include_url=False, include_input=False)[0]
        field = ".".join(str(part) for part in first["loc"])
        raise BatchRejectedError(
            f"Invalid manifest: {field + ': ' if field else ''}{first['msg']}"
        ) from error
    if manifest.schema_version.split(".")[0] != SUPPORTED_MAJOR:
        raise BatchRejectedError(f"Unsupported schema version {manifest.schema_version}")
    if sum(file.record_count for file in manifest.files) != manifest.record_count:
        raise BatchRejectedError("record_count does not equal the sum of its files")
    return manifest


def open_verified(entry: ManifestFile, cluster_folder: Path, max_bytes: int) -> BinaryIO:
    """Open a data file and verify its checksum.

    The caller reads from the returned handle, so it parses the bytes that were verified here
    even if the file is replaced meanwhile.
    """
    if entry.path.startswith("/") or ".." in entry.path.split("/"):
        raise BatchRejectedError(f"{entry.path}: unsafe path")
    if not entry.path.endswith(".jsonl.gz"):
        raise BatchRejectedError(f"{entry.path}: only .jsonl.gz files are supported")
    try:
        real = resolve_inside(cluster_folder, cluster_folder / entry.path)
        if not real.is_file():
            raise BatchRejectedError(f"{entry.path}: not a regular file")
        handle = real.open("rb")
    except PathError as error:
        raise BatchRejectedError(f"{entry.path}: missing or outside the cluster folder") from error
    except OSError as error:
        raise BatchRejectedError(f"{entry.path}: cannot be read") from error
    try:
        size = handle.seek(0, 2)
        if size > max_bytes:
            raise BatchRejectedError(f"{entry.path}: larger than the limit of {max_bytes} bytes")
        if size != entry.bytes:
            raise BatchRejectedError(f"{entry.path}: size differs from the manifest")
        handle.seek(0)
        if hashlib.file_digest(handle, "sha256").hexdigest() != entry.sha256:
            raise BatchRejectedError(f"{entry.path}: checksum differs from the manifest")
        handle.seek(0)
    except BaseException:
        handle.close()
        raise
    return handle


def iter_lines(handle: BinaryIO, name: str, max_uncompressed: int) -> Iterator[bytes]:
    """Yield decompressed lines, bounded in line length and in total size."""
    total = 0
    try:
        with gzip.GzipFile(fileobj=handle) as stream:
            while line := stream.readline(MAX_LINE_BYTES + 1):
                total += len(line)
                if len(line) > MAX_LINE_BYTES:
                    raise BatchRejectedError(f"{name}: a line is longer than 64 KiB")
                if total > max_uncompressed:
                    raise BatchRejectedError(f"{name}: too large after decompression")
                yield line
    except (EOFError, OSError, zlib.error) as error:
        raise BatchRejectedError(f"{name}: damaged gzip file") from error


class RecordParser:
    """Validates the lines of one file against the contract."""

    def __init__(self, cluster_id: str, entry: ManifestFile, now: datetime) -> None:
        self._cluster_id = cluster_id
        self._level = entry.level
        self._latest = now + timedelta(hours=1)
        self._start = entry.period_start
        self._end = entry.period_end

    def parse(self, line: bytes) -> Record:
        try:
            data = json.loads(line)
        except (ValueError, RecursionError) as error:
            raise InvalidRecordError("not valid JSON") from error
        if not isinstance(data, dict):
            raise InvalidRecordError("not a JSON object")

        version = data.get("schema_version")
        if not isinstance(version, str) or version.split(".")[0] != SUPPORTED_MAJOR:
            raise InvalidRecordError("unsupported schema_version")
        if data.get("cluster_id") != self._cluster_id:
            raise InvalidRecordError("cluster_id differs from the manifest")

        name = data.get("metric_name")
        metric = CATALOG.get(name) if isinstance(name, str) else None
        if metric is None:
            raise InvalidRecordError("unknown metric_name")
        if metric.level is not self._level:
            raise InvalidRecordError(f"{metric.name} does not belong in a {self._level} file")
        if data.get("unit") != metric.unit:
            raise InvalidRecordError(f"the unit of {metric.name} must be {metric.unit}")

        quality = data.get("quality")
        if quality not in ("valid", "suspect"):
            raise InvalidRecordError("quality must be valid or suspect")
        return Record(
            series=(metric.name, *_labels(data.get("labels"), metric.labels)),
            timestamp=self._timestamp(data.get("timestamp")),
            value=_value(data.get("value"), metric.unit),
            suspect=quality == "suspect",
        )

    def _timestamp(self, raw: object) -> datetime:
        if not isinstance(raw, str) or not raw.endswith("Z"):
            raise InvalidRecordError("timestamp must be UTC and end with Z")
        try:
            timestamp = datetime.fromisoformat(raw)
        except ValueError as error:
            raise InvalidRecordError("timestamp is not valid") from error
        if timestamp > self._latest:
            raise InvalidRecordError("timestamp is in the future")
        if not self._start <= timestamp < self._end:
            raise InvalidRecordError("timestamp is outside the period of the file")
        return timestamp


def _value(raw: object, unit: str) -> float:
    if isinstance(raw, bool) or not isinstance(raw, int | float):
        raise InvalidRecordError("value is not a number")
    try:
        value = float(raw)
    except OverflowError as error:
        raise InvalidRecordError("value is out of range") from error
    if not math.isfinite(value) or value < 0:
        raise InvalidRecordError("value is negative or not finite")
    if unit == "ratio" and value > 1:
        raise InvalidRecordError("ratio is greater than 1")
    return value


def _labels(raw: object, required: tuple[str, ...]) -> tuple[str, str, str, str, str, str]:
    if not isinstance(raw, dict):
        raise InvalidRecordError("labels must be an object")
    values = dict.fromkeys(LABELS, "")
    for label in required:
        value = raw.get(label)
        if (
            not isinstance(value, str)
            or not 0 < len(value) <= MAX_LABEL_LENGTHS[label]
            or not value.isprintable()
        ):
            raise InvalidRecordError(f"label {label} is missing or not valid")
        values[label] = value
    if "node" in required:
        role = raw.get("node_role", DEFAULT_NODE_ROLE)
        if role not in NODE_ROLES:
            raise InvalidRecordError(f"label node_role must be one of {', '.join(NODE_ROLES)}")
        values["node_role"] = role
    return (
        values["node"],
        values["node_role"],
        values["namespace"],
        values["workload_kind"],
        values["workload_name"],
        values["container"],
    )
