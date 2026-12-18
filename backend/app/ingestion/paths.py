"""Resolves user-supplied folder paths without leaving the mounted root."""

import re
from pathlib import Path, PurePosixPath


class PathError(ValueError):
    """The message is shown to the user."""


def normalize_folder_path(raw: str, root: Path) -> str:
    """Check the text of a path and return it as an absolute container path below root.

    Does not touch the filesystem: a folder may be configured before it exists.
    """
    value = raw.strip()
    base = PurePosixPath(root.as_posix())
    if re.match(r"^[A-Za-z]:", value) or "\\" in value:
        raise PathError(
            f"This is a Windows path. OPIP runs in a container, where the host folder set as "
            f"OPIP_IMPORT_ROOT in .env appears as {base}. Enter a path below {base}, "
            f"for example {base}/my-cluster."
        )
    if not value or not value.isprintable() or len(value) > 1000:
        raise PathError("Enter a folder path.")
    path = PurePosixPath(value)
    if ".." in path.parts:
        raise PathError("The path must not contain '..'.")
    full = path if path.is_absolute() else base / path
    if full == base or not full.is_relative_to(base):
        raise PathError(f"The folder must be below {base}.")
    return str(full)


def resolve_inside(root: Path, path: Path) -> Path:
    """Return the real location of an existing path, following symlinks, if it is inside root."""
    try:
        real_root = root.resolve(strict=True)
    except OSError as error:
        raise PathError(
            f"{root} is not available in the container. Check OPIP_IMPORT_ROOT in .env "
            "and restart with 'docker compose up -d'."
        ) from error
    try:
        real = path.resolve(strict=True)
    except (OSError, RuntimeError, ValueError) as error:  # missing, symlink loop, odd bytes
        raise PathError(
            f"{path} does not exist in the container. Create the folder below the host folder "
            f"that is mounted as {root} (OPIP_IMPORT_ROOT in .env)."
        ) from error
    if not real.is_relative_to(real_root):
        raise PathError("The path leads outside the allowed folder.")
    return real
