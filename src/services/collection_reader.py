"""Postman Collection v2.1 reader for local browsing, editing, and metadata."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import orjson

from src.models.collection_models import (
    AuthSummary,
    CollectionVariable,
    EventSummary,
    FolderNode,
    HttpMethod,
    KeyValuePair,
    RequestSummary,
)
from src.utils.secret_masker import is_sensitive_key, mask_secret

POSTMAN_V21_SCHEMA_MARKER = "v2.1"


class CollectionParseError(ValueError):
    """Raised when a file cannot be parsed as a Postman Collection."""


@dataclass(frozen=True)
class ParsedCollection:
    """Structured Postman Collection v2.1 representation for UI and services."""

    name: str
    schema: str
    description: str
    auth: AuthSummary
    variables: tuple[CollectionVariable, ...]
    events: tuple[EventSummary, ...]
    info_metadata: tuple[tuple[str, str], ...]
    folders: tuple[FolderNode, ...]
    requests: tuple[RequestSummary, ...]
    request_count: int


def parse_collection_document(
    raw_bytes: bytes,
    fallback_name: str,
) -> ParsedCollection:
    """Parse raw Postman Collection v2.1 JSON bytes into a ParsedCollection."""
    try:
        data = orjson.loads(raw_bytes)
    except orjson.JSONDecodeError as error:
        raise CollectionParseError(f"Invalid JSON content: {error}") from error

    if not isinstance(data, dict):
        raise CollectionParseError("Collection root must be a JSON object.")

    info = data.get("info")
    items = data.get("item")
    if not isinstance(info, dict):
        raise CollectionParseError(
            "Missing or invalid Postman collection 'info' section."
        )
    if not isinstance(items, list):
        raise CollectionParseError(
            "Missing or invalid Postman collection 'item' list."
        )

    name = str(info.get("name") or fallback_name).strip() or fallback_name
    schema = str(info.get("schema") or "")
    description = _extract_description(info.get("description"))
    auth = _parse_auth(data.get("auth"))
    variables = _parse_variables(data.get("variable"))
    events = _parse_events(data.get("event"))
    info_metadata = _parse_info_metadata(info)

    folders, requests, count = _parse_items(items, path_prefix="")
    return ParsedCollection(
        name=name,
        schema=schema,
        description=description,
        auth=auth,
        variables=variables,
        events=events,
        info_metadata=info_metadata,
        folders=folders,
        requests=requests,
        request_count=count,
    )


def parse_collection_bytes(
    raw_bytes: bytes,
    fallback_name: str,
) -> tuple[str, str, tuple[FolderNode, ...], tuple[RequestSummary, ...], int]:
    """Parse collection bytes and return the original 5-tuple summary."""
    parsed = parse_collection_document(raw_bytes, fallback_name=fallback_name)
    return (
        parsed.name,
        parsed.schema,
        parsed.folders,
        parsed.requests,
        parsed.request_count,
    )


def _parse_info_metadata(info: Mapping[str, Any]) -> tuple[tuple[str, str], ...]:
    """Extract non-sensitive display metadata fields from Postman's info block."""
    metadata: list[tuple[str, str]] = []
    for key in ("_postman_id", "version", "_exporter_id", "schema"):
        value = info.get(key)
        if isinstance(value, (str, int, float)) and str(value).strip():
            metadata.append((key, str(value)))
    return tuple(metadata)


def _parse_variables(raw_variables: Any) -> tuple[CollectionVariable, ...]:
    """Convert Postman collection variable entries into CollectionVariable models."""
    if not isinstance(raw_variables, list):
        return ()

    variables: list[CollectionVariable] = []
    for index, entry in enumerate(raw_variables):
        if not isinstance(entry, dict):
            continue
        key = "" if entry.get("key") is None else str(entry.get("key"))
        value = "" if entry.get("value") is None else str(entry.get("value"))
        var_type = str(entry.get("type") or "string").strip() or "string"
        description = _extract_description(entry.get("description"))

        if "disabled" in entry:
            enabled = not bool(entry.get("disabled"))
        elif "enabled" in entry:
            enabled = bool(entry.get("enabled"))
        else:
            enabled = True

        current_value: str | None = None
        if "currentValue" in entry:
            raw_cur = entry.get("currentValue")
            current_value = "" if raw_cur is None else str(raw_cur)
        elif "current_value" in entry:
            raw_cur = entry.get("current_value")
            current_value = "" if raw_cur is None else str(raw_cur)

        variables.append(
            CollectionVariable(
                key=key,
                value=value,
                var_type=var_type,
                description=description,
                enabled=enabled,
                current_value=current_value,
                source_index=index,
            )
        )

    return tuple(variables)


def _parse_events(raw_events: Any) -> tuple[EventSummary, ...]:
    """Extract read-only Postman event/script metadata without executing code."""
    if not isinstance(raw_events, list):
        return ()

    events: list[EventSummary] = []
    for entry in raw_events:
        if not isinstance(entry, dict):
            continue
        listen = str(entry.get("listen") or "").strip()
        if not listen:
            continue
        script = entry.get("script")
        script_type = "text/javascript"
        exec_lines: tuple[str, ...] = ()
        if isinstance(script, dict):
            script_type = str(script.get("type") or "text/javascript")
            raw_exec = script.get("exec")
            if isinstance(raw_exec, list):
                exec_lines = tuple(str(line) for line in raw_exec)
            elif isinstance(raw_exec, str):
                exec_lines = tuple(raw_exec.splitlines())
        events.append(
            EventSummary(
                listen=listen,
                script_type=script_type,
                exec_lines=exec_lines,
                disabled=bool(entry.get("disabled", False)),
            )
        )
    return tuple(events)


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
                    description=_extract_description(entry.get("description")),
                    auth=_parse_auth(entry.get("auth")),
                    events=_parse_events(entry.get("event")),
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
    description = _extract_description(
        request_data.get("description") or entry.get("description")
    )
    events = _parse_events(entry.get("event"))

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
        events=events,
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
        pairs.append(
            KeyValuePair(
                key=key,
                value=value,
                description=description,
                disabled=disabled,
            )
        )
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
        should_mask = (
            auth_type in {"bearer", "basic", "oauth1", "oauth2", "digest", "hawk", "awsv4"}
            or (auth_type == "apikey" and key.lower() == "value")
            or is_sensitive_key(key)
        )
        if key and should_mask:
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
