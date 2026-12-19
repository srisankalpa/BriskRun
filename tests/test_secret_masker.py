"""Unit tests for sensitive header and secret masking utilities."""

import pytest

from src.utils.secret_masker import (
    MASKED_VALUE,
    is_sensitive_header,
    is_sensitive_key,
    mask_headers,
    mask_mapping,
    mask_secret,
    mask_text,
)


def test_mask_secret_redacts_non_empty_values() -> None:
    """Non-empty secrets should be fully replaced without leaking characters."""
    assert mask_secret("super-secret-token") == MASKED_VALUE
    assert mask_secret("x") == MASKED_VALUE
    assert mask_secret("") == ""
    assert mask_secret(None) == ""


@pytest.mark.parametrize(
    "header_name",
    [
        "Authorization",
        "authorization",
        "Proxy-Authorization",
        "X-API-Key",
        "api-key",
        "X-Auth-Token",
        "Cookie",
        "Set-Cookie",
        "X-Custom-Secret-Header",
    ],
)
def test_is_sensitive_header_detects_auth_headers(header_name: str) -> None:
    """Sensitive authentication and secret headers should be recognized."""
    assert is_sensitive_header(header_name) is True


@pytest.mark.parametrize(
    "header_name",
    ["Content-Type", "Accept", "User-Agent", "X-Request-Id", ""],
)
def test_is_sensitive_header_allows_non_sensitive_headers(header_name: str) -> None:
    """Ordinary HTTP headers should not be flagged as sensitive."""
    assert is_sensitive_header(header_name) is False


def test_mask_headers_masks_sensitive_values_without_mutating_input() -> None:
    """Sensitive header values must be masked while keeping safe headers intact."""
    original = {
        "Content-Type": "application/json",
        "Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.secret",
        "X-API-Key": "ak_live_123456",
        "Accept": "application/json",
        "X-Auth-Token": "",
    }

    masked = mask_headers(original)

    assert masked == {
        "Content-Type": "application/json",
        "Authorization": MASKED_VALUE,
        "X-API-Key": MASKED_VALUE,
        "Accept": "application/json",
        "X-Auth-Token": "",
    }
    assert original["Authorization"] == "Bearer eyJhbGciOiJIUzI1NiJ9.secret"
    assert original["X-API-Key"] == "ak_live_123456"


@pytest.mark.parametrize(
    "key_name",
    ["password", "client_secret", "API_KEY", "access_token", "credential"],
)
def test_is_sensitive_key_detects_secret_keys(key_name: str) -> None:
    """Common credential key names should be detected case-insensitively."""
    assert is_sensitive_key(key_name) is True


def test_mask_mapping_redacts_nested_secrets_without_mutation() -> None:
    """Nested dictionaries and lists should have sensitive keys redacted."""
    payload = {
        "username": "qa_user",
        "password": "my-password",
        "auth": {
            "api_key": "key-999",
            "mode": "bearer",
        },
        "items": [{"token": "tok-abc", "id": 1}],
    }

    sanitized = mask_mapping(payload)

    assert sanitized == {
        "username": "qa_user",
        "password": MASKED_VALUE,
        "auth": {
            "api_key": MASKED_VALUE,
            "mode": "bearer",
        },
        "items": [{"token": MASKED_VALUE, "id": 1}],
    }
    assert payload["password"] == "my-password"
    assert payload["auth"]["api_key"] == "key-999"


def test_mask_text_scrubs_bearer_basic_and_key_value_secrets() -> None:
    """Inline tokens, passwords, and API keys should be masked in free text."""
    raw = (
        "Header Authorization: Bearer abc.def.ghi; "
        "alt=Basic dXNlcjpwYXNz; "
        'payload={"password": "s3cr3t!", "api_key": "k_123"}; '
        "env=staging"
    )

    scrubbed = mask_text(raw)

    assert "abc.def.ghi" not in scrubbed
    assert "dXNlcjpwYXNz" not in scrubbed
    assert "s3cr3t!" not in scrubbed
    assert "k_123" not in scrubbed
    assert f"Bearer {MASKED_VALUE}" in scrubbed
    assert f"Basic {MASKED_VALUE}" in scrubbed
    assert "env=staging" in scrubbed


@pytest.mark.parametrize(
    "header_name",
    [
        "aUtHoRiZaTiOn",
        "X-Api-KEY",
        "x-Client-Secret",
        "PrOxY-AuThOrIzAtIoN",
        "x-Access-Key",
        "X-Private-Key",
        "x-Refresh-Token",
    ],
)
def test_is_sensitive_header_detects_mixed_case_headers(header_name: str) -> None:
    """Mixed-case variants of sensitive headers must be recognized."""
    assert is_sensitive_header(header_name) is True


