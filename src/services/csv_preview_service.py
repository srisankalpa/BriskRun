"""Lightweight streaming CSV preview and validation service."""

import csv
from pathlib import Path
import threading

from loguru import logger

from src.models.collection_models import CsvPreview

DEFAULT_PREVIEW_ROW_LIMIT = 10


class CsvPreviewCancelledError(Exception):
    """Raised when streaming CSV preview validation is cancelled cooperatively."""


def _check_cancelled(cancel_event: threading.Event | None, file_path: Path) -> None:
    """Raise CsvPreviewCancelledError when cancellation has been requested."""
    if cancel_event is not None and cancel_event.is_set():
        logger.info("CSV preview cancelled for '{}'.", file_path.name)
        raise CsvPreviewCancelledError(f"Cancelled CSV validation for '{file_path.name}'.")


class CsvPreviewService:
    """Inspect a CSV file incrementally without loading the full dataset into memory."""

    def __init__(self, preview_row_limit: int = DEFAULT_PREVIEW_ROW_LIMIT) -> None:
        """Initialize the service with the maximum number of preview rows."""
        if preview_row_limit <= 0:
            raise ValueError("preview_row_limit must be greater than zero.")
        self._preview_row_limit = preview_row_limit

    def load_preview(
        self,
        file_path: Path,
        cancel_event: threading.Event | None = None,
    ) -> CsvPreview:
        """Stream a CSV file to validate structure, count rows, and preview top rows.

        Args:
            file_path: Path to the CSV file to inspect.
            cancel_event: Optional event checked cooperatively during streaming.

        Raises:
            CsvPreviewCancelledError: If cancellation is requested before completion.
        """
        _check_cancelled(cancel_event, file_path)
        if not file_path.is_file():
            return CsvPreview(
                file_path=file_path,
                filename=file_path.name,
                is_valid=False,
                status_message="Selected CSV file does not exist.",
            )

        is_cancelled = cancel_event.is_set if cancel_event is not None else None

        try:
            with file_path.open("r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.reader(handle, strict=True)
                header = next(reader, None)
                _check_cancelled(cancel_event, file_path)
                if not header:
                    return CsvPreview(
                        file_path=file_path,
                        filename=file_path.name,
                        is_valid=False,
                        status_message="CSV file is empty or missing a header row.",
                    )

                columns = tuple(col.strip() for col in header)
                if all(not col for col in columns):
                    return CsvPreview(
                        file_path=file_path,
                        filename=file_path.name,
                        is_valid=False,
                        status_message="CSV header row contains no column names.",
                    )

                column_count = len(columns)
                preview_rows: list[tuple[str, ...]] = []
                row_count = 0
                mismatched_rows = 0

                for row in reader:
                    if is_cancelled is not None and is_cancelled():
                        logger.info("CSV preview cancelled for '{}'.", file_path.name)
                        raise CsvPreviewCancelledError(
                            f"Cancelled CSV validation for '{file_path.name}'."
                        )
                    if not row:
                        continue
                    row_count += 1
                    if len(row) != column_count:
                        mismatched_rows += 1
                    if len(preview_rows) < self._preview_row_limit:
                        preview_rows.append(tuple(row[:column_count]))
        except CsvPreviewCancelledError:
            raise
        except (OSError, UnicodeDecodeError, csv.Error) as error:
            logger.warning("Failed to preview CSV '{}': {}", file_path.name, error)
            return CsvPreview(
                file_path=file_path,
                filename=file_path.name,
                is_valid=False,
                status_message=f"Could not read CSV file: {error}",
            )

        _check_cancelled(cancel_event, file_path)

        if mismatched_rows > 0:
            status_message = (
                f"Invalid CSV: {mismatched_rows} row(s) have a different "
                f"column count than the header ({column_count})."
            )
            is_valid = False
        else:
            status_message = (
                f"Valid CSV — {row_count:,} row(s), {column_count} column(s)."
            )
            is_valid = True

        logger.info(
            "Previewed CSV '{}' ({} rows, {} columns, valid={}).",
            file_path.name,
            row_count,
            column_count,
            is_valid,
        )
        return CsvPreview(
            file_path=file_path,
            filename=file_path.name,
            is_valid=is_valid,
            status_message=status_message,
            columns=columns,
            rows=tuple(preview_rows),
            row_count=row_count,
            column_count=column_count,
        )
