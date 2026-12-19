"""Unit tests for the streaming CSV preview service."""

import csv
import os
from pathlib import Path
import threading
import time
import tracemalloc

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication
import pytest

from src.models.collection_models import CsvPreview
from src.services.csv_preview_service import (
    CsvPreviewCancelledError,
    CsvPreviewService,
)
from src.ui.csv_dialog import CsvInputDialog, _CsvPreviewWorker


def test_csv_preview_ten_row_file(tmp_path: Path) -> None:
    """A 10-row CSV should preview all 10 data rows and report accurate counts."""
    csv_file = tmp_path / "ten_rows.csv"
    lines = ["MemberId,Mobile,Points"]
    lines.extend(f"M{i},99999{i:05d},{i * 10}" for i in range(1, 11))
    csv_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    preview = CsvPreviewService(preview_row_limit=10).load_preview(csv_file)

    assert preview.is_valid is True
    assert preview.columns == ("MemberId", "Mobile", "Points")
    assert preview.column_count == 3
    assert preview.row_count == 10
    assert len(preview.rows) == 10
    assert preview.rows[0] == ("M1", "9999900001", "10")
    assert preview.rows[-1] == ("M10", "9999900010", "100")


def test_csv_preview_streams_limited_rows_and_counts_all(tmp_path: Path) -> None:
    """Preview should preserve column order, limit displayed rows, and count all rows."""
    csv_file = tmp_path / "members.csv"
    lines = ["MemberId,Mobile,Points"]
    lines.extend(f"M{i},99999{i:05d},{i * 10}" for i in range(1, 26))
    csv_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    service = CsvPreviewService(preview_row_limit=5)
    preview = service.load_preview(csv_file)

    assert preview.is_valid is True
    assert preview.filename == "members.csv"
    assert preview.columns == ("MemberId", "Mobile", "Points")
    assert preview.column_count == 3
    assert preview.row_count == 25
    assert len(preview.rows) == 5
    assert preview.rows[0] == ("M1", "9999900001", "10")


def test_csv_preview_100k_rows_stays_memory_bounded(tmp_path: Path) -> None:
    """100,000-row CSV should count accurately and retain only the first 10 rows."""
    csv_file = tmp_path / "large_100k.csv"
    with csv_file.open("w", encoding="utf-8", newline="") as handle:
        handle.write("MemberId,Mobile,Points,Tier\n")
        for idx in range(1, 100_001):
            handle.write(f"M{idx:06d},98{idx:08d},{idx % 1000},Gold\n")

    service = CsvPreviewService(preview_row_limit=10)
    tracemalloc.start()
    start = time.perf_counter()
    preview = service.load_preview(csv_file)
    elapsed = time.perf_counter() - start
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert preview.is_valid is True
    assert preview.row_count == 100_000
    assert preview.column_count == 4
    assert len(preview.rows) == 10
    assert preview.rows[0] == ("M000001", "9800000001", "1", "Gold")
    # Peak Python allocation during streaming should remain tiny (well under 5 MB).
    assert peak_bytes < 5 * 1024 * 1024
    print(f"100k CSV preview: {elapsed:.3f}s, peak={peak_bytes / 1024:.1f} KiB")


def test_csv_preview_handles_utf8_bom_and_trailing_blank_line(tmp_path: Path) -> None:
    """UTF-8 BOM should be stripped from the first header and blank lines skipped."""
    csv_file = tmp_path / "bom.csv"
    content = "MemberId,Name,Points\nM1,Alice,50\nM2,Bob,75\n\n"
    csv_file.write_bytes(content.encode("utf-8-sig"))

    preview = CsvPreviewService().load_preview(csv_file)

    assert preview.is_valid is True
    assert preview.columns == ("MemberId", "Name", "Points")
    assert not preview.columns[0].startswith("\ufeff")
    assert preview.row_count == 2


def test_csv_preview_reports_mismatched_columns(tmp_path: Path) -> None:
    """Rows with inconsistent column counts should produce a validation error."""
    csv_file = tmp_path / "bad_rows.csv"
    csv_file.write_text("Id,Name\n1,Alice\n2\n", encoding="utf-8")

    preview = CsvPreviewService().load_preview(csv_file)

    assert preview.is_valid is False
    assert preview.row_count == 2
    assert "column count" in preview.status_message.lower()


