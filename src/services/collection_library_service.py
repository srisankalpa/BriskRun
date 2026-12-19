"""Local persistence service for imported Postman collections."""

from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import re
import tempfile
from typing import Any

from loguru import logger
import orjson

from src.models.collection_models import (
    CollectionLoadError,
    CollectionMetadata,
    ImportResult,
    ImportStatus,
    StoredCollection,
)
from src.services.app_paths import get_collections_directory
from src.services.collection_reader import CollectionParseError, parse_collection_bytes

INDEX_FILE_NAME = "index.json"
INDEX_SCHEMA_VERSION = 1
_SLUG_INVALID_PATTERN = re.compile(r"[^a-z0-9-]+")


class CollectionLibraryError(RuntimeError):
    """Raised when a collection cannot be read from disk or persisted locally."""


def _slugify(name: str) -> str:
    """Create a filesystem-safe lowercase identifier from a collection name."""
    lowered = name.strip().lower().replace(" ", "-").replace("_", "-")
    cleaned = _SLUG_INVALID_PATTERN.sub("", lowered).strip("-")
    return cleaned[:48] or "collection"


def _atomic_write_bytes(target_path: Path, data: bytes) -> None:
    """Atomically write bytes to target_path using a sibling temp file."""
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
    except OSError as error:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise CollectionLibraryError(
            f"Failed to save file '{target_path.name}': {error}"
        ) from error


def _metadata_to_dict(metadata: CollectionMetadata) -> dict[str, Any]:
    """Serialize CollectionMetadata to a JSON-compatible dictionary."""
    return {
        "collection_id": metadata.collection_id,
        "name": metadata.name,
        "original_filename": metadata.original_filename,
        "source_path": metadata.source_path,
        "schema": metadata.schema,
        "imported_at": metadata.imported_at,
        "content_hash": metadata.content_hash,
        "request_count": metadata.request_count,
    }


def _metadata_from_dict(entry: dict[str, Any]) -> CollectionMetadata:
    """Deserialize CollectionMetadata from an index entry dictionary."""
    required_keys = ("collection_id", "name", "original_filename", "content_hash")
    for key in required_keys:
        if not isinstance(entry.get(key), str) or not entry[key]:
            raise ValueError(f"Index entry missing valid '{key}'.")

    return CollectionMetadata(
        collection_id=entry["collection_id"],
        name=entry["name"],
        original_filename=entry["original_filename"],
        source_path=str(entry.get("source_path") or ""),
        schema=str(entry.get("schema") or ""),
        imported_at=str(entry.get("imported_at") or ""),
        content_hash=entry["content_hash"],
        request_count=int(entry.get("request_count") or 0),
    )