@pytest.mark.parametrize(
    "key_name",
    [
        "clientSecret",
        "privateKey",
        "accessKey",
        "refreshToken",
        "apiKey",
        "secretKey",
        "sessionToken",
        "signingKey",
        "encryptionKey",
        "authKey",
        "sharedKey",
        "masterKey",
        "idToken",
        "userPassword",
    ],
)
def test_is_sensitive_key_detects_camel_case_credentials(key_name: str) -> None:
    """Common camelCase credential key names should be detected."""
    assert is_sensitive_key(key_name) is True


@pytest.mark.parametrize("key_name", ["primaryKey", "sortKey", "displayName", "env"])
def test_is_sensitive_key_ignores_non_sensitive_keys(key_name: str) -> None:
    """Generic non-secret keys containing 'key' should not be over-masked."""
    assert is_sensitive_key(key_name) is False


def test_mask_mapping_handles_arbitrarily_nested_lists_and_tuples() -> None:
    """Deeply nested lists, tuples, and dicts must all be masked without mutation."""
    payload = {
        "matrix": [
            [{"clientSecret": "cs_1", "nested": ({"privateKey": "pk_1"}, "ok")}],
            [{"refreshToken": "rt_1", "accessKey": "ak_1", "name": "row-2"}],
        ],
        "meta": {"primaryKey": "user_id"},
    }

    sanitized = mask_mapping(payload)

    assert sanitized == {
        "matrix": [
            [
                {
                    "clientSecret": MASKED_VALUE,
                    "nested": ({"privateKey": MASKED_VALUE}, "ok"),
                }
            ],
            [
                {
                    "refreshToken": MASKED_VALUE,
                    "accessKey": MASKED_VALUE,
                    "name": "row-2",
                }
            ],
        ],
        "meta": {"primaryKey": "user_id"},
    }
    assert payload["matrix"][0][0]["clientSecret"] == "cs_1"
    assert payload["matrix"][0][0]["nested"][0]["privateKey"] == "pk_1"
    assert payload["matrix"][1][0]["refreshToken"] == "rt_1"


def test_mask_text_scrubs_url_embedded_credentials() -> None:
    """Credentials embedded in URLs should be masked while preserving non-URL emails."""
    raw = (
        "GET https://alice:s3cr3tPass@example.com/api/v1?x=1 "
        "proxy=http://svc:p%40ss@proxy.local:8080/route "
        "alt=https://onlytoken@api.example.com/data "
        "empty=https://user:@example.org/check "
        "contact=alice@example.com"
    )

    scrubbed = mask_text(raw)

    assert "alice:s3cr3tPass" not in scrubbed
    assert "s3cr3tPass" not in scrubbed
    assert "p%40ss" not in scrubbed
    assert "onlytoken" not in scrubbed
    assert f"https://{MASKED_VALUE}:{MASKED_VALUE}@example.com/api/v1?x=1" in scrubbed
    assert f"http://{MASKED_VALUE}:{MASKED_VALUE}@proxy.local:8080/route" in scrubbed
    assert f"https://{MASKED_VALUE}@api.example.com/data" in scrubbed
    assert f"https://{MASKED_VALUE}:@example.org/check" in scrubbed
    assert "contact=alice@example.com" in scrubbed


def test_mask_text_scrubs_camel_case_credentials() -> None:
    """Inline camelCase credential fields should be masked in free text."""
    raw = (
        '{"clientSecret": "cs_xyz", "privateKey": "pk_xyz", '
        '"accessKey": "ak_xyz", "refreshToken": "rt_xyz"}'
    )

    scrubbed = mask_text(raw)

    for secret in ("cs_xyz", "pk_xyz", "ak_xyz", "rt_xyz"):
        assert secret not in scrubbed
    assert scrubbed.count(MASKED_VALUE) == 4


def test_mask_text_scrubs_user_password() -> None:
    """userPassword should be masked in both JSON and key=value text."""
    raw_secret = "usr_p@ss_98765"
    json_text = f'{{"username": "alice", "userPassword": "{raw_secret}"}}'
    kv_text = f"userPassword={raw_secret} status=retry"

    scrubbed_json = mask_text(json_text)
    scrubbed_kv = mask_text(kv_text)

    assert raw_secret not in scrubbed_json
    assert f'"userPassword": "{MASKED_VALUE}"' in scrubbed_json
    assert raw_secret not in scrubbed_kv
    assert f"userPassword={MASKED_VALUE}" in scrubbed_kv