def test_csv_preview_rejects_malformed_and_invalid_encoding(tmp_path: Path) -> None:
    """Malformed CSV quotes, blank headers, and invalid UTF-8 bytes must fail cleanly."""
    malformed = tmp_path / "malformed.csv"
    malformed.write_text('Id,Name\n1,"unclosed quote\n', encoding="utf-8")
    malformed_preview = CsvPreviewService().load_preview(malformed)
    assert malformed_preview.is_valid is False
    assert "could not read" in malformed_preview.status_message.lower()

    blank_header = tmp_path / "blank_header.csv"
    blank_header.write_text(" , , \n1,2,3\n", encoding="utf-8")
    blank_preview = CsvPreviewService().load_preview(blank_header)
    assert blank_preview.is_valid is False
    assert "no column names" in blank_preview.status_message.lower()

    bad_utf8 = tmp_path / "binary.csv"
    bad_utf8.write_bytes(b"Id,Name\n1,\xff\xfe\n")
    binary_preview = CsvPreviewService().load_preview(bad_utf8)
    assert binary_preview.is_valid is False
    assert "could not read" in binary_preview.status_message.lower()


def test_csv_preview_handles_empty_and_missing_files(tmp_path: Path) -> None:
    """Empty and missing CSV files should return invalid previews without raising."""
    empty_file = tmp_path / "empty.csv"
    empty_file.write_text("", encoding="utf-8")

    service = CsvPreviewService()
    empty_preview = service.load_preview(empty_file)
    missing_preview = service.load_preview(tmp_path / "does_not_exist.csv")

    assert empty_preview.is_valid is False
    assert "empty" in empty_preview.status_message.lower()
    assert missing_preview.is_valid is False
    assert "not exist" in missing_preview.status_message.lower()


def test_csv_preview_rejects_non_positive_limit() -> None:
    """Preview row limit must be strictly positive."""
    with pytest.raises(ValueError, match="preview_row_limit"):
        CsvPreviewService(preview_row_limit=0)


def test_csv_preview_cancelled_before_start(tmp_path: Path) -> None:
    """Pre-set cancel event should raise immediately without returning a preview."""
    csv_file = tmp_path / "data.csv"
    csv_file.write_text("Id,Name\n1,Alice\n2,Bob\n", encoding="utf-8")

    cancel_event = threading.Event()
    cancel_event.set()

    with pytest.raises(CsvPreviewCancelledError):
        CsvPreviewService().load_preview(csv_file, cancel_event=cancel_event)


