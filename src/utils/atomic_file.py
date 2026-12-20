"""Atomic file writing utility to protect persisted JSON files from corruption."""

import os
from pathlib import Path
import tempfile


def atomic_write_bytes(target_path: Path, data: bytes) -> None:
    """Atomically write bytes to target_path using a sibling temporary file."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=target_path.parent,
            prefix=f".{target_path.stem}-",
            suffix=".tmp",
            delete=False,
        ) as temp_file:
            tmp_path = Path(temp_file.name)
            temp_file.write(data)
            temp_file.flush()
            os.fsync(temp_file.fileno())
        os.replace(tmp_path, target_path)
    except OSError:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise
