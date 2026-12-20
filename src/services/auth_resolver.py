"""Postman Collection v2.1 authentication parsing and inheritance resolution."""

from collections.abc import Mapping, Sequence
import copy
from typing import Any

from src.models.auth_models import (
    AuthConfig,
    AuthParameter,
    AuthSource,
    AuthType,
    ResolvedAuth,
)


def parse_auth_config(raw_auth: Any) -> tuple[AuthConfig | None, tuple[str, ...]]:
    """Parse a raw Postman auth object without mutating it or leaking secrets.

    Returns:
        ``(AuthConfig, warnings)`` when an auth configuration is present, or
        ``(None, warnings)`` when authentication should inherit from the parent.
    """
    if raw_auth is None:
        return None, ()

    if not isinstance(raw_auth, Mapping):
        return None, ("Ignored malformed authentication configuration (expected object).",)

    raw_type_value = raw_auth.get("type")
    if not isinstance(raw_type_value, str) or not raw_type_value.strip():
        return None, ("Ignored authentication configuration missing a valid 'type'.",)

    raw_type = raw_type_value.strip().lower()
    auth_type = AuthType.from_raw(raw_type)
    warnings: list[str] = []
    parameters: list[AuthParameter] = []
    extra_properties: list[tuple[str, Any]] = []

    raw_block = raw_auth.get(raw_type)
    if isinstance(raw_block, list):
        for entry in raw_block:
            if not isinstance(entry, Mapping):
                warnings.append(
                    f"Ignored malformed parameter entry in '{raw_type}' auth block."
                )
                continue
            key = "" if entry.get("key") is None else str(entry.get("key"))
            value = copy.deepcopy(entry.get("value", ""))
            param_type = str(entry.get("type") or "string").strip() or "string"
            entry_extra = tuple(
                (str(k), copy.deepcopy(v))
                for k, v in entry.items()
                if k not in {"key", "value", "type"}
            )
            parameters.append(
                AuthParameter(
                    key=key,
                    value=value,
                    param_type=param_type,
                    extra=entry_extra,
                )
            )
    elif raw_block is not None:
        # Preserve non-list auth payloads (e.g., unsupported formats) verbatim.
        extra_properties.append((raw_type, copy.deepcopy(raw_block)))
        warnings.append(
            f"Preserved non-standard '{raw_type}' auth payload without normalizing."
        )

    for prop_key, prop_val in raw_auth.items():
        if prop_key == "type" or (prop_key == raw_type and isinstance(raw_block, list)):
            continue
        if prop_key == raw_type and raw_block is not None:
            continue
        extra_properties.append((str(prop_key), copy.deepcopy(prop_val)))

    config = AuthConfig(
        auth_type=auth_type,
        raw_type=raw_type,
        parameters=tuple(parameters),
        extra_properties=tuple(extra_properties),
        has_block=isinstance(raw_block, list),
    )
    return config, tuple(warnings)


def resolve_auth(
    request_auth: Any = None,
    parent_folders: Sequence[tuple[str, Any]] = (),
    collection_auth: Any = None,
    *,
    request_name: str = "",
    collection_name: str = "",
) -> ResolvedAuth:
    """Resolve effective authentication following Postman v2.1 inheritance order.

    Order:
        1. Request-level authentication.
        2. Nearest parent folder, then higher-level parent folders.
        3. Collection-level authentication.
        4. No authentication (``AuthSource.NONE``).

    Args:
        request_auth: Raw Postman ``auth`` dict or ``None`` for the request.
        parent_folders: ``(folder_name, raw_auth)`` pairs ordered from outermost
            parent folder to nearest parent folder.
        collection_auth: Raw Postman ``auth`` dict or ``None`` for the collection.
        request_name: Display name of the request (used in ``source_name``).
        collection_name: Display name of the collection (used in ``source_name``).
    """
    warnings: list[str] = []

    candidates: list[tuple[AuthSource, str, Any]] = [
        (AuthSource.REQUEST, request_name, request_auth),
    ]
    for folder_name, folder_auth in reversed(parent_folders):
        candidates.append((AuthSource.FOLDER, folder_name, folder_auth))
    candidates.append((AuthSource.COLLECTION, collection_name, collection_auth))

    for source, source_name, raw_auth in candidates:
        config, level_warnings = parse_auth_config(raw_auth)
        warnings.extend(level_warnings)
        if config is None or config.is_inherit:
            continue
        return ResolvedAuth(
            config=config,
            source=source,
            source_name=source_name,
            explicit_noauth=config.is_explicit_noauth,
            warnings=tuple(warnings),
        )

    return ResolvedAuth(
        config=AuthConfig(auth_type=AuthType.NO_AUTH, raw_type="noauth"),
        source=AuthSource.NONE,
        source_name="",
        explicit_noauth=False,
        warnings=tuple(warnings),
    )


def resolve_request_auth_from_document(
    document: Mapping[str, Any],
    request_id: str,
) -> ResolvedAuth:
    """Resolve effective auth for a request ID inside a raw Postman Collection dict.

    Uses the slash-delimited positional IDs assigned by ``collection_reader``
    (for example ``"0"`` or ``"0/1/2"``). Never mutates ``document``.
    """
    if not isinstance(document, Mapping):
        raise ValueError("Collection document must be a JSON object.")

    indices = _parse_request_id(request_id)
    items = document.get("item")
    if not isinstance(items, list):
        raise LookupError(f"Request '{request_id}' could not be located.")

    info = document.get("info")
    collection_name = (
        str(info.get("name") or "") if isinstance(info, Mapping) else ""
    )
    parent_folders: list[tuple[str, Any]] = []
    current_items: list[Any] = items

    for depth, idx in enumerate(indices):
        if idx < 0 or idx >= len(current_items):
            raise LookupError(f"Request '{request_id}' was not found in collection.")
        entry = current_items[idx]
        if not isinstance(entry, Mapping):
            raise LookupError(f"Item at '{request_id}' is not a valid object.")

        is_leaf = depth == len(indices) - 1
        if not is_leaf:
            nested = entry.get("item")
            if not isinstance(nested, list):
                raise LookupError(f"Path '{request_id}' does not traverse a folder.")
            folder_name = str(entry.get("name") or "Untitled Folder").strip()
            parent_folders.append((folder_name or "Untitled Folder", entry.get("auth")))
            current_items = nested
            continue

        request_data = entry.get("request")
        if not isinstance(request_data, Mapping):
            raise LookupError(f"Item '{request_id}' is not a request.")
        request_name = str(entry.get("name") or "Untitled Request").strip()
        return resolve_auth(
            request_auth=request_data.get("auth"),
            parent_folders=parent_folders,
            collection_auth=document.get("auth"),
            request_name=request_name or "Untitled Request",
            collection_name=collection_name,
        )

    raise LookupError(f"Request '{request_id}' was not found in collection.")


def _parse_request_id(request_id: str) -> list[int]:
    """Parse a slash-delimited positional request ID into integer indices."""
    stripped = request_id.strip()
    if not stripped:
        raise LookupError("Request ID must not be empty.")
    parts = stripped.split("/")
    try:
        return [int(part) for part in parts]
    except ValueError as error:
        raise LookupError(f"Invalid request ID format: '{request_id}'.") from error
