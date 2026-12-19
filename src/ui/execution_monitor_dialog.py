"""Contextual execution monitor dialog (hidden unless opened by user)."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class ExecutionMonitorDialog(QDialog):
    """On-demand execution monitor showing run status, metrics, and logs."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Initialize the idle execution monitor layout."""
        super().__init__(parent)
        self.setWindowTitle("Execution Monitor")
        self.resize(700, 460)
        self.setMinimumSize(560, 360)
        self._build_ui()

    def _build_ui(self) -> None:
        """Create metric slots, disabled run controls, and log area."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("Execution Monitor")
        title_font = title.font()
        title_font.setPointSize(11)
        title_font.setBold(True)
        title.setFont(title_font)

        status_badge = QLabel("Idle — No active execution")
        status_badge.setObjectName("BadgeNeutral")
        header.addWidget(title)
        header.addSpacing(8)
        header.addWidget(status_badge)
        header.addStretch()

        for label_text in ("Pause", "Resume", "Stop"):
            btn = QPushButton(label_text)
            btn.setEnabled(False)
            btn.setToolTip("Available when an execution is active.")
            header.addWidget(btn)
        layout.addLayout(header)

        metrics_group = QGroupBox("Run Metrics")
        grid = QGridLayout(metrics_group)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(8)

        metric_specs = (
            (0, 0, "Total requests", "—"),
            (0, 1, "Processed", "—"),
            (0, 2, "Successful", "—"),
            (1, 0, "Failed", "—"),
            (1, 1, "Pending", "—"),
            (1, 2, "Requests / sec", "—"),
            (2, 0, "Elapsed time", "—"),
            (2, 1, "Est. remaining", "—"),
            (2, 2, "Concurrency", "1"),
        )
        for row, col, name, value in metric_specs:
            cell = QVBoxLayout()
            cell.setSpacing(2)
            caption = QLabel(name)
            caption.setObjectName("MutedText")
            val_label = QLabel(value)
            val_font = val_label.font()
            val_font.setPointSize(10.5)
            val_font.setBold(True)
            val_label.setFont(val_font)
            cell.addWidget(caption)
            cell.addWidget(val_label)
            grid.addLayout(cell, row, col)
        layout.addWidget(metrics_group)

        logs_group = QGroupBox("Execution Logs")
        logs_layout = QVBoxLayout(logs_group)
        log_view = QPlainTextEdit()
        log_view.setReadOnly(True)
        log_view.setPlaceholderText("No execution logs available.")
        mono = QFont("Cascadia Code")
        mono.setStyleHint(QFont.StyleHint.Monospace)
        mono.setPointSizeF(9.0)
        log_view.setFont(mono)
        logs_layout.addWidget(log_view)
        layout.addWidget(logs_group, stretch=1)

        footer = QHBoxLayout()
        footer.addStretch()
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        close_btn.setDefault(True)
        close_btn.setFocus()
        footer.addWidget(close_btn)
        layout.addLayout(footer)
        log_view.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
