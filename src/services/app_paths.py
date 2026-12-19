"""Application data directory resolution helpers for BriskRun."""

import os
from pathlib import Path

APP_DIRECTORY_NAME = "BriskRun"
COLLECTIONS_DIRECTORY_NAME = "collections"


def get_app_data_directory() -> Path:
    """Return the per-user BriskRun data directory outside the repository.

    On Windows this resolves to ``%LOCALAPPDATA%\\BriskRun`` when available,
    falling back to ``~/AppData/Local/BriskRun``.
    """
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        return Path(local_app_data) / APP_DIRECTORY_NAME
    return Path.home() / "AppData" / "Local" / APP_DIRECTORY_NAME


def get_collections_directory(base_dir: Path | None = None) -> Path:
    """Return the local directory used to persist imported collections."""
    root = base_dir if base_dir is not None else get_app_data_directory()
    return root / COLLECTIONS_DIRECTORY_NAME
