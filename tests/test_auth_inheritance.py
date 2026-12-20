"""Tests for Phase 2.2.1 authentication models, inheritance, and two-copy storage."""

import copy
from pathlib import Path

import orjson
import pytest

from src.models.auth_models import ApiKeyLocation, AuthSource, AuthType
from src.models.collection_models import CollectionVariable
from src.services.auth_resolver import (
    parse_auth_config,
    resolve_auth,
    resolve_request_auth_from_document,
)
from src.services.collection_library_service import CollectionLibraryService
from src.utils.secret_masker import MASKED_VALUE


def _bearer_auth(token: str) -> dict[str, object]:
    return {
        "type": "bearer",
        "bearer": [{"key": "token", "value": token, "type": "string"}],
    }


def _basic_auth(username: str, password: str) -> dict[str, object]:
    return {
        "type": "basic",
        "basic": [
            {"key": "username", "value": username, "type": "string"},
            {"key": "password", "value": password, "type": "string"},
        ],
    }


def _apikey_auth(
    name: str,
    value: str,
    location: str | None = "header",
) -> dict[str, object]:
    entries: list[dict[str, object]] = [
        {"key": "key", "value": name, "type": "string"},
        {"key": "value", "value": value, "type": "string"},
    ]
    if location is not None:
        entries.append({"key": "in", "value": location, "type": "string"})
    return {"type": "apikey", "apikey": entries}


def test_collection_folder_nested_and_request_inheritance_order() -> None:
    """Resolution follows request -> nearest folder -> outer folder -> collection -> none."""
    document: dict[str, object] = {
        "info": {"name": "Auth Hierarchy API"},
        "auth": _bearer_auth("{{CollectionToken}}"),
        "item": [
            {
                "name": "Inherits Collection",
                "request": {"method": "GET", "url": "https://example.com/col"},
            },
            {
                "name": "Outer Folder",
                "auth": _basic_auth("outer_user", "outer_pass"),
                "item": [
                    {
                        "name": "Uses Outer Folder",
                        "request": {"method": "GET", "url": "https://example.com/outer"},
                    },
                    {
                        "name": "Inner Folder",
                        "auth": _apikey_auth("X-Inner-Key", "inner_secret", "header"),
                        "item": [
                            {
                                "name": "Uses Inner Folder",
                                "request": {
                                    "method": "GET",
                                    "url": "https://example.com/inner",
                                },
                            },
                            {
                                "name": "Request Override",
                                "request": {
                                    "method": "POST",
                                    "url": "https://example.com/override",
                                    "auth": _apikey_auth("api_key", "req_secret", "query"),
                                },
                            },
                            {
                                "name": "Explicit NoAuth",
                                "request": {
                                    "method": "GET",
                                    "url": "https://example.com/public",
                                    "auth": {"type": "noauth"},
                                },
                            },
                        ],
                    },
                    {
                        "name": "Folder NoAuth",
                        "auth": {"type": "noauth"},
                        "item": [
                            {
                                "name": "Disabled By Folder",
                                "request": {
                                    "method": "GET",
                                    "url": "https://example.com/noauth-folder",
                                },
                            }
                        ],
                    },
                ],
            },
        ],
    }
    snapshot = copy.deepcopy(document)

    # 1. Request with no auth inherits collection Bearer token (placeholder unresolved).
    col_auth = resolve_request_auth_from_document(document, "0")
    assert col_auth.source == AuthSource.COLLECTION
    assert col_auth.source_name == "Auth Hierarchy API"
    assert col_auth.config.auth_type == AuthType.BEARER
    assert col_auth.config.bearer_token == "{{CollectionToken}}"
    assert col_auth.explicit_noauth is False

    # 2. Outer folder Basic Auth.
    outer = resolve_request_auth_from_document(document, "1/0")
    assert outer.source == AuthSource.FOLDER
    assert outer.source_name == "Outer Folder"
    assert outer.config.auth_type == AuthType.BASIC
    assert outer.config.basic_username == "outer_user"
    assert outer.config.basic_password == "outer_pass"

    # 3. Nearest nested folder API Key (header).
    inner = resolve_request_auth_from_document(document, "1/1/0")
    assert inner.source == AuthSource.FOLDER
    assert inner.source_name == "Inner Folder"
    assert inner.config.auth_type == AuthType.API_KEY
    assert inner.config.api_key_name == "X-Inner-Key"
    assert inner.config.api_key_value == "inner_secret"
    assert inner.config.api_key_location == ApiKeyLocation.HEADER

    # 4. Request-level API Key override (query parameter).
    override = resolve_request_auth_from_document(document, "1/1/1")
    assert override.source == AuthSource.REQUEST
    assert override.source_name == "Request Override"
    assert override.config.auth_type == AuthType.API_KEY
    assert override.config.api_key_name == "api_key"
    assert override.config.api_key_value == "req_secret"
    assert override.config.api_key_location == ApiKeyLocation.QUERY

    # 5. Explicit request-level noauth overrides inherited folder/collection auth.
    req_noauth = resolve_request_auth_from_document(document, "1/1/2")
    assert req_noauth.source == AuthSource.REQUEST
    assert req_noauth.source_name == "Explicit NoAuth"
    assert req_noauth.config.auth_type == AuthType.NO_AUTH
    assert req_noauth.explicit_noauth is True

    # 6. Explicit folder-level noauth overrides outer folder/collection auth.
    folder_noauth = resolve_request_auth_from_document(document, "1/2/0")
    assert folder_noauth.source == AuthSource.FOLDER
    assert folder_noauth.source_name == "Folder NoAuth"
    assert folder_noauth.config.auth_type == AuthType.NO_AUTH
    assert folder_noauth.explicit_noauth is True

    # Document must never be mutated by authentication resolution.
    assert document == snapshot


