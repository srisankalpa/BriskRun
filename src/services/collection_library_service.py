"""Local persistence service for imported Postman collections."""

from collections.abc import Sequence
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
from typing import Any

from loguru import logger
import orjson

from src.models.auth_models import AuthConfig, AuthSource, ResolvedAuth
from src.models.collection_models import (
    CollectionLoadError,
    CollectionMetadata,
    CollectionVariable,
    ImportResult,
    ImportStatus,
    StoredCollection,
)
from src.services.app_paths import get_collections_directory
from src.services.auth_resolver import (
    get_collection_auth_context,
    get_folder_auth_context,
    get_request_auth_context,
)
from src.services.collection_export_service import (
    CollectionExportError,
    apply_auth_to_document,
    apply_variables_to_document,
    export_collection_bytes,
)
from src.services.collection_reader import (
    CollectionParseError,
    parse_collection_document,
)
from src.services.collection_variable_validator import (
    VariableValidationError,
    validate_collection_variables,
)
from src.utils.atomic_file import atomic_write_bytes

INDEX_FILE_NAME = "index.json"
INDEX_SCHEMA_VERSION = 1
_SLUG_INVALID_PATTERN = re.compile(r"[^a-z0-9-]+")


class CollectionLibraryError(RuntimeError):
    """Raised when a collection cannot be read from disk, updated, or persisted."""


def _slugify(name: str) -> str:
    """Create a filesystem-safe lowercase identifier from a collection name."""
    lowered = name.strip().lower().replace(" ", "-").replace("_", "-")
    cleaned = _SLUG_INVALID_PATTERN.sub("", lowered).strip("-")
    return cleaned[:48] or "collection"


def _atomic_write(target_path: Path, data: bytes) -> None:
    """Write bytes atomically, wrapping OSError in CollectionLibraryError."""
    try:
        atomic_write_bytes(target_path, data)
    except OSError as error:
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
        "original_content_hash": metadata.original_content_hash or metadata.content_hash,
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
        original_content_hash=str(
            entry.get("original_content_hash") or entry["content_hash"]
        ),
    )


def _build_stored_collection(
    metadata: CollectionMetadata,
    raw_bytes: bytes,
) -> StoredCollection:
    """Parse raw Postman bytes into a StoredCollection preserving metadata."""
    parsed = parse_collection_document(raw_bytes, fallback_name=metadata.name)
    updated_meta = CollectionMetadata(
        collection_id=metadata.collection_id,
        name=parsed.name,
        original_filename=metadata.original_filename,
        source_path=metadata.source_path,
        schema=parsed.schema,
        imported_at=metadata.imported_at,
        content_hash=metadata.content_hash,
        request_count=parsed.request_count,
        original_content_hash=metadata.original_content_hash or metadata.content_hash,
    )
    return StoredCollection(
        metadata=updated_meta,
        folders=parsed.folders,
        requests=parsed.requests,
        description=parsed.description,
        auth=parsed.auth,
        variables=parsed.variables,
        events=parsed.events,
        info_metadata=parsed.info_metadata,
    )


