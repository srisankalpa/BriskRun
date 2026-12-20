"""Typed authentication models supporting lossless Postman v2.1 structures."""

import copy
from dataclasses import dataclass
from enum import Enum
from typing import Any

from src.models.collection_models import AuthSummary
from src.utils.secret_masker import is_sensitive_key, mask_secret

_ALWAYS_MASK_AUTH_TYPES: frozenset[str] = frozenset(
    {"bearer", "basic", "oauth1", "oauth2", "digest", "hawk", "awsv4"}
)


class AuthType(str, Enum):
    """Supported Postman authentication categories for Phase 2.2.1."""

    INHERIT = "inherit"
    NO_AUTH = "noauth"
    BEARER = "bearer"
    BASIC = "basic"
    API_KEY = "apikey"
    UNSUPPORTED = "unsupported"

    @classmethod
    def from_raw(cls, raw_type: str | None) -> "AuthType":
        """Normalize a raw Postman auth type string into an AuthType enum."""
        if not raw_type or not raw_type.strip():
            return cls.INHERIT
        normalized = raw_type.strip().lower()
        mapping = {
            "inherit": cls.INHERIT,
            "noauth": cls.NO_AUTH,
            "bearer": cls.BEARER,
            "basic": cls.BASIC,
            "apikey": cls.API_KEY,
        }
        return mapping.get(normalized, cls.UNSUPPORTED)


class ApiKeyLocation(str, Enum):
    """Target placement for API Key authentication."""

    HEADER = "header"
    QUERY = "query"

    @classmethod
    def from_raw(cls, raw_location: str | None) -> "ApiKeyLocation":
        """Normalize Postman's apikey 'in' property (defaults to header)."""
        if not raw_location:
            return cls.HEADER
        normalized = raw_location.strip().lower()
        if normalized == "query":
            return cls.QUERY
        return cls.HEADER


class AuthSource(str, Enum):
    """Hierarchy level from which effective authentication was resolved."""

    REQUEST = "request"
    FOLDER = "folder"
    COLLECTION = "collection"
    NONE = "none"


def _should_mask_auth_parameter(
    raw_type: str,
    key: str,
    auth_type: AuthType | None = None,
) -> bool:
    """Return True if an authentication parameter holds a sensitive value."""
    norm_type = raw_type.strip().lower()
    norm_key = key.strip().lower()
    resolved_type = auth_type if auth_type is not None else AuthType.from_raw(norm_type)
    if resolved_type == AuthType.UNSUPPORTED:
        return True
    if norm_type in _ALWAYS_MASK_AUTH_TYPES:
        return True
    if norm_type == "apikey" and norm_key == "value":
        return True
    return is_sensitive_key(key)


@dataclass(frozen=True)
class AuthParameter:
    """Single key/value entry inside a Postman authentication block.

    Preserves the actual value (including ``{{VariableName}}`` placeholders)
    and any unknown extra keys; ``__repr__`` masks values so credentials never
    leak into logs, tracebacks, or test failure output.
    """

    key: str
    value: Any = ""
    param_type: str = "string"
    extra: tuple[tuple[str, Any], ...] = ()

    def __repr__(self) -> str:
        """Return a safe representation with values redacted."""
        redacted = mask_secret(str(self.value)) if self.value not in (None, "") else ""
        return (
            f"AuthParameter(key={self.key!r}, value={redacted!r}, "
            f"param_type={self.param_type!r})"
        )

    def to_postman_dict(self) -> dict[str, Any]:
        """Serialize back to a Postman v2.1 auth parameter dictionary."""
        result: dict[str, Any] = {
            key: copy.deepcopy(val) for key, val in self.extra
        }
        result["key"] = self.key
        result["value"] = copy.deepcopy(self.value)
        result["type"] = self.param_type or "string"
        return result


