"""Main application window for BriskRun (Phase 1 foundation)."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QFont, QKeySequence
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QLabel,
    QMainWindow,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from src.services.settings_service import SettingsService

WINDOW_TITLE = "BriskRun"
INITIAL_WINDOW_WIDTH = 920
INITIAL_WINDOW_HEIGHT = 600
MIN_WINDOW_WIDTH = 700
MIN_WINDOW_HEIGHT = 460


class MainWindow(QMainWindow):
    """Primary desktop window for the BriskRun API collection runner."""

    def __init__(self, settings_service: SettingsService, app_version: str) -> None:
        """Initialize the main window with read-only settings and menus."""
        super().__init__()
        self._settings_service = settings_service
        self._app_version = app_version

        self.setWindowTitle(WINDOW_TITLE)
        self.resize(INITIAL_WINDOW_WIDTH, INITIAL_WINDOW_HEIGHT)
        self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)

        self._build_menus()
        self._build_central_workspace()
        self._build_status_bar()

    def _build_menus(self) -> None:
        """Create the File and Help application menus."""
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("&File")
        exit_action = QAction("E&xit", self)
        exit_action.setShortcut(QKeySequence.StandardKey.Quit)
        exit_action.setStatusTip("Close BriskRun")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        help_menu = menu_bar.addMenu("&Help")
        about_action = QAction("&About BriskRun", self)
        about_action.setStatusTip("Show application information")
        about_action.triggered.connect(self._show_about_dialog)
        help_menu.addAction(about_action)

    def _build_central_workspace(self) -> None:
        """Construct the initial welcome and foundation status workspace."""
        container = QWidget(self)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(32, 28, 32, 24)
        layout.setSpacing(18)

        layout.addWidget(self._build_header_label())
        layout.addWidget(self._build_subtitle_label())
        layout.addWidget(self._build_overview_group())
        layout.addWidget(self._build_configuration_group())
        layout.addWidget(self._build_roadmap_note())
        layout.addStretch()

        self.setCentralWidget(container)

    def _build_header_label(self) -> QLabel:
        """Create the primary application heading label."""
        title_label = QLabel(WINDOW_TITLE)
        title_font = QFont()
        title_font.setPointSize(20)
        title_font.setBold(True)
        title_label.setFont(title_font)
        return title_label

    def _build_subtitle_label(self) -> QLabel:
        """Create the concise tagline explaining BriskRun's purpose."""
        subtitle_label = QLabel(
            "Run Postman Collection v2.1 requests against CSV data "
            "— offline, lightweight, and predictable."
        )
        subtitle_label.setWordWrap(True)
        return subtitle_label

    def _build_overview_group(self) -> QGroupBox:
        """Create a summary panel describing core workflow and principles."""
        group = QGroupBox("Core Workflow & Principles")
        layout = QVBoxLayout(group)
        layout.setSpacing(8)

        workflow_label = QLabel("<b>One CSV row → One API request</b>")
        workflow_label.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(workflow_label)

        details_label = QLabel(
            "BriskRun is designed for TechOps, QA, Support Engineers, and Developers "
            "who need reliable bulk API execution without cloud dependencies.\n\n"
            "• Offline-first with no accounts, login, or telemetry\n"
            "• Simple sequential execution in v1 for predictable runs\n"
            "• Centralized logging with automatic masking of sensitive values"
        )
        details_label.setWordWrap(True)
        layout.addWidget(details_label)
        return group

    def _build_configuration_group(self) -> QGroupBox:
        """Create a read-only display of active Phase 1 settings."""
        group = QGroupBox("Active Runtime Configuration (Read-Only)")
        form_layout = QFormLayout(group)
        form_layout.setVerticalSpacing(6)
        form_layout.setHorizontalSpacing(24)

        for label_text, value_text in self._settings_service.summary_fields():
            value_label = QLabel(value_text)
            value_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            form_layout.addRow(f"{label_text}:", value_label)

        return group

    def _build_roadmap_note(self) -> QLabel:
        """Create a footnote explaining the current Phase 1 scope."""
        note_label = QLabel(
            "Phase 1 (Project Foundation) is active. Postman collection import, "
            "CSV loading, variable replacement, request execution, and result exports "
            "will be added in upcoming milestones."
        )
        note_label.setWordWrap(True)
        return note_label

    def _build_status_bar(self) -> None:
        """Initialize the bottom status bar."""
        self.statusBar().showMessage(
            f"Ready — {WINDOW_TITLE} v{self._app_version} (Phase 1 Foundation)"
        )

    def _show_about_dialog(self) -> None:
        """Display the About BriskRun information dialog."""
        QMessageBox.about(
            self,
            f"About {WINDOW_TITLE}",
            f"<h3>{WINDOW_TITLE} v{self._app_version}</h3>"
            "<p>An open-source, offline-first desktop API runner for executing "
            "Postman Collection v2.1 requests against CSV data.</p>"
            "<p><b>Current milestone:</b> Phase 1 — Project Foundation</p>",
        )
