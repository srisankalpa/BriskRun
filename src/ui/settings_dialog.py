"""Read-only application settings dialog."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.services.settings_service import SettingsService


class SettingsDialog(QDialog):
    """Display active BriskRun runtime settings and local storage paths."""

    def __init__(
        self,
        settings_service: SettingsService,
        collections_directory: Path,
        parent: QWidget | None = None,
    ) -> None:
        """Initialize the read-only settings summary dialog."""
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.resize(520, 320)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        group = QGroupBox("Active Configuration (Read-Only)")
        form = QFormLayout(group)
        form.setVerticalSpacing(8)
        form.setHorizontalSpacing(20)

        for label_text, value_text in settings_service.summary_fields():
            val_label = QLabel(value_text)
            val_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            form.addRow(f"{label_text}:", val_label)

        collections_label = QLabel(str(collections_directory))
        collections_label.setWordWrap(True)
        collections_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        form.addRow("Collections library:", collections_label)
        layout.addWidget(group)

        note = QLabel(
            "Settings editing and persistence are intentionally deferred to a future "
            "milestone. Execution remains single-threaded in v1."
        )
        note.setObjectName("MutedText")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()

        button_row = QHBoxLayout()
        button_row.addStretch()
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.accept)
        button_row.addWidget(close_button)
        layout.addLayout(button_row)
