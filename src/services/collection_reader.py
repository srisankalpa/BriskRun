"""Minimal Postman Collection v2.1 reader for local browsing and display."""

from collections.abc import Mapping
from typing import Any

import orjson

from src.models.collection_models import (
    AuthSummary,
    FolderNode,
    HttpMethod,
    KeyValuePair,
    RequestSummary,
)
from src.utils.secret_masker import is_sensitive_key, mask_secret

POSTMAN_V21_SCHEMA_MARKER = "v2.1"


class CollectionParseError(ValueError):
    """Raised when a file cannot be parsed as a Postman Collection."""


def parse_collection_bytes(
    raw_bytes: bytes,
    fallback_name: str,
) -> tuple[str, str, tuple[FolderNode, ...], tuple[RequestSummary, ...], int]:
    """Parse raw Postman Collection JSON bytes into display-ready structures.

    Returns:
        Tuple of ``(name, schema, folders, top_level_requests, request_count)``.
    """
    try:
        data = orjson.loads(raw_bytes)
    except orjson.JSONDecodeError as error:
        raise CollectionParseError(f"Invalid JSON content: {error}") from error

    if not isinstance(data, dict):
        raise CollectionParseError("Collection root must be a JSON object.")

    info = data.get("info")
    items = data.get("item")
    if not isinstance(info, dict):
        raise CollectionParseError("Missing or invalid Postman collection 'info' section.")
    if not isinstance(items, list):
        raise CollectionParseError("Missing or invalid Postman collection 'item' list.")

    name = str(info.get("name") or fallback_name).strip() or fallback_name
    schema = str(info.get("schema") or "")

    folders, requests, count = _parse_items(items, path_prefix="")
    return name, schema, folders, requests, count


def _parse_items(
    items: list[Any],
    path_prefix: str,
) -> tuple[tuple[FolderNode, ...], tuple[RequestSummary, ...], int]:
    """Recursively parse Postman folder and request item entries."""
    folders: list[FolderNode] = []
    requests: list[RequestSummary] = []
    total_count = 0

    for index, entry in enumerate(items):
        if not isinstance(entry, dict):
            continue
        item_id = f"{path_prefix}{index}" if not path_prefix else f"{path_prefix}/{index}"
        nested_items = entry.get("item")
        if isinstance(nested_items, list):
            sub_folders, sub_requests, sub_count = _parse_items(nested_items, item_id)
            folder_name = str(entry.get("name") or "Untitled Folder").strip()
            folders.append(
                FolderNode(
                    name=folder_name or "Untitled Folder",
                    folders=sub_folders,
                    requests=sub_requests,
                )
            )
            total_count += sub_count
            continue

        request_data = entry.get("request")
        if isinstance(request_data, dict):
            requests.append(_parse_request(item_id, entry, request_data))
            total_count += 1

    return tuple(folders), tuple(requests), total_count


def _parse_request(
    item_id: str,
    entry: Mapping[str, Any],
    request_data: Mapping[str, Any],
) -> RequestSummary:
    """Extract display-safe metadata from a single Postman request entry."""
    name = str(entry.get("name") or "Untitled Request").strip() or "Untitled Request"
    method = HttpMethod.from_raw(
        str(request_data.get("method")) if request_data.get("method") is not None else None
    )
    url, params = _parse_url(request_data.get("url"))
    headers = _parse_key_value_list(request_data.get("header"))
    auth = _parse_auth(request_data.get("auth"))
    body_mode, body_content = _parse_body(request_data.get("body"))
    description = _extract_description(request_data.get("description"))

    return RequestSummary(
        id=item_id,
        name=name,
        method=method,
        url=url,
        params=params,
        headers=headers,
        auth=auth,
        body_mode=body_mode,
        body_content=body_content,
        description=description,
    )


def _parse_url(raw_url: Any) -> tuple[str, tuple[KeyValuePair, ...]]:
    """Parse Postman URL strings or structured URL objects."""
    if isinstance(raw_url, str):
        return raw_url, ()
    if not isinstance(raw_url, dict):
        return "", ()

    url_text = str(raw_url.get("raw") or "")
    params = _parse_key_value_list(raw_url.get("query"))
    return url_text, params


def _parse_key_value_list(raw_items: Any) -> tuple[KeyValuePair, ...]:
    """Convert Postman key/value item arrays into immutable KeyValuePair tuples."""
    if not isinstance(raw_items, list):
        return ()

    pairs: list[KeyValuePair] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "")
        value = str(item.get("value") or "")
        description = _extract_description(item.get("description"))
        disabled = bool(item.get("disabled", False))
        pairs.append(KeyValuePair(key=key, value=value, description=description, disabled=disabled))
    return tuple(pairs)


def _parse_auth(raw_auth: Any) -> AuthSummary:
    """Summarize Postman auth configuration with sensitive values masked."""
    if not isinstance(raw_auth, dict):
        return AuthSummary(auth_type="inherit")

    auth_type = str(raw_auth.get("type") or "noauth").strip().lower()
    raw_entries = raw_auth.get(auth_type)
    if not isinstance(raw_entries, list):
        return AuthSummary(auth_type=auth_type)

    details: list[tuple[str, str]] = []
    for entry in raw_entries:
        if not isinstance(entry, dict):
            continue
        key = str(entry.get("key") or "")
        raw_value = entry.get("value")
        value_str = "" if raw_value is None else str(raw_value)
        if key and (is_sensitive_key(key) or auth_type in {"bearer", "basic"}):
            display_value = mask_secret(value_str)
        else:
            display_value = value_str
        if key:
            details.append((key, display_value))

    return AuthSummary(auth_type=auth_type, details=tuple(details))


def _parse_body(raw_body: Any) -> tuple[str, str]:
    """Extract readable body mode and content without evaluating scripts."""
    if not isinstance(raw_body, dict):
        return "none", ""

    mode = str(raw_body.get("mode") or "none").strip().lower()
    if mode == "raw":
        return mode, str(raw_body.get("raw") or "")
    if mode in {"urlencoded", "formdata"}:
        entries = raw_body.get(mode)
        if not isinstance(entries, list):
            return mode, ""
        lines = [
            f"{item.get('key', '')}: {item.get('value', '')}"
            for item in entries
            if isinstance(item, dict)
        ]
        return mode, "\n".join(lines)
    if mode == "graphql" and isinstance(raw_body.get("graphql"), dict):
        return mode, str(raw_body["graphql"].get("query") or "")
    return mode, ""


def _extract_description(raw_description: Any) -> str:
    """Extract text from Postman string or object descriptions."""
    if isinstance(raw_description, str):
        return raw_description
    if isinstance(raw_description, dict):
        return str(raw_description.get("content") or "")
    return ""
