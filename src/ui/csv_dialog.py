"""Contextual CSV input and preview dialog with cancellable background loading."""

from pathlib import Path
import threading

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.models.collection_models import CsvPreview
from src.services.csv_preview_service import (
    CsvPreviewCancelledError,
    CsvPreviewService,
)


class _CsvPreviewWorker(QObject):
    """Run streaming CSV preview validation outside the GUI thread."""

    preview_ready = Signal(object)
    cancelled = Signal()

    def __init__(
        self,
        service: CsvPreviewService,
        file_path: Path,
        cancel_event: threading.Event,
    ) -> None:
        """Store service, target path, and cooperative cancellation event."""
        super().__init__()
        self._service = service
        self._file_path = file_path
        self._cancel_event = cancel_event

    def run(self) -> None:
        """Stream and validate the CSV file, stopping early if cancelled."""
        try:
            preview = self._service.load_preview(
                self._file_path,
                cancel_event=self._cancel_event,
            )
        except CsvPreviewCancelledError:
            self.cancelled.emit()
            return

        if self._cancel_event.is_set():
            self.cancelled.emit()
            return

        self.preview_ready.emit(preview)


class CsvInputDialog(QDialog):
    """Dedicated dialog for selecting, validating, and previewing a CSV file."""

    def __init__(
        self,
        preview_service: CsvPreviewService,
        current_preview: CsvPreview | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Initialize the CSV input dialog with an optional previously loaded preview."""
        super().__init__(parent)
        self._preview_service = preview_service
        self._preview: CsvPreview | None = current_preview
        self._accepted_preview: CsvPreview | None = current_preview
        self._was_cleared = False
        self._worker_thread: QThread | None = None
        self._worker: _CsvPreviewWorker | None = None
        self._cancel_event: threading.Event | None = None
        self._closing_after_cancel = False
        self._dialog_closed = False

        self.setWindowTitle("Load CSV Data")
        self.resize(760, 500)
        self.setMinimumSize(600, 380)

        self._build_ui()
        if current_preview is not None:
            self._render_preview(current_preview)

    @property
    def selected_preview(self) -> CsvPreview | None:
        """Return the preview confirmed by the user, or None if cleared."""
        return self._accepted_preview

    @property
    def was_cleared(self) -> bool:
        """Return True if the user explicitly cleared the active CSV."""
        return self._was_cleared

    def _build_ui(self) -> None:
        """Construct file chooser, validation metrics, and preview table."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        title = QLabel("Select CSV Input File")
        title_font = title.font()
        title_font.setPointSize(11)
        title_font.setBold(True)
        title.setFont(title_font)
        top_row.addWidget(title)
        top_row.addStretch()

        self._browse_button = QPushButton("Browse CSV...")
        self._browse_button.setObjectName("PrimaryButton")
        self._browse_button.clicked.connect(self._browse_csv)
        top_row.addWidget(self._browse_button)
        layout.addLayout(top_row)

        note = QLabel(
            "Preview displays only the first 10 data rows while validating and "
            "counting the full file without loading it into memory."
        )
        note.setObjectName("MutedText")
        note.setWordWrap(True)
        layout.addWidget(note)

        summary_group = QGroupBox("File Summary")
        grid = QGridLayout(summary_group)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(6)

        self._filename_label = QLabel("No file selected")
        self._status_label = QLabel("Waiting for CSV file")
        self._status_label.setObjectName("BadgeNeutral")
        self._status_label.setSizePolicy(
            QSizePolicy.Policy.Maximum,
            QSizePolicy.Policy.Fixed,
        )
        self._rows_label = QLabel("0")
        self._cols_label = QLabel("0")

        grid.addWidget(QLabel("Filename:"), 0, 0)
        grid.addWidget(self._filename_label, 0, 1)
        grid.addWidget(QLabel("Status:"), 0, 2)
        grid.addWidget(self._status_label, 0, 3)
        grid.addWidget(QLabel("Rows:"), 1, 0)
        grid.addWidget(self._rows_label, 1, 1)
        grid.addWidget(QLabel("Columns:"), 1, 2)
        grid.addWidget(self._cols_label, 1, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        layout.addWidget(summary_group)

        self._preview_table = QTableWidget(0, 0)
        self._preview_table.setAlternatingRowColors(True)
        self._preview_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._preview_table.verticalHeader().setVisible(True)
        self._preview_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        layout.addWidget(self._preview_table, stretch=1)

        button_row = QHBoxLayout()
        self._clear_button = QPushButton("Clear CSV")
        self._clear_button.setEnabled(self._preview is not None)
        self._clear_button.clicked.connect(self._on_clear)
        button_row.addWidget(self._clear_button)
        button_row.addStretch()

        self._cancel_button = QPushButton("Cancel")
        self._cancel_button.clicked.connect(self.reject)
        self._use_button = QPushButton("Use CSV")
        self._use_button.setObjectName("PrimaryButton")
        self._use_button.setEnabled(
            self._preview is not None and self._preview.is_valid
        )
        self._use_button.clicked.connect(self._on_use)
        button_row.addWidget(self._cancel_button)
        button_row.addWidget(self._use_button)
        layout.addLayout(button_row)

    def _is_worker_running(self) -> bool:
        """Return True when a background CSV preview thread is active."""
        return self._worker_thread is not None and self._worker_thread.isRunning()

    def _browse_csv(self) -> None:
        """Open a file picker and validate the selected CSV in a worker thread."""
        file_path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Select CSV File",
            "",
            "CSV Files (*.csv);;All Files (*)",
        )
        if not file_path_str:
            return
        self.start_preview_load(Path(file_path_str))

    def start_preview_load(self, file_path: Path) -> None:
        """Validate and preview file_path off the GUI thread."""
        if self._is_worker_running() or self._closing_after_cancel or self._dialog_closed:
            return

        cancel_event = threading.Event()
        self._cancel_event = cancel_event

        self._filename_label.setText(file_path.name)
        self._set_status_badge("Validating...", active=False, tooltip="Reading CSV file...")
        self._rows_label.setText("—")
        self._cols_label.setText("—")
        self._browse_button.setEnabled(False)
        self._clear_button.setEnabled(False)
        self._use_button.setEnabled(False)

        thread = QThread(self)
        worker = _CsvPreviewWorker(self._preview_service, file_path, cancel_event)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.preview_ready.connect(self._on_worker_finished)
        worker.preview_ready.connect(thread.quit)
        worker.cancelled.connect(self._on_worker_cancelled)
        worker.cancelled.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_worker_thread_finished)

        self._worker_thread = thread
        self._worker = worker
        thread.start()

    def _on_worker_finished(self, preview: CsvPreview) -> None:
        """Apply preview result emitted by the worker if cancellation is not active."""
        if self._dialog_closed or self._closing_after_cancel:
            return
        if self._cancel_event is not None and self._cancel_event.is_set():
            return
        self._browse_button.setEnabled(True)
        self.load_preview(preview)

    def _on_worker_cancelled(self) -> None:
        """Update UI safely when validation stops before completion."""
        if self._dialog_closed or self._closing_after_cancel:
            return
        self._browse_button.setEnabled(True)
        self._cancel_button.setEnabled(True)
        self._clear_button.setEnabled(self._preview is not None)
        self._use_button.setEnabled(
            self._preview is not None and self._preview.is_valid
        )
        self._set_status_badge("Cancelled", active=False, tooltip="Validation cancelled.")

    def _on_worker_thread_finished(self) -> None:
        """Release worker references and finish a pending cancelled close."""
        self._worker_thread = None
        self._worker = None
        self._cancel_event = None
        if self._closing_after_cancel and not self._dialog_closed:
            self._dialog_closed = True
            super().reject()

    def _request_cancel_and_close(self) -> None:
        """Request cooperative worker cancellation without blocking the UI thread."""
        if self._closing_after_cancel:
            return
        self._closing_after_cancel = True
        if self._cancel_event is not None:
            self._cancel_event.set()
        self._set_status_badge(
            "Cancelling...",
            active=False,
            tooltip="Stopping CSV validation...",
        )
        self._cancel_button.setEnabled(False)
        self._browse_button.setEnabled(False)
        self._clear_button.setEnabled(False)
        self._use_button.setEnabled(False)

    def load_preview(self, preview: CsvPreview) -> None:
        """Display a precomputed CsvPreview inside the dialog."""
        self._preview = preview
        self._was_cleared = False
        self._render_preview(preview)

    def _set_status_badge(self, text: str, active: bool, tooltip: str = "") -> None:
        """Update the validation status pill appearance and tooltip."""
        self._status_label.setText(text)
        self._status_label.setObjectName("BadgeActive" if active else "BadgeNeutral")
        self._status_label.setToolTip(tooltip)
        self._status_label.style().unpolish(self._status_label)
        self._status_label.style().polish(self._status_label)

    def _render_preview(self, preview: CsvPreview) -> None:
        """Update summary labels and preview table from preview data."""
        self._filename_label.setText(preview.filename)
        self._set_status_badge(
            "Valid" if preview.is_valid else "Invalid",
            active=preview.is_valid,
            tooltip=preview.status_message,
        )
        self._rows_label.setText(f"{preview.row_count:,}")
        self._cols_label.setText(str(preview.column_count))

        self._preview_table.clear()
        self._preview_table.setColumnCount(preview.column_count)
        self._preview_table.setRowCount(len(preview.rows))
        if preview.columns:
            self._preview_table.setHorizontalHeaderLabels(list(preview.columns))

        for row_idx, row in enumerate(preview.rows):
            for col_idx, cell in enumerate(row):
                self._preview_table.setItem(row_idx, col_idx, QTableWidgetItem(cell))

        self._preview_table.resizeColumnsToContents()
        self._clear_button.setEnabled(True)
        self._use_button.setEnabled(preview.is_valid)

    def _on_clear(self) -> None:
        """Clear the currently selected CSV preview."""
        if self._is_worker_running() or self._closing_after_cancel:
            return
        self._preview = None
        self._accepted_preview = None
        self._was_cleared = True
        self._filename_label.setText("No file selected")
        self._set_status_badge("Cleared", active=False)
        self._rows_label.setText("0")
        self._cols_label.setText("0")
        self._preview_table.clear()
        self._preview_table.setRowCount(0)
        self._preview_table.setColumnCount(0)
        self._clear_button.setEnabled(False)
        self._use_button.setEnabled(False)
        self._dialog_closed = True
        self.accept()

    def _on_use(self) -> None:
        """Accept the dialog only with a validated CSV preview."""
        if self._is_worker_running() or self._closing_after_cancel:
            return
        if self._preview is None or not self._preview.is_valid:
            return
        self._accepted_preview = self._preview
        self._was_cleared = False
        self._dialog_closed = True
        self.accept()

    def reject(self) -> None:
        """Cancel any active worker cooperatively before closing the dialog."""
        if self._is_worker_running() or self._closing_after_cancel:
            self._request_cancel_and_close()
            return
        self._dialog_closed = True
        super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Cancel any active worker cooperatively without blocking the UI thread."""
        if self._is_worker_running() or self._closing_after_cancel:
            self._request_cancel_and_close()
            event.ignore()
            return
        self._dialog_closed = True
        super().closeEvent(event)
