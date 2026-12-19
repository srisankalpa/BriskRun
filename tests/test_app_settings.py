"""Unit tests for application settings model and settings service."""

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from src.models.app_settings import (
    DEFAULT_DELAY_SECONDS,
    DEFAULT_LOG_DIRECTORY,
    DEFAULT_OUTPUT_DIRECTORY,
    DEFAULT_REQUEST_TIMEOUT_SECONDS,
    DEFAULT_RETRY_COUNT,
    V1_THREAD_COUNT,
    AppSettings,
)
from src.services.settings_service import SettingsService


def test_default_app_settings_values() -> None:
    """Default settings should use documented, safe baseline values."""
    settings = AppSettings()

    assert settings.request_timeout_seconds == DEFAULT_REQUEST_TIMEOUT_SECONDS
    assert settings.retry_count == DEFAULT_RETRY_COUNT
    assert settings.delay_seconds == DEFAULT_DELAY_SECONDS
    assert settings.output_directory == DEFAULT_OUTPUT_DIRECTORY
    assert settings.log_directory == DEFAULT_LOG_DIRECTORY
    assert settings.thread_count == V1_THREAD_COUNT == 1


def test_custom_app_settings_values(tmp_path: Path) -> None:
    """Custom valid settings should be stored as provided."""
    output_dir = tmp_path / "exports"
    log_dir = tmp_path / "custom_logs"

    settings = AppSettings(
        request_timeout_seconds=12.5,
        retry_count=3,
        delay_seconds=0.25,
        output_directory=output_dir,
        log_directory=log_dir,
        thread_count=1,
    )

    assert settings.request_timeout_seconds == 12.5
    assert settings.retry_count == 3
    assert settings.delay_seconds == 0.25
    assert settings.output_directory == output_dir
    assert settings.log_directory == log_dir
    assert settings.thread_count == 1


@pytest.mark.parametrize("invalid_thread_count", [0, -1, 2, 8, True])
def test_thread_count_is_fixed_at_one_for_v1(invalid_thread_count: int) -> None:
    """V1 configuration must reject any thread count other than 1."""
    with pytest.raises(ValueError, match="single-threaded"):
        AppSettings(thread_count=invalid_thread_count)


@pytest.mark.parametrize(
    "invalid_timeout",
    [0, -5.0, float("inf"), float("-inf"), float("nan"), True],
)
def test_invalid_timeout_raises_value_error(invalid_timeout: float) -> None:
    """Request timeout must be a positive finite number."""
    with pytest.raises(ValueError, match="request_timeout_seconds"):
        AppSettings(request_timeout_seconds=invalid_timeout)


@pytest.mark.parametrize("invalid_retries", [-1, 1.5, True])
def test_invalid_retry_count_raises_value_error(invalid_retries: object) -> None:
    """Retry count must be a non-negative integer."""
    with pytest.raises(ValueError, match="retry_count"):
        AppSettings(retry_count=invalid_retries)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "invalid_delay",
    [-0.1, float("inf"), float("nan"), False],
)
def test_invalid_delay_raises_value_error(invalid_delay: float) -> None:
    """Delay between requests must be a non-negative finite number."""
    with pytest.raises(ValueError, match="delay_seconds"):
        AppSettings(delay_seconds=invalid_delay)


def test_app_settings_is_immutable() -> None:
    """Settings instances should be frozen to prevent accidental mutation."""
    settings = AppSettings()

    with pytest.raises(FrozenInstanceError):
        settings.retry_count = 5  # type: ignore[misc]


def test_directory_fields_require_path_instances() -> None:
    """Directory settings must be explicit pathlib.Path instances."""
    with pytest.raises(TypeError, match="output_directory"):
        AppSettings(output_directory="output")  # type: ignore[arg-type]

    with pytest.raises(TypeError, match="log_directory"):
        AppSettings(log_directory="logs")  # type: ignore[arg-type]


def test_settings_service_exposes_settings_and_summary(tmp_path: Path) -> None:
    """SettingsService should return active settings and display-safe fields."""
    custom = AppSettings(
        request_timeout_seconds=15.0,
        retry_count=2,
        delay_seconds=0.5,
        output_directory=tmp_path / "out",
        log_directory=tmp_path / "logs",
    )
    service = SettingsService(settings=custom)

    assert service.settings == custom
    summary = dict(service.summary_fields())
    assert summary["Request timeout"] == "15 s"
    assert summary["Retry count"] == "2"
    assert summary["Delay between requests"] == "0.5 s"
    assert summary["Execution mode"] == "Sequential (1 thread)"
    assert summary["Output directory"] == str(tmp_path / "out")
    assert summary["Log directory"] == str(tmp_path / "logs")