@dataclass(frozen=True)
class AuthConfig:
    """Lossless authentication configuration for collection, folder, or request.

    Actual credential values remain accessible through properties for future
    editing and execution, while ``to_safe_summary()`` and ``__repr__()``
    mask sensitive fields.
    """

    auth_type: AuthType
    raw_type: str = "inherit"
    parameters: tuple[AuthParameter, ...] = ()
    extra_properties: tuple[tuple[str, Any], ...] = ()
    has_block: bool = False

    def __repr__(self) -> str:
        """Return a display-safe representation with sensitive fields masked."""
        safe = self.to_safe_summary()
        return f"AuthConfig(auth_type={self.auth_type.value!r}, raw_type={self.raw_type!r}, summary={safe.details!r})"

    @property
    def is_explicit_noauth(self) -> bool:
        """Return True when authentication is explicitly disabled via noauth."""
        return self.auth_type == AuthType.NO_AUTH

    @property
    def is_inherit(self) -> bool:
        """Return True when authentication defers to the parent scope."""
        return self.auth_type == AuthType.INHERIT

    def get_parameter_value(self, key: str) -> str | None:
        """Return the string value for a named auth parameter, or None if absent."""
        target = key.strip().lower()
        for param in self.parameters:
            if param.key.strip().lower() == target:
                return "" if param.value is None else str(param.value)
        return None

    @property
    def bearer_token(self) -> str | None:
        """Return the Bearer token value (may contain {{VariableName}})."""
        if self.auth_type != AuthType.BEARER:
            return None
        return self.get_parameter_value("token")

    @property
    def basic_username(self) -> str | None:
        """Return the Basic Auth username, if configured."""
        if self.auth_type != AuthType.BASIC:
            return None
        return self.get_parameter_value("username")

    @property
    def basic_password(self) -> str | None:
        """Return the Basic Auth password, if configured."""
        if self.auth_type != AuthType.BASIC:
            return None
        return self.get_parameter_value("password")

    @property
    def api_key_name(self) -> str | None:
        """Return the API Key header or query parameter name."""
        if self.auth_type != AuthType.API_KEY:
            return None
        return self.get_parameter_value("key")

    @property
    def api_key_value(self) -> str | None:
        """Return the API Key secret value (may contain {{VariableName}})."""
        if self.auth_type != AuthType.API_KEY:
            return None
        return self.get_parameter_value("value")

    @property
    def api_key_location(self) -> ApiKeyLocation:
        """Return whether the API Key is added to Header or Query Parameter."""
        if self.auth_type != AuthType.API_KEY:
            return ApiKeyLocation.HEADER
        return ApiKeyLocation.from_raw(self.get_parameter_value("in"))

    def to_safe_summary(self) -> AuthSummary:
        """Build a display-safe AuthSummary with sensitive values masked."""
        norm_type = (self.raw_type or self.auth_type.value).strip().lower()
        details: list[tuple[str, str]] = []
        for param in self.parameters:
            if not param.key:
                continue
            value_str = "" if param.value is None else str(param.value)
            if _should_mask_auth_parameter(norm_type, param.key, self.auth_type):
                display_value = mask_secret(value_str)
            else:
                display_value = value_str
            details.append((param.key, display_value))
        return AuthSummary(auth_type=norm_type or "inherit", details=tuple(details))

    def to_postman_dict(self) -> dict[str, Any]:
        """Serialize back to a Postman v2.1 auth dict preserving all properties."""
        result: dict[str, Any] = {
            key: copy.deepcopy(val) for key, val in self.extra_properties
        }
        result["type"] = self.raw_type
        if self.parameters or self.has_block:
            result[self.raw_type] = [param.to_postman_dict() for param in self.parameters]
        return result


@dataclass(frozen=True)
class ResolvedAuth:
    """Effective authentication resolved for a request along the collection hierarchy."""

    config: AuthConfig
    source: AuthSource
    source_name: str = ""
    explicit_noauth: bool = False
    warnings: tuple[str, ...] = ()

    def __repr__(self) -> str:
        """Return a safe representation with sensitive values masked."""
        return (
            f"ResolvedAuth(auth_type={self.config.auth_type.value!r}, "
            f"source={self.source.value!r}, source_name={self.source_name!r}, "
            f"explicit_noauth={self.explicit_noauth!r})"
        )

    def to_safe_summary(self) -> AuthSummary:
        """Return a display-safe AuthSummary for UI rendering or diagnostics."""
        return self.config.to_safe_summary()