def test_csv_preview_cancellation_stops_early_and_closes_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cancelling mid-stream stops before EOF and closes the underlying file handle."""
    csv_file = tmp_path / "multi_row.csv"
    lines = ["Id,Name"] + [f"{i},User{i}" for i in range(1, 51)]
    csv_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    cancel_event = threading.Event()
    real_reader = csv.reader
    real_open = Path.open
    opened_handles: list[object] = []
    rows_yielded = 0

    def tracking_open(self: Path, *args: object, **kwargs: object) -> object:
        handle = real_open(self, *args, **kwargs)  # type: ignore[arg-type]
        opened_handles.append(handle)
        return handle

    def cancelling_reader(*args: object, **kwargs: object) -> object:
        nonlocal rows_yielded
        inner = real_reader(*args, **kwargs)  # type: ignore[arg-type]
        for row in inner:
            rows_yielded += 1
            # Trigger cancellation after the header and 3 data rows.
            if rows_yielded == 4:
                cancel_event.set()
            yield row

    monkeypatch.setattr(Path, "open", tracking_open)
    monkeypatch.setattr(csv, "reader", cancelling_reader)

    with pytest.raises(CsvPreviewCancelledError):
        CsvPreviewService().load_preview(csv_file, cancel_event=cancel_event)

    assert len(opened_handles) == 1
    assert opened_handles[0].closed is True  # type: ignore[attr-defined]
    assert rows_yielded < 51


def test_csv_worker_emits_cancelled_never_preview_ready(tmp_path: Path) -> None:
    """Worker must emit cancelled and never preview_ready when cancelled."""
    csv_file = tmp_path / "cancel_worker.csv"
    csv_file.write_text("Id,Name\n1,Alice\n2,Bob\n", encoding="utf-8")
    cancel_event = threading.Event()
    cancel_event.set()

    worker = _CsvPreviewWorker(CsvPreviewService(), csv_file, cancel_event)
    ready_calls: list[object] = []
    cancelled_calls: list[bool] = []
    worker.preview_ready.connect(ready_calls.append)
    worker.cancelled.connect(lambda: cancelled_calls.append(True))

    worker.run()

    assert ready_calls == []
    assert cancelled_calls == [True]


def test_csv_worker_suppresses_preview_ready_if_cancelled_after_load(
    tmp_path: Path,
) -> None:
    """If cancellation flips right as load_preview returns, preview_ready is suppressed."""
    csv_file = tmp_path / "race.csv"
    csv_file.write_text("Id\n1\n", encoding="utf-8")
    cancel_event = threading.Event()

    class RaceService(CsvPreviewService):
        def load_preview(
            self,
            file_path: Path,
            cancel_event: threading.Event | None = None,
        ) -> CsvPreview:
            if cancel_event is not None:
                cancel_event.set()
            return CsvPreview(
                file_path=file_path,
                filename=file_path.name,
                is_valid=True,
                status_message="Valid",
                columns=("Id",),
                rows=(("1",),),
                row_count=1,
                column_count=1,
            )

    worker = _CsvPreviewWorker(RaceService(), csv_file, cancel_event)
    ready_calls: list[object] = []
    cancelled_calls: list[bool] = []
    worker.preview_ready.connect(ready_calls.append)
    worker.cancelled.connect(lambda: cancelled_calls.append(True))

    worker.run()

    assert ready_calls == []
    assert cancelled_calls == [True]


def _ensure_qt_app() -> QApplication:
    """Return an existing QApplication or create an offscreen instance."""
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication(["BriskRun-CSV-Tests"])


def test_csv_dialog_cancel_is_non_blocking_and_cleans_up_thread(tmp_path: Path) -> None:
    """Cancelling while worker runs shows Cancelling..., ignores late data, and exits cleanly."""
    app = _ensure_qt_app()
    entered = threading.Event()
    release = threading.Event()

    class BlockingService(CsvPreviewService):
        def load_preview(
            self,
            file_path: Path,
            cancel_event: threading.Event | None = None,
        ) -> CsvPreview:
            entered.set()
            release.wait(timeout=5.0)
            if cancel_event is not None and cancel_event.is_set():
                raise CsvPreviewCancelledError("cancelled")
            return CsvPreview(
                file_path=file_path,
                filename=file_path.name,
                is_valid=True,
                status_message="Valid",
                columns=("Id",),
                rows=(("1",),),
                row_count=1,
                column_count=1,
            )

    dialog = CsvInputDialog(BlockingService())
    rejected_events: list[bool] = []
    dialog.rejected.connect(lambda: rejected_events.append(True))
    dialog.show()
    dialog.start_preview_load(tmp_path / "large.csv")
    assert entered.wait(timeout=2.0)

    # Trigger Cancel and close repeatedly — must return immediately without blocking.
    dialog.reject()
    dialog.reject()
    dialog.close()
    assert dialog._closing_after_cancel is True
    assert dialog._status_label.text() == "Cancelling..."
    assert dialog._cancel_button.isEnabled() is False
    assert dialog.selected_preview is None

    # Simulate a late preview_ready signal arriving after cancellation.
    stale_preview = CsvPreview(
        file_path=tmp_path / "large.csv",
        filename="large.csv",
        is_valid=True,
        status_message="Valid",
        columns=("Id",),
        rows=(("1",),),
        row_count=1,
        column_count=1,
    )
    dialog._on_worker_finished(stale_preview)
    assert dialog._preview is None
    assert dialog.selected_preview is None

    # Release the worker and wait deterministically for dialog rejection.
    loop = QEventLoop()
    dialog.rejected.connect(loop.quit)
    QTimer.singleShot(2000, loop.quit)
    release.set()
    loop.exec()

    assert rejected_events == [True]
    assert dialog._worker_thread is None
    assert dialog.selected_preview is None


def test_csv_dialog_normal_background_validation_succeeds(tmp_path: Path) -> None:
    """Normal non-cancelled background validation updates preview and enables Use CSV."""
    app = _ensure_qt_app()
    csv_file = tmp_path / "normal.csv"
    csv_file.write_text("Id,Name\n1,Alice\n2,Bob\n", encoding="utf-8")

    dialog = CsvInputDialog(CsvPreviewService())
    dialog.show()

    loop = QEventLoop()
    dialog.start_preview_load(csv_file)
    assert dialog._worker_thread is not None
    dialog._worker_thread.finished.connect(loop.quit)
    QTimer.singleShot(2000, loop.quit)
    loop.exec()
    app.processEvents()

    assert dialog._worker_thread is None
    assert dialog._status_label.text() == "Valid"
    assert dialog._rows_label.text() == "2"
    assert dialog._use_button.isEnabled() is True
    dialog._on_use()
    assert dialog.selected_preview is not None
    assert dialog.selected_preview.row_count == 2

