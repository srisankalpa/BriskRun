"""Lossless Postman Collection v2.1 variable patching and export helpers."""

from collections.abc import Sequence
import copy
from pathlib import Path
import re
from typing import Any

from src.models.collection_models import CollectionVariable
from src.utils.atomic_file import atomic_write_bytes

_FILENAME_INVALID_PATTERN = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


class CollectionExportError(RuntimeError):
    """Raised when exporting a modified Postman collection fails or is unsafe."""


def default_export_filename(collection_name: str) -> str:
    """Build a safe default Postman Collection v2.1 export filename."""
    cleaned = _FILENAME_INVALID_PATTERN.sub("_", collection_name.strip())
    cleaned = cleaned.strip(". ").replace(" ", "_")
    base_name = cleaned[:80] or "collection"
    if base_name.lower().endswith(".postman_collection"):
        return f"{base_name}.json"
    return f"{base_name}.postman_collection.json"


def _serialize_variable(
    variable: CollectionVariable,
    original_entry: dict[str, Any] | None,
) -> dict[str, Any]:
    """Serialize a CollectionVariable while preserving unknown Postman keys."""
    entry = copy.deepcopy(original_entry) if original_entry is not None else {}
    entry["key"] = variable.key
    entry["value"] = variable.value
    entry["type"] = variable.var_type or "string"

    if variable.description or "description" in entry:
        entry["description"] = variable.description

    if variable.current_value is not None:
        cur_key = "current_value" if "current_value" in entry else "currentValue"
        entry[cur_key] = variable.current_value
    elif "currentValue" in entry:
        del entry["currentValue"]
    elif "current_value" in entry:
        del entry["current_value"]

    # Preserve whichever enablement field the original collection used, and
    # write standard Postman v2.1 "disabled" for newly created variables.
    if original_entry is not None and "enabled" in original_entry:
        entry["enabled"] = variable.enabled
        if "disabled" in original_entry or not variable.enabled:
            entry["disabled"] = not variable.enabled
    else:
        entry["disabled"] = not variable.enabled

    return entry


def apply_variables_to_document(
    raw_document: dict[str, Any],
    variables: Sequence[CollectionVariable],
) -> dict[str, Any]:
    """Return a copy of raw_document with only its collection variables updated."""
    updated = copy.deepcopy(raw_document)
    original_list = (
        updated.get("variable") if isinstance(updated.get("variable"), list) else []
    )

    used_indices: set[int] = set()
    serialized_variables: list[dict[str, Any]] = []

    for variable in variables:
        original_entry: dict[str, Any] | None = None
        src_idx = variable.source_index
        if (
            src_idx is not None
            and 0 <= src_idx < len(original_list)
            and src_idx not in used_indices
            and isinstance(original_list[src_idx], dict)
        ):
            original_entry = original_list[src_idx]
            used_indices.add(src_idx)
        else:
            for idx, candidate in enumerate(original_list):
                if (
                    idx not in used_indices
                    and isinstance(candidate, dict)
                    and candidate.get("key") == variable.key
                ):
                    original_entry = candidate
                    used_indices.add(idx)
                    break

        serialized_variables.append(_serialize_variable(variable, original_entry))

    updated["variable"] = serialized_variables
    return updated


def export_collection_bytes(
    raw_bytes: bytes,
    output_path: Path,
    source_path: Path | None = None,
) -> Path:
    """Write collection JSON bytes to output_path without overwriting source_path."""
    if source_path is not None and source_path.as_posix().strip():
        if output_path.resolve() == source_path.resolve():
            raise CollectionExportError(
                "Choose a different filename to avoid overwriting the original imported collection."
            )
    try:
        atomic_write_bytes(output_path, raw_bytes)
    except OSError as error:
        raise CollectionExportError(
            f"Could not export collection to '{output_path.name}': {error}"
        ) from error
    return output_path