def test_no_auth_configured_anywhere_returns_none_source() -> None:
    """When no level configures auth, effective auth is NO_AUTH from NONE."""
    resolved = resolve_auth(
        request_auth=None,
        parent_folders=[("Folder", None)],
        collection_auth=None,
        request_name="Open Endpoint",
        collection_name="Public API",
    )
    assert resolved.source == AuthSource.NONE
    assert resolved.source_name == ""
    assert resolved.config.auth_type == AuthType.NO_AUTH
    assert resolved.explicit_noauth is False


def test_apikey_location_defaults_to_header() -> None:
    """API Key auth without an explicit 'in' property defaults to header."""
    config, warnings = parse_auth_config(_apikey_auth("X-Key", "val", location=None))
    assert warnings == ()
    assert config is not None
    assert config.api_key_location == ApiKeyLocation.HEADER


def test_missing_or_malformed_auth_degrades_safely_without_leaking_secrets() -> None:
    """Malformed auth objects should emit non-sensitive warnings and fall back safely."""
    bad_secret = "never_leak_malformed_secret"
    resolved = resolve_auth(
        request_auth="not-an-object",
        parent_folders=[("BadFolder", {"missing_type": bad_secret})],
        collection_auth=_bearer_auth("fallback_token"),
        request_name="Req",
        collection_name="Col",
    )
    assert resolved.source == AuthSource.COLLECTION
    assert resolved.config.auth_type == AuthType.BEARER
    assert len(resolved.warnings) == 2
    assert bad_secret not in " ".join(resolved.warnings)

    # Non-list payload & malformed parameter entry preserved/warned safely.
    cfg, warns = parse_auth_config(
        {"type": "bearer", "bearer": ["bad-entry", {"key": "token", "value": "tok"}]}
    )
    assert cfg is not None
    assert cfg.bearer_token == "tok"
    assert len(warns) == 1

    # Invalid request ID raises LookupError cleanly.
    with pytest.raises(LookupError):
        resolve_request_auth_from_document({"info": {"name": "X"}, "item": []}, "99/1")


def test_secret_masking_in_summaries_and_repr() -> None:
    """Display summaries and repr() must never expose plaintext tokens, passwords, or keys."""
    for raw, secret in (
        (_bearer_auth("tok_super_secret"), "tok_super_secret"),
        (_basic_auth("user_super_secret", "pwd_super_secret"), "pwd_super_secret"),
        (_apikey_auth("X-API-Key", "key_super_secret", "header"), "key_super_secret"),
    ):
        resolved = resolve_auth(request_auth=raw, request_name="Secure")
        summary = resolved.to_safe_summary()
        assert secret not in str(summary)
        assert secret not in repr(resolved)
        assert secret not in repr(resolved.config)
        assert MASKED_VALUE in str(summary)

        # Actual credential remains accessible on the model for future editing/execution.
        if resolved.config.auth_type == AuthType.BEARER:
            assert resolved.config.bearer_token == secret
        elif resolved.config.auth_type == AuthType.BASIC:
            assert resolved.config.basic_password == secret
        else:
            assert resolved.config.api_key_value == secret


def test_unknown_auth_properties_and_unsupported_types_preserved() -> None:
    """Unsupported auth types (e.g. oauth2) and unknown keys survive round-trip."""
    raw_oauth = {
        "type": "oauth2",
        "oauth2": [
            {
                "key": "accessToken",
                "value": "oauth_secret_token",
                "type": "string",
                "customParamMeta": True,
            }
        ],
        "customTopMeta": {"region": "ap-south-1"},
    }
    snapshot = copy.deepcopy(raw_oauth)

    config, warnings = parse_auth_config(raw_oauth)
    assert warnings == ()
    assert config is not None
    assert config.auth_type == AuthType.UNSUPPORTED
    assert config.raw_type == "oauth2"
    assert "oauth_secret_token" not in str(config.to_safe_summary())
    assert "oauth_secret_token" not in repr(config)

    round_tripped = config.to_postman_dict()
    assert round_tripped == snapshot
    assert raw_oauth == snapshot


