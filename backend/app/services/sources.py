"""Inspection of data folders. Reads manifests only, never metric values."""

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import InvalidInputError
from app.ingestion.paths import PathError, normalize_folder_path, resolve_inside
from app.ingestion.reader import BatchRejectedError, parse_manifest, read_manifest
from app.models import Cluster, ImportBatch, SourceType
from app.schemas.cluster import Folder, FolderListing, SourceCheck

# Two years of hourly batches. Beyond, the newest are read, so the end of the data is right.
MAX_MANIFESTS = 20_000
MAX_FOLDERS = 500


def check_source(session: Session, settings: Settings, cluster: Cluster) -> SourceCheck:
    if SourceType(cluster.source_type).is_synthetic:
        return SourceCheck(
            ok=True, message="This cluster uses the synthetic data generator and needs no folder."
        )
    try:
        path = normalize_folder_path(cluster.folder_path or "", settings.import_dir)
        folder = resolve_inside(settings.import_dir, Path(path))
        manifests = sorted((folder / "manifests").glob("*.json"))
        next(folder.iterdir(), None)  # raises when the folder is not readable
    except PathError as error:
        return SourceCheck(ok=False, message=str(error), folder_path=cluster.folder_path)
    except OSError:
        return SourceCheck(
            ok=False,
            message="The folder exists but cannot be read. Check its permissions.",
            folder_path=cluster.folder_path,
        )

    known = set(
        session.scalars(select(ImportBatch.batch_id).where(ImportBatch.cluster_id == cluster.id))
    )
    result = SourceCheck(
        ok=True,
        message="",
        folder_path=path,
        batches_found=len(manifests),
        batches_new=sum(manifest.stem not in known for manifest in manifests),
    )
    starts, ends = [], []
    for manifest_path in manifests[-MAX_MANIFESTS:]:
        try:
            manifest = parse_manifest(read_manifest(manifest_path, folder))
        except BatchRejectedError:
            result.unreadable_manifests += 1
            continue
        result.files_found += len(manifest.files)
        starts += [file.period_start for file in manifest.files]
        ends += [file.period_end for file in manifest.files]
    if starts:
        result.first_timestamp, result.last_timestamp = min(starts), max(ends)
    if not manifests:
        result.message = "The folder is readable, but it has no batch manifests yet."
    elif len(manifests) > MAX_MANIFESTS:
        result.message = (
            f"The folder is readable. Only the newest {MAX_MANIFESTS} batches were inspected."
        )
    elif result.batches_new:
        result.message = f"The folder is readable and has {result.batches_new} new batches."
    else:
        result.message = "The folder is readable. Every batch in it was already processed."
    return result


def list_folders(settings: Settings, raw_path: str | None) -> FolderListing:
    root = settings.import_dir
    try:
        path = Path(normalize_folder_path(raw_path, root)) if raw_path else root
        folder = resolve_inside(root, path)
        entries = sorted(entry for entry in folder.iterdir() if not entry.name.startswith("."))
    except PathError as error:
        raise InvalidInputError(str(error)) from error
    except OSError as error:
        raise InvalidInputError("The folder cannot be read.") from error
    folders = [
        Folder(
            name=entry.name,
            path=(path / entry.name).as_posix(),
            has_batches=(entry / "manifests").is_dir(),
        )
        for entry in entries
        if entry.is_dir() and not entry.is_symlink()
    ]
    return FolderListing(
        root=root.as_posix(),
        path=path.as_posix(),
        folders=folders[:MAX_FOLDERS],
        truncated=len(folders) > MAX_FOLDERS,
    )
