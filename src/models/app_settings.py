"""Typed application settings model for BriskRun."""

from dataclasses import dataclass
import math
from pathlib import Path

DEFAULT_REQUEST_TIMEOUT_SECONDS = 30.0
DEFAULT_RETRY_COUNT = 0
DEFAULT_DELAY_SECONDS = 0.0
DEFAULT_OUTPUT_DIRECTORY = Path("output")
DEFAULT_LOG_DIRECTORY = Path("logs")
V1_THREAD_COUNT = 1


def _is_real_number(value: object) -> bool:
    """Return True for finite int/float values while excluding booleans."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))


@dataclass(frozen=True)
class AppSettings:
    """Validated configuration values for a BriskRun session.

    Attributes:
        request_timeout_seconds: Maximum duration to wait for an HTTP response.
        retry_count: Number of retry attempts after a failed request.
        delay_seconds: Delay between sequential requests.
        output_directory: Directory where exported results will be written.
        log_directory: Directory where application log files are stored.
        thread_count: Execution worker count; fixed at 1 for sequential v1.
    """

    request_timeout_seconds: float = DEFAULT_REQUEST_TIMEOUT_SECONDS
    retry_count: int = DEFAULT_RETRY_COUNT
    delay_seconds: float = DEFAULT_DELAY_SECONDS
    output_directory: Path = DEFAULT_OUTPUT_DIRECTORY
    log_directory: Path = DEFAULT_LOG_DIRECTORY
    thread_count: int = V1_THREAD_COUNT

    def __post_init__(self) -> None:
        """Validate operational settings and enforce v1 single-threading."""
        if (
            not _is_real_number(self.request_timeout_seconds)
            or self.request_timeout_seconds <= 0
        ):
            raise ValueError("request_timeout_seconds must be a positive finite number.")

        if isinstance(self.retry_count, bool) or not isinstance(self.retry_count, int):
            raise ValueError("retry_count must be an integer.")
        if self.retry_count < 0:
            raise ValueError("retry_count must be zero or greater.")

        if not _is_real_number(self.delay_seconds) or self.delay_seconds < 0:
            raise ValueError("delay_seconds must be a non-negative finite number.")

        if not isinstance(self.output_directory, Path):
            raise TypeError("output_directory must be a pathlib.Path instance.")
        if not isinstance(self.log_directory, Path):
            raise TypeError("log_directory must be a pathlib.Path instance.")

        # V1 executes requests sequentially to keep complexity low (see DECISIONS.md).
        if (
            isinstance(self.thread_count, bool)
            or not isinstance(self.thread_count, int)
            or self.thread_count != V1_THREAD_COUNT
        ):
            raise ValueError(
                f"BriskRun v1 supports only single-threaded execution "
                f"(thread_count must be {V1_THREAD_COUNT})."
            )