class CollectionLibraryService:
    """Manage local storage, restoration, editing, export, and removal."""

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
        _atomic_write(self._index_path, serialized)

    def _collection_file_path(self, collection_id: str) -> Path:
        """Return the local working-copy JSON file path for a stored collection ID."""
        return self._storage_dir / f"{collection_id}.json"

    def working_collection_path(self, collection_id: str) -> Path:
        """Return the editable working-copy path for a collection."""
        return self._collection_file_path(collection_id)

    def original_collection_path(self, collection_id: str) -> Path:
        """Return the immutable original baseline path for a collection."""
        return self._storage_dir / f"{collection_id}.original.json"

    def has_original_copy(self, collection_id: str) -> bool:
        """Return True when an immutable original baseline copy exists."""
        return self.original_collection_path(collection_id).is_file()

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

    def _load_single(self, metadata: CollectionMetadata) -> StoredCollection:
        """Load and parse one persisted collection JSON file."""
        file_path = self._collection_file_path(metadata.collection_id)
        if not file_path.is_file():
            raise FileNotFoundError(
                f"Saved file '{file_path.name}' is missing from local storage."
            )
        return _build_stored_collection(metadata, file_path.read_bytes())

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
            parsed = parse_collection_document(raw_bytes, fallback_name=source_path.stem)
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
                    message=f"'{parsed.name}' is already in your local library.",
                )
            except (OSError, CollectionParseError):
                logger.warning(
                    "Existing duplicate '{}' could not be read; repairing local copy.",
                    duplicate_id,
                )

        collection_id = (
            duplicate_id
            if duplicate_id is not None
            else self._build_collection_id(parsed.name, content_hash, existing)
        )
        status = (
            ImportStatus.REPLACED
            if duplicate_id is not None
            else ImportStatus.IMPORTED
        )
        metadata = CollectionMetadata(
            collection_id=collection_id,
            name=parsed.name,
            original_filename=source_path.name,
            source_path=str(source_path),
            schema=parsed.schema,
            imported_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            content_hash=content_hash,
            request_count=parsed.request_count,
            original_content_hash=content_hash,
        )

        # Persist immutable original baseline and editable working copy separately.
        _atomic_write(self.original_collection_path(collection_id), raw_bytes)
        _atomic_write(self._collection_file_path(collection_id), raw_bytes)
        existing[collection_id] = _metadata_to_dict(metadata)
        self._write_index(existing)

        logger.info(
            "Saved collection '{}' ({} requests) from '{}' into local library.",
            parsed.name,
            parsed.request_count,
            source_path.name,
        )
        stored = StoredCollection(
            metadata=metadata,
            folders=parsed.folders,
            requests=parsed.requests,
            description=parsed.description,
            auth=parsed.auth,
            variables=parsed.variables,
            events=parsed.events,
            info_metadata=parsed.info_metadata,
        )
        action_word = "Updated" if status == ImportStatus.REPLACED else "Imported"
        return ImportResult(
            status=status,
            collection=stored,
            message=f"{action_word} '{parsed.name}' ({parsed.request_count} requests).",
        )

    def update_collection_variables(
        self,
        collection_id: str,
        variables: Sequence[CollectionVariable],
    ) -> StoredCollection:
        """Validate and atomically save collection variable edits locally."""
        validated = validate_collection_variables(variables)
        entries = self._read_index()
        if collection_id not in entries:
            raise CollectionLibraryError(
                f"Collection '{collection_id}' was not found in the local library."
            )

        metadata = _metadata_from_dict(entries[collection_id])
        stored_path = self._collection_file_path(collection_id)
        try:
            raw_document = orjson.loads(stored_path.read_bytes())
        except (OSError, orjson.JSONDecodeError) as error:
            raise CollectionLibraryError(
                f"Could not read saved collection '{metadata.name}': {error}"
            ) from error

        if not isinstance(raw_document, dict):
            raise CollectionLibraryError(
                f"Saved collection '{metadata.name}' has an invalid structure."
            )

        updated_document = apply_variables_to_document(raw_document, validated)
        updated_bytes = orjson.dumps(updated_document, option=orjson.OPT_INDENT_2)
        new_hash = hashlib.sha256(updated_bytes).hexdigest()

        _atomic_write(stored_path, updated_bytes)
        updated_meta = CollectionMetadata(
            collection_id=metadata.collection_id,
            name=metadata.name,
            original_filename=metadata.original_filename,
            source_path=metadata.source_path,
            schema=metadata.schema,
            imported_at=metadata.imported_at,
            content_hash=new_hash,
            request_count=metadata.request_count,
            original_content_hash=metadata.original_content_hash or metadata.content_hash,
        )
        entries[collection_id] = _metadata_to_dict(updated_meta)
        self._write_index(entries)

        logger.info(
            "Updated {} variable(s) for collection '{}'.",
            len(validated),
            metadata.name,
        )
        return _build_stored_collection(updated_meta, updated_bytes)

    def load_auth_context(
        self,
        collection_id: str,
        scope: AuthSource,
        target_id: str = "",
    ) -> tuple[AuthConfig | None, ResolvedAuth]:
        """Load direct and effective auth for a collection, folder, or request."""
        entries = self._read_index()
        if collection_id not in entries:
            raise CollectionLibraryError(
                f"Collection '{collection_id}' was not found in the local library."
            )
        stored_path = self._collection_file_path(collection_id)
        try:
            raw_document = orjson.loads(stored_path.read_bytes())
        except (OSError, orjson.JSONDecodeError) as error:
            raise CollectionLibraryError(
                f"Could not read saved collection: {error}"
            ) from error
        if not isinstance(raw_document, dict):
            raise CollectionLibraryError("Saved collection has an invalid structure.")

        try:
            if scope == AuthSource.COLLECTION:
                return get_collection_auth_context(raw_document)
            if scope == AuthSource.FOLDER:
                return get_folder_auth_context(raw_document, target_id)
            if scope == AuthSource.REQUEST:
                return get_request_auth_context(raw_document, target_id)
        except (LookupError, ValueError) as error:
            raise CollectionLibraryError(str(error)) from error

        raise CollectionLibraryError(f"Unsupported authentication scope: '{scope.value}'.")

    def update_auth(
        self,
        collection_id: str,
        scope: AuthSource,
        auth_config: AuthConfig | None,
        target_id: str = "",
    ) -> StoredCollection:
        """Atomically update authentication on the working collection only.

        Never modifies the immutable ``.original.json`` baseline or external
        source file, and never logs credential values.
        """
        entries = self._read_index()
        if collection_id not in entries:
            raise CollectionLibraryError(
                f"Collection '{collection_id}' was not found in the local library."
            )

        metadata = _metadata_from_dict(entries[collection_id])
        stored_path = self._collection_file_path(collection_id)
        try:
            raw_document = orjson.loads(stored_path.read_bytes())
        except (OSError, orjson.JSONDecodeError) as error:
            raise CollectionLibraryError(
                f"Could not read saved collection '{metadata.name}': {error}"
            ) from error
        if not isinstance(raw_document, dict):
            raise CollectionLibraryError(
                f"Saved collection '{metadata.name}' has an invalid structure."
            )

        try:
            updated_document = apply_auth_to_document(
                raw_document,
                auth_config,
                scope=scope,
                target_id=target_id,
            )
        except CollectionExportError as error:
            raise CollectionLibraryError(str(error)) from error

        updated_bytes = orjson.dumps(updated_document, option=orjson.OPT_INDENT_2)
        new_hash = hashlib.sha256(updated_bytes).hexdigest()

        _atomic_write(stored_path, updated_bytes)
        updated_meta = CollectionMetadata(
            collection_id=metadata.collection_id,
            name=metadata.name,
            original_filename=metadata.original_filename,
            source_path=metadata.source_path,
            schema=metadata.schema,
            imported_at=metadata.imported_at,
            content_hash=new_hash,
            request_count=metadata.request_count,
            original_content_hash=metadata.original_content_hash or metadata.content_hash,
        )
        entries[collection_id] = _metadata_to_dict(updated_meta)
        self._write_index(entries)

        auth_label = "inherit" if auth_config is None else auth_config.raw_type
        logger.info(
            "Updated {} authentication (type='{}') for collection '{}'.",
            scope.value,
            auth_label,
            metadata.name,
        )
        return _build_stored_collection(updated_meta, updated_bytes)

    def export_collection(self, collection_id: str, output_path: Path) -> Path:
        """Export a persisted Postman Collection v2.1 JSON file without modifying source."""
        entries = self._read_index()
        if collection_id not in entries:
            raise CollectionLibraryError(
                f"Collection '{collection_id}' was not found in the local library."
            )

        metadata = _metadata_from_dict(entries[collection_id])
        stored_path = self._collection_file_path(collection_id)
        try:
            raw_bytes = stored_path.read_bytes()
        except OSError as error:
            raise CollectionLibraryError(
                f"Could not read saved collection '{metadata.name}': {error}"
            ) from error

        source_path = Path(metadata.source_path) if metadata.source_path else None
        try:
            export_collection_bytes(raw_bytes, output_path, source_path=source_path)
        except CollectionExportError as error:
            raise CollectionLibraryError(str(error)) from error

        logger.info(
            "Exported collection '{}' to '{}'.",
            metadata.name,
            output_path.name,
        )
        return output_path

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
        self.original_collection_path(collection_id).unlink(missing_ok=True)
        logger.info("Removed collection '{}' from local library.", removed_name)
        return True
