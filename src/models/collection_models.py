"""Data models for local Postman collections, variables, and CSV previews."""

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


class HttpMethod(str, Enum):
    """Supported HTTP method indicators for collection requests."""

    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"
    HEAD = "HEAD"
    OPTIONS = "OPTIONS"
    OTHER = "OTHER"

    @classmethod
    def from_raw(cls, raw_method: str | None) -> "HttpMethod":
        """Normalize a raw HTTP method string into an HttpMethod enum value."""
        if not raw_method:
            return cls.GET
        normalized = raw_method.strip().upper()
        try:
            return cls(normalized)
        except ValueError:
            return cls.OTHER


@dataclass(frozen=True)
class KeyValuePair:
    """Read-only representation of a request query parameter or header."""

    key: str
    value: str
    description: str = ""
    disabled: bool = False


@dataclass(frozen=True)
class AuthSummary:
    """Display-safe authentication summary for a collection, folder, or request."""

    auth_type: str = "inherit"
    details: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class EventSummary:
    """Read-only summary of a Postman event/script block."""

    listen: str
    script_type: str = "text/javascript"
    exec_lines: tuple[str, ...] = ()
    disabled: bool = False


@dataclass(frozen=True)
class CollectionVariable:
    """Editable Postman Collection v2.1 variable model."""

    key: str
    value: str = ""
    var_type: str = "string"
    description: str = ""
    enabled: bool = True
    current_value: str | None = None
    source_index: int | None = None


@dataclass(frozen=True)
class RequestSummary:
    """Display model for an individual Postman request."""

    id: str
    name: str
    method: HttpMethod
    url: str
    params: tuple[KeyValuePair, ...] = ()
    headers: tuple[KeyValuePair, ...] = ()
    auth: AuthSummary = field(default_factory=AuthSummary)
    body_mode: str = "none"
    body_content: str = ""
    description: str = ""
    events: tuple[EventSummary, ...] = ()


@dataclass(frozen=True)
class FolderNode:
    """Display model for a Postman collection folder."""

    name: str
    folders: tuple["FolderNode", ...] = ()
    requests: tuple[RequestSummary, ...] = ()
    description: str = ""
    auth: AuthSummary = field(default_factory=AuthSummary)
    events: tuple[EventSummary, ...] = ()
    id: str = ""


@dataclass(frozen=True)
class CollectionMetadata:
    """Metadata stored locally for an imported Postman collection."""

    collection_id: str
    name: str
    original_filename: str
    source_path: str
    schema: str
    imported_at: str
    content_hash: str
    request_count: int
    original_content_hash: str = ""


@dataclass(frozen=True)
class StoredCollection:
    """A persisted Postman collection with parsed display hierarchy."""

    metadata: CollectionMetadata
    folders: tuple[FolderNode, ...] = ()
    requests: tuple[RequestSummary, ...] = ()
    description: str = ""
    auth: AuthSummary = field(default_factory=AuthSummary)
    variables: tuple[CollectionVariable, ...] = ()
    events: tuple[EventSummary, ...] = ()
    info_metadata: tuple[tuple[str, str], ...] = ()


class ImportStatus(str, Enum):
    """Outcome status for importing a collection into the local library."""

    IMPORTED = "imported"
    DUPLICATE_SKIPPED = "duplicate_skipped"
    REPLACED = "replaced"


@dataclass(frozen=True)
class ImportResult:
    """Result returned after attempting to import a Postman collection."""

    status: ImportStatus
    collection: StoredCollection
    message: str


@dataclass(frozen=True)
class CollectionLoadError:
    """Describes a persisted collection entry that could not be restored."""

    collection_id: str
    filename: str
    reason: str


@dataclass(frozen=True)
class CsvPreview:
    """Lightweight preview and validation summary of a selected CSV file."""

    file_path: Path
    filename: str
    is_valid: bool
    status_message: str
    columns: tuple[str, ...] = ()
    rows: tuple[tuple[str, ...], ...] = ()
    row_count: int = 0
    column_count: int = 0
