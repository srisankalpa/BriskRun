"""Centralized Loguru logging configuration for BriskRun."""

from pathlib import Path
import sys
import traceback
from typing import Any

from loguru import logger

from src.utils.secret_masker import mask_text

LOG_FILE_NAME = "briskrun.log"
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_LOG_ROTATION = "10 MB"
DEFAULT_LOG_RETENTION = "14 days"
LOG_FORMAT = (
    "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level:<8} | "
    "{name}:{function}:{line} | {message}"
)


def _mask_log_record(record: dict[str, Any]) -> None:
    """Scrub potential secrets from log messages before writing to any sink."""
    message = record.get("message")
    if isinstance(message, str):
        record["message"] = mask_text(message)


def configure_logging(
    log_directory: Path,
    level: str = DEFAULT_LOG_LEVEL,
    enable_console: bool = True,
) -> Path:
    """Configure centralized file and optional console logging with secret masking.

    Args:
        log_directory: Directory where ``briskrun.log`` will be created.
        level: Minimum Loguru level name (for example ``INFO`` or ``DEBUG``).
        enable_console: Whether to mirror logs to stderr when available.

    Returns:
        Path to the configured log file.
    """
    normalized_level = level.strip().upper()
    if not normalized_level:
        raise ValueError("Log level must be a non-empty string.")
    if not isinstance(log_directory, Path):
        raise TypeError("log_directory must be a pathlib.Path instance.")

    log_directory.mkdir(parents=True, exist_ok=True)
    log_file_path = log_directory / LOG_FILE_NAME

    logger.remove()
    logger.configure(patcher=_mask_log_record)

    # Disable backtrace/diagnose so local variable values (which may contain
    # credentials or tokens) are never dumped into exception tracebacks.
    logger.add(
        log_file_path,
        level=normalized_level,
        format=LOG_FORMAT,
        rotation=DEFAULT_LOG_ROTATION,
        retention=DEFAULT_LOG_RETENTION,
        encoding="utf-8",
        backtrace=False,
        diagnose=False,
    )

    if enable_console and sys.stderr is not None:
        logger.add(
            sys.stderr,
            level=normalized_level,
            format=LOG_FORMAT,
            backtrace=False,
            diagnose=False,
        )

    return log_file_path


def log_exception(message: str, error: BaseException | None = None) -> None:
    """Log an error message and sanitized traceback without leaking secrets."""
    safe_message = mask_text(message)
    active_error = error if error is not None else sys.exc_info()[1]
    if active_error is None:
        logger.error(safe_message)
        return

    # Scrub formatted traceback text because Loguru patchers only run on
    # record["message"], not on exception values appended by the sink.
    formatted_trace = "".join(
        traceback.format_exception(
            type(active_error),
            active_error,
            active_error.__traceback__,
        )
    ).rstrip()
    logger.error("{}\n{}", safe_message, mask_text(formatted_trace))


def shutdown_logging() -> None:
    """Flush pending log records and release all configured sinks."""
    logger.complete()
    logger.remove()