def test_two_copy_collection_model_preserves_original_baseline(tmp_path: Path) -> None:
    """Import writes immutable original + editable working copy; edits touch working copy only."""
    source_file = tmp_path / "source.json"
    source_bytes = orjson.dumps(
        {
            "info": {"name": "Two Copy API"},
            "auth": _bearer_auth("baseline_secret"),
            "variable": [{"key": "BaseURL", "value": "https://original.example.com"}],
            "item": [
                {
                    "name": "Ping",
                    "request": {
                        "method": "POST",
                        "url": "{{BaseURL}}/ping",
                        "body": {"mode": "raw", "raw": "<xml><ok>1</ok></xml>"},
                    },
                }
            ],
        },
        option=orjson.OPT_INDENT_2,
    )
    source_file.write_bytes(source_bytes)

    storage_dir = tmp_path / "library"
    lib = CollectionLibraryService(storage_directory=storage_dir)
    imported = lib.import_collection(source_file)
    col_id = imported.collection.metadata.collection_id

    orig_path = lib.original_collection_path(col_id)
    work_path = lib.working_collection_path(col_id)
    assert lib.has_original_copy(col_id) is True
    assert orig_path.read_bytes() == source_bytes
    assert work_path.read_bytes() == source_bytes
    orig_hash = imported.collection.metadata.original_content_hash
    assert orig_hash == imported.collection.metadata.content_hash

    # Modify working collection variables -> original copy & source file remain untouched.
    updated = lib.update_collection_variables(
        col_id,
        [CollectionVariable(key="BaseURL", value="https://edited.example.com")],
    )
    assert updated.metadata.original_content_hash == orig_hash
    assert updated.metadata.content_hash != orig_hash
    assert orig_path.read_bytes() == source_bytes
    assert source_file.read_bytes() == source_bytes
    assert b"https://edited.example.com" in work_path.read_bytes()
    assert b"https://original.example.com" in orig_path.read_bytes()
    assert updated.requests[0].body_content == "<xml><ok>1</ok></xml>"

    # Remove deletes both local copies while keeping external source file intact.
    assert lib.remove_collection(col_id) is True
    assert not orig_path.exists()
    assert not work_path.exists()
    assert source_file.is_file()


def test_legacy_collection_without_original_copy_loads_gracefully(tmp_path: Path) -> None:
    """Existing pre-2.2.1 libraries lacking .original.json should still load cleanly."""
    source_file = tmp_path / "legacy.json"
    source_file.write_bytes(
        orjson.dumps({"info": {"name": "Legacy API"}, "item": []})
    )
    storage_dir = tmp_path / "legacy_lib"
    lib = CollectionLibraryService(storage_directory=storage_dir)
    imported = lib.import_collection(source_file)
    col_id = imported.collection.metadata.collection_id

    # Simulate pre-2.2.1 storage by removing .original.json and original_content_hash.
    lib.original_collection_path(col_id).unlink()
    index_path = storage_dir / "index.json"
    index_data = orjson.loads(index_path.read_bytes())
    index_data["collections"][col_id].pop("original_content_hash", None)
    index_path.write_bytes(orjson.dumps(index_data))

    loaded, errors = lib.load_all_collections()
    assert errors == []
    assert len(loaded) == 1
    assert lib.has_original_copy(col_id) is False
    assert loaded[0].metadata.original_content_hash == loaded[0].metadata.content_hash


@pytest.mark.parametrize(
    "raw_auth",
    [
        {"type": "bearer", "bearer": []},
        {"type": "basic", "basic": []},
        {"type": "apikey", "apikey": []},
        {"type": "custom_empty", "custom_empty": []},
    ],
)
def test_empty_auth_blocks_preserved_on_round_trip(raw_auth: dict[str, object]) -> None:
    """Valid empty Postman auth block lists must survive parse -> to_postman_dict."""
    config, warnings = parse_auth_config(raw_auth)

    assert warnings == ()
    assert config is not None
    assert config.parameters == ()
    assert config.has_block is True
    assert config.to_postman_dict() == raw_auth


def test_unsupported_auth_masks_all_arbitrary_parameters() -> None:
    """Unsupported auth types must mask every parameter value regardless of key name."""
    secret_phrase = "arb_secret_value_789"
    raw_custom = {
        "type": "customvendorauth",
        "customvendorauth": [
            {"key": "workspaceHandle", "value": secret_phrase, "type": "string"},
            {"key": "mode", "value": "strict_internal_value", "type": "string"},
        ],
    }

    config, warnings = parse_auth_config(raw_custom)
    assert warnings == ()
    assert config is not None
    assert config.auth_type == AuthType.UNSUPPORTED

    # Actual values remain accessible internally and serialize intact.
    assert config.get_parameter_value("workspaceHandle") == secret_phrase
    assert config.get_parameter_value("mode") == "strict_internal_value"
    assert config.to_postman_dict() == raw_custom

    # Safe summaries and repr() must never expose any parameter value.
    summary = config.to_safe_summary()
    assert summary.details == (
        ("workspaceHandle", MASKED_VALUE),
        ("mode", MASKED_VALUE),
    )
    for text in (str(summary), repr(config), repr(config.parameters[0])):
        assert secret_phrase not in text
        assert "strict_internal_value" not in text
