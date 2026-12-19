"""Contextual execution setup dialog (UI placeholder for future Phase 2–3)."""

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.models.collection_models import CsvPreview, RequestSummary, StoredCollection
from src.services.settings_service import SettingsService


class ExecutionSetupDialog(QDialog):
    """Modal setup view accommodating future CSV execution options."""

    def __init__(
        self,
        settings_service: SettingsService,
        request: RequestSummary | None = None,
        collection: StoredCollection | None = None,
        csv_preview: CsvPreview | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Initialize read-only/disabled execution configuration controls."""
        super().__init__(parent)
        self._settings = settings_service.settings
        self._request = request
        self._collection = collection
        self._csv_preview = csv_preview

        self.setWindowTitle("Execution Setup")
        self.resize(560, 440)
        self.setMinimumSize(480, 380)
        self._build_ui()

    def _build_ui(self) -> None:
        """Build disabled placeholders for future variable mapping and run settings."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        heading = QLabel("Prepare Request Execution")
        heading_font = heading.font()
        heading_font.setPointSize(11)
        heading_font.setBold(True)
        heading.setFont(heading_font)
        layout.addWidget(heading)

        notice = QLabel(
            "Preview layout only — CSV variable mapping and HTTP request execution "
            "are scheduled for Phases 2 and 3. No network requests will be sent."
        )
        notice.setObjectName("MutedText")
        notice.setWordWrap(True)
        layout.addWidget(notice)

        target_group = QGroupBox("Target && Input")
        target_form = QFormLayout(target_group)
        target_form.setVerticalSpacing(8)

        req_text = (
            f"{self._request.method.value}  {self._request.name}"
            if self._request is not None
            else "No request selected"
        )
        col_text = (
            self._collection.metadata.name if self._collection is not None else "—"
        )
        csv_text = (
            f"{self._csv_preview.filename} ({self._csv_preview.row_count:,} rows)"
            if self._csv_preview is not None
            else "No CSV loaded"
        )
        target_form.addRow("Collection:", QLabel(col_text))
        target_form.addRow("Request:", QLabel(req_text))
        target_form.addRow("CSV file:", QLabel(csv_text))

        mapping_combo = QComboBox()
        mapping_combo.addItem("Automatic {{Variable}} mapping (coming in Phase 2)")
        mapping_combo.setEnabled(False)
        target_form.addRow("Variable mapping:", mapping_combo)
        layout.addWidget(target_group)

        options_group = QGroupBox("Execution Parameters (Preview)")
        opt_form = QFormLayout(options_group)
        opt_form.setVerticalSpacing(8)

        timeout_spin = QDoubleSpinBox()
        timeout_spin.setSuffix(" s")
        timeout_spin.setValue(self._settings.request_timeout_seconds)
        timeout_spin.setEnabled(False)

        delay_spin = QDoubleSpinBox()
        delay_spin.setSuffix(" s")
        delay_spin.setValue(self._settings.delay_seconds)
        delay_spin.setEnabled(False)

        retry_spin = QSpinBox()
        retry_spin.setValue(self._settings.retry_count)
        retry_spin.setEnabled(False)

        mode_combo = QComboBox()
        mode_combo.addItem("Sequential (v1 default)")
        mode_combo.setEnabled(False)

        concurrency_spin = QSpinBox()
        concurrency_spin.setValue(self._settings.thread_count)
        concurrency_spin.setEnabled(False)

        opt_form.addRow("Request timeout:", timeout_spin)
        opt_form.addRow("Delay between requests:", delay_spin)
        opt_form.addRow("Retry count:", retry_spin)
        opt_form.addRow("Execution mode:", mode_combo)
        opt_form.addRow("Concurrency:", concurrency_spin)
        layout.addWidget(options_group)

        layout.addStretch()

        button_row = QHBoxLayout()
        button_row.addStretch()
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.reject)
        start_button = QPushButton("Start Execution")
        start_button.setObjectName("RunButton")
        start_button.setEnabled(False)
        start_button.setToolTip("Execution engine will be implemented in Phase 3.")
        button_row.addWidget(close_button)
        button_row.addWidget(start_button)
        layout.addLayout(button_row)
