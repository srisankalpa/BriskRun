"""Utilities for masking sensitive headers, credentials, and secret values."""

from collections.abc import Mapping
import re
from typing import Any

MASKED_VALUE = "***MASKED***"

SENSITIVE_HEADER_NAMES: frozenset[str] = frozenset(
    {
        "authorization",
        "proxyauthorization",
        "xapikey",
        "apikey",
        "xauthtoken",
        "authtoken",
        "xaccesstoken",
        "xrefreshtoken",
        "xsecretkey",
        "xclientsecret",
        "xprivatekey",
        "xaccesskey",
        "cookie",
        "setcookie",
    }
)

# Markers are compared against separator-stripped lowercase names so snake_case,
# kebab-case, and camelCase variants (e.g. private_key, private-key, privateKey)
# match consistently without flagging unrelated keys like "primaryKey".
_SENSITIVE_NAME_MARKERS: tuple[str, ...] = (
    "password",
    "passwd",
    "pwd",
    "secret",
    "token",
    "apikey",
    "privatekey",
    "accesskey",
    "secretkey",
    "signingkey",
    "encryptionkey",
    "masterkey",
    "authkey",
    "sharedkey",
    "authorization",
    "credential",
    "cookie",
)

_NORMALIZE_SEPARATORS_PATTERN = re.compile(r"[\s_-]+")
_URL_CREDENTIALS_PATTERN = re.compile(
    r"([A-Za-z][A-Za-z0-9+.-]*://)([^/\s:@?#]+)(?::([^/\s@?#]*))?@"
)
_AUTH_SCHEME_PATTERN = re.compile(
    r"(?i)\b(bearer|basic)\s+([A-Za-z0-9._~+/=-]+)"
)
_KEY_VALUE_PATTERN = re.compile(
    r"(?i)([\"']?\b(?:"
    r"password|user[_-]?password|passwd|pwd|secret|client[_-]?secret|private[_-]?key|"
    r"access[_-]?key|secret[_-]?key|signing[_-]?key|encryption[_-]?key|"
    r"master[_-]?key|auth[_-]?key|shared[_-]?key|api[_-]?key|x-api-key|"
    r"token|auth[_-]?token|access[_-]?token|refresh[_-]?token|"
    r"session[_-]?token|id[_-]?token|authorization|proxy-authorization|"
    r"credential"
    r")\b[\"']?)"
    r"(\s*[:=]\s*)"
    r"(?!\s*[\"']?(?:bearer|basic)\s+)"
    r"(\"[^\"]*\"|'[^']*'|[^\s,;}\]]+)"
)


def _normalize_name(name: str) -> str:
    """Lowercase a header or key name and strip whitespace, dashes, and underscores."""
    return _NORMALIZE_SEPARATORS_PATTERN.sub("", name).lower()


def mask_secret(value: str | None) -> str:
    """Mask a secret string without leaking any portion of the original value.

    Returns an empty string for ``None`` or empty inputs so callers can
    distinguish unset values from redacted secrets.
    """
    if not value:
        return ""
    return MASKED_VALUE


def is_sensitive_header(header_name: str) -> bool:
    """Return True if the HTTP header name may carry secrets or credentials."""
    normalized = _normalize_name(header_name)
    if not normalized:
        return False
    if normalized in SENSITIVE_HEADER_NAMES:
        return True
    return any(marker in normalized for marker in _SENSITIVE_NAME_MARKERS)


def is_sensitive_key(key_name: str) -> bool:
    """Return True if a dictionary or field key may hold a secret value."""
    normalized = _normalize_name(key_name)
    if not normalized:
        return False
    return any(marker in normalized for marker in _SENSITIVE_NAME_MARKERS)


def mask_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """Return a copy of HTTP headers with sensitive header values masked."""
    masked: dict[str, str] = {}
    for name, value in headers.items():
        if is_sensitive_header(name):
            masked[name] = mask_secret(value)
        else:
            masked[name] = value
    return masked


def _mask_nested_value(value: Any) -> Any:
    """Recursively mask mappings, lists, and tuples without mutating inputs."""
    if isinstance(value, Mapping):
        return mask_mapping(value)
    if isinstance(value, list):
        return [_mask_nested_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_mask_nested_value(item) for item in value)
    return value


def mask_mapping(data: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively mask sensitive keys inside a mapping without mutating it."""
    sanitized: dict[str, Any] = {}
    for key, value in data.items():
        if is_sensitive_key(str(key)):
            sanitized[key] = MASKED_VALUE if value not in (None, "") else value
        else:
            sanitized[key] = _mask_nested_value(value)
    return sanitized


def _redact_url_credentials(match: re.Match[str]) -> str:
    """Replace userinfo credentials embedded inside a URL authority."""
    scheme = match.group(1)
    password = match.group(3)
    if password is not None:
        return f"{scheme}{MASKED_VALUE}:{mask_secret(password)}@"
    return f"{scheme}{MASKED_VALUE}@"


def _redact_key_value_match(match: re.Match[str]) -> str:
    """Replace matched secret values while preserving key name and quotes."""
    key_name, separator, raw_value = match.group(1), match.group(2), match.group(3)
    if (
        len(raw_value) >= 2
        and raw_value[0] == raw_value[-1]
        and raw_value[0] in {"'", '"'}
    ):
        quote = raw_value[0]
        inner = raw_value[1:-1]
        return f"{key_name}{separator}{quote}{mask_secret(inner)}{quote}"
    return f"{key_name}{separator}{MASKED_VALUE}"


def mask_text(text: str) -> str:
    """Scrub URL credentials, auth schemes, and key/value secrets from free text."""
    if not text:
        return text
    scrubbed = _URL_CREDENTIALS_PATTERN.sub(_redact_url_credentials, text)
    scrubbed = _AUTH_SCHEME_PATTERN.sub(
        lambda match: f"{match.group(1)} {MASKED_VALUE}",
        scrubbed,
    )
    return _KEY_VALUE_PATTERN.sub(_redact_key_value_match, scrubbed)
