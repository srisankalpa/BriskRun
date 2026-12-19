"""Unit tests for centralized Loguru logging configuration."""

from pathlib import Path

from loguru import logger
import pytest

from src.main import run_app
from src.models.app_settings import AppSettings
from src.services.logging_service import (
    LOG_FILE_NAME,
    configure_logging,
    log_exception,
    shutdown_logging,
)
from src.services.settings_service import SettingsService
from src.utils.secret_masker import MASKED_VALUE


def test_configure_logging_creates_directory_and_file(tmp_path: Path) -> None:
    """Configuring logging should auto-create the log directory and write entries."""
    log_dir = tmp_path / "nested" / "logs"

    try:
        log_file = configure_logging(log_dir, level="INFO", enable_console=False)
        logger.info("BriskRun startup test entry")
    finally:
        shutdown_logging()

    assert log_dir.is_dir()
    assert log_file == log_dir / LOG_FILE_NAME
    assert log_file.is_file()

    content = log_file.read_text(encoding="utf-8")
    assert "INFO" in content
    assert "BriskRun startup test entry" in content
    # Verify timestamp prefix (YYYY-MM-DD HH:mm:ss.SSS) is present.
    assert content[:4].isdigit()
    assert " | INFO" in content


def test_configure_logging_masks_secrets_in_log_messages(tmp_path: Path) -> None:
    """Sensitive values passed in log messages must never appear in log files."""
    log_dir = tmp_path / "logs"
    raw_token = "tok_live_very_secret_value"
    raw_password = "ultraSecretPassword99"
    raw_api_key = "ak_secret_456789"

    try:
        log_file = configure_logging(log_dir, level="DEBUG", enable_console=False)
        logger.info(f"Authorization: Bearer {raw_token}")
        logger.debug(f"Login failed password={raw_password} x-api-key={raw_api_key}")
    finally:
        shutdown_logging()

    content = log_file.read_text(encoding="utf-8")
    assert raw_token not in content
    assert raw_password not in content
    assert raw_api_key not in content
    assert content.count(MASKED_VALUE) >= 3


def test_log_exception_omits_local_secret_values(tmp_path: Path) -> None:
    """Exception logging must not dump local variable secrets into tracebacks."""
    log_dir = tmp_path / "logs"
    local_secret = "do_not_leak_this_local_password"

    try:
        log_file = configure_logging(log_dir, level="ERROR", enable_console=False)
        try:
            password = local_secret
            raise RuntimeError(f"Connection failed for password={password}")
        except RuntimeError as error:
            log_exception("Handled runtime error", error)
    finally:
        shutdown_logging()

    content = log_file.read_text(encoding="utf-8")
    assert "Handled runtime error" in content
    assert "RuntimeError" in content
    assert local_secret not in content


def test_configure_logging_rejects_empty_level(tmp_path: Path) -> None:
    """An empty log level string should raise a ValueError."""
    with pytest.raises(ValueError, match="Log level"):
        configure_logging(tmp_path / "logs", level="   ", enable_console=False)


def test_configure_logging_requires_path_instance() -> None:
    """Log directory must be a pathlib.Path instance."""
    with pytest.raises(TypeError, match="log_directory"):
        configure_logging("logs", enable_console=False)  # type: ignore[arg-type]


def test_logging_masks_secrets_in_file_and_console(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Secrets and URL credentials must be masked in both file and console sinks."""
    log_dir = tmp_path / "logs"
    raw_token = "tok_console_and_file_secret"
    raw_url_password = "urlSecretValue88"

    try:
        log_file = configure_logging(log_dir, level="INFO", enable_console=True)
        logger.info(
            "Calling https://svcuser:{}@example.com with Bearer {}",
            raw_url_password,
            raw_token,
        )
    finally:
        shutdown_logging()

    file_content = log_file.read_text(encoding="utf-8")
    console_output = capsys.readouterr().err

    for destination in (file_content, console_output):
        assert raw_token not in destination
        assert raw_url_password not in destination
        assert f"Bearer {MASKED_VALUE}" in destination
        assert f"https://{MASKED_VALUE}:{MASKED_VALUE}@example.com" in destination


def test_run_app_handles_logging_initialization_failure(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Startup should handle log directory failures without raising unhandled errors."""
    shown_dialogs: list[tuple[object, ...]] = []
    monkeypatch.setattr(
        "src.main.QMessageBox.critical",
        lambda *args: shown_dialogs.append(args),
    )

    blocking_file = tmp_path / "not_a_directory"
    blocking_file.write_text("blocks mkdir", encoding="utf-8")
    settings_service = SettingsService(
        AppSettings(log_directory=blocking_file / "logs")
    )

    exit_code = run_app(argv=["BriskRun"], settings_service=settings_service)
    stderr_output = capsys.readouterr().err

    assert exit_code == 1
    assert "Startup failed before logging was initialized" in stderr_output