class CollectionLibraryService:
    """Manage local storage, restoration, and removal of Postman collections."""

    def __init__(self, storage_directory: Path | None = None) -> None:
        """Initialize the library backed by storage_directory or %LOCALAPPDATA%."""
        self._storage_dir = (
            storage_directory
            if storage_directory is not None
            else get_collections_directory()
        )
        self._index_path = self._storage_dir / INDEX_FILE_NAME

    @property
    def storage_directory(self) -> Path:
        """Return the directory where persisted collections are stored."""
        return self._storage_dir

    def _read_index(self) -> dict[str, dict[str, Any]]:
        """Read the persisted collection metadata index."""
        if not self._index_path.exists():
            return {}
        try:
            raw = self._index_path.read_bytes()
            payload = orjson.loads(raw)
        except (OSError, orjson.JSONDecodeError) as error:
            raise CollectionLibraryError(
                f"Collection index '{self._index_path.name}' is unreadable or corrupted: {error}"
            ) from error

        collections = payload.get("collections") if isinstance(payload, dict) else None
        if not isinstance(collections, dict):
            raise CollectionLibraryError(
                f"Collection index '{self._index_path.name}' has an invalid format."
            )
        return collections

    def _write_index(self, entries: dict[str, dict[str, Any]]) -> None:
        """Persist the metadata index atomically."""
        payload = {
            "version": INDEX_SCHEMA_VERSION,
            "collections": entries,
        }
        serialized = orjson.dumps(payload, option=orjson.OPT_INDENT_2)
        _atomic_write_bytes(self._index_path, serialized)

    def _collection_file_path(self, collection_id: str) -> Path:
        """Return the local JSON file path for a stored collection ID."""
        return self._storage_dir / f"{collection_id}.json"

    def _build_collection_id(
        self,
        name: str,
        content_hash: str,
        existing: dict[str, dict[str, Any]],
    ) -> str:
        """Generate a stable unique identifier for a newly imported collection."""
        slug = _slugify(name)
        candidate = f"{slug}-{content_hash[:8]}"
        if candidate not in existing:
            return candidate
        counter = 2
        while f"{candidate}-{counter}" in existing:
            counter += 1
        return f"{candidate}-{counter}"

    def _find_duplicate_id(
        self,
        content_hash: str,
        existing: dict[str, dict[str, Any]],
    ) -> str | None:
        """Return the ID of an already-stored collection with matching content."""
        for collection_id, entry in existing.items():
            if isinstance(entry, dict) and entry.get("content_hash") == content_hash:
                return collection_id
        return None

    def _load_single(
        self,
        metadata: CollectionMetadata,
    ) -> StoredCollection:
        """Load and parse one persisted collection JSON file."""
        file_path = self._collection_file_path(metadata.collection_id)
        if not file_path.is_file():
            raise FileNotFoundError(
                f"Saved file '{file_path.name}' is missing from local storage."
            )
        raw_bytes = file_path.read_bytes()
        name, schema, folders, requests, request_count = parse_collection_bytes(
            raw_bytes,
            fallback_name=metadata.name,
        )
        updated_meta = CollectionMetadata(
            collection_id=metadata.collection_id,
            name=name,
            original_filename=metadata.original_filename,
            source_path=metadata.source_path,
            schema=schema,
            imported_at=metadata.imported_at,
            content_hash=metadata.content_hash,
            request_count=request_count,
        )
        return StoredCollection(
            metadata=updated_meta,
            folders=folders,
            requests=requests,
        )

    def import_collection(
        self,
        source_path: Path,
        replace_duplicate: bool = False,
    ) -> ImportResult:
        """Import and persist a Postman Collection JSON file locally."""
        if not source_path.is_file():
            raise CollectionLibraryError(f"Collection file not found: '{source_path}'.")

        try:
            raw_bytes = source_path.read_bytes()
        except OSError as error:
            raise CollectionLibraryError(
                f"Unable to read '{source_path.name}': {error}"
            ) from error

        try:
            name, schema, folders, requests, request_count = parse_collection_bytes(
                raw_bytes,
                fallback_name=source_path.stem,
            )
        except CollectionParseError as error:
            raise CollectionLibraryError(str(error)) from error

        content_hash = hashlib.sha256(raw_bytes).hexdigest()
        existing = self._read_index()
        duplicate_id = self._find_duplicate_id(content_hash, existing)

        if duplicate_id is not None and not replace_duplicate:
            dup_meta = _metadata_from_dict(existing[duplicate_id])
            try:
                stored = self._load_single(dup_meta)
                logger.info(
                    "Skipped duplicate collection import '{}' (matches '{}')",
                    source_path.name,
                    dup_meta.name,
                )
                return ImportResult(
                    status=ImportStatus.DUPLICATE_SKIPPED,
                    collection=stored,
                    message=f"'{name}' is already in your local library.",
                )
            except (OSError, CollectionParseError):
                # Stored copy was missing/corrupted, so fall through and repair it.
                logger.warning(
                    "Existing duplicate '{}' could not be read; repairing local copy.",
                    duplicate_id,
                )

        collection_id = (
            duplicate_id
            if duplicate_id is not None
            else self._build_collection_id(name, content_hash, existing)
        )
        status = (
            ImportStatus.REPLACED
            if duplicate_id is not None
            else ImportStatus.IMPORTED
        )
        metadata = CollectionMetadata(
            collection_id=collection_id,
            name=name,
            original_filename=source_path.name,
            source_path=str(source_path),
            schema=schema,
            imported_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            content_hash=content_hash,
            request_count=request_count,
        )

        _atomic_write_bytes(self._collection_file_path(collection_id), raw_bytes)
        existing[collection_id] = _metadata_to_dict(metadata)
        self._write_index(existing)

        logger.info(
            "Saved collection '{}' ({} requests) from '{}' into local library.",
            name,
            request_count,
            source_path.name,
        )
        stored = StoredCollection(
            metadata=metadata,
            folders=folders,
            requests=requests,
        )
        action_word = "Updated" if status == ImportStatus.REPLACED else "Imported"
        return ImportResult(
            status=status,
            collection=stored,
            message=f"{action_word} '{name}' ({request_count} requests).",
        )

    def load_all_collections(
        self,
    ) -> tuple[list[StoredCollection], list[CollectionLoadError]]:
        """Restore all persisted collections, isolating missing or corrupt entries."""
        loaded: list[StoredCollection] = []
        errors: list[CollectionLoadError] = []

        try:
            entries = self._read_index()
        except CollectionLibraryError as error:
            logger.error("Failed to read collection library index: {}", error)
            errors.append(
                CollectionLoadError(
                    collection_id="index",
                    filename=INDEX_FILE_NAME,
                    reason=str(error),
                )
            )
            return loaded, errors

        for collection_id, raw_entry in entries.items():
            try:
                if not isinstance(raw_entry, dict):
                    raise ValueError("Invalid metadata entry format.")
                metadata = _metadata_from_dict(raw_entry)
                loaded.append(self._load_single(metadata))
            except (OSError, ValueError, CollectionParseError) as error:
                filename = (
                    str(raw_entry.get("original_filename") or f"{collection_id}.json")
                    if isinstance(raw_entry, dict)
                    else f"{collection_id}.json"
                )
                logger.warning(
                    "Could not restore collection '{}' ({}): {}",
                    collection_id,
                    filename,
                    error,
                )
                errors.append(
                    CollectionLoadError(
                        collection_id=collection_id,
                        filename=filename,
                        reason=str(error),
                    )
                )

        loaded.sort(key=lambda item: item.metadata.name.lower())
        logger.info(
            "Restored {} collection(s) from local library ({} error(s)).",
            len(loaded),
            len(errors),
        )
        return loaded, errors

    def remove_collection(self, collection_id: str) -> bool:
        """Remove a collection's metadata and saved JSON file from local storage."""
        entries = self._read_index()
        if collection_id not in entries:
            return False

        removed_name = str(entries[collection_id].get("name") or collection_id)
        del entries[collection_id]
        self._write_index(entries)

        self._collection_file_path(collection_id).unlink(missing_ok=True)
        logger.info("Removed collection '{}' from local library.", removed_name)
        return True
