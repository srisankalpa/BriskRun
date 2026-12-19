"""Main application window for BriskRun (Phase 1.1)."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from src.models.collection_models import (
    CollectionLoadError,
    CsvPreview,
    ImportStatus,
    RequestSummary,
    StoredCollection,
)
from src.services.collection_library_service import (
    CollectionLibraryError,
    CollectionLibraryService,
)
from src.services.csv_preview_service import CsvPreviewService
from src.services.settings_service import SettingsService
from src.ui.branding import load_app_icon, load_brand_logo
from src.ui.collection_tree import CollectionExplorerPanel
from src.ui.csv_dialog import CsvInputDialog
from src.ui.execution_monitor_dialog import ExecutionMonitorDialog
from src.ui.execution_setup_dialog import ExecutionSetupDialog
from src.ui.request_workspace import RequestWorkspaceWidget
from src.ui.settings_dialog import SettingsDialog

WINDOW_TITLE = "BriskRun"
INITIAL_WINDOW_WIDTH = 1140
INITIAL_WINDOW_HEIGHT = 720
MIN_WINDOW_WIDTH = 860
MIN_WINDOW_HEIGHT = 540


class MainWindow(QMainWindow):
    """Primary desktop window with collection explorer and contextual workspace."""

    def __init__(
        self,
        settings_service: SettingsService,
        app_version: str,
        collection_library: CollectionLibraryService | None = None,
        csv_preview_service: CsvPreviewService | None = None,
    ) -> None:
        """Initialize UI layout and restore locally persisted collections."""
        super().__init__()
        self._settings_service = settings_service
        self._app_version = app_version
        self._collection_library = (
            collection_library
            if collection_library is not None
            else CollectionLibraryService()
        )
        self._csv_preview_service = (
            csv_preview_service
            if csv_preview_service is not None
            else CsvPreviewService()
        )

        self._collections: list[StoredCollection] = []
        self._selected_request: RequestSummary | None = None
        self._selected_collection: StoredCollection | None = None
        self._csv_preview: CsvPreview | None = None

        self.setWindowTitle(WINDOW_TITLE)
        self.resize(INITIAL_WINDOW_WIDTH, INITIAL_WINDOW_HEIGHT)
        self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)

        app_icon = load_app_icon()
        if app_icon is not None:
            self.setWindowIcon(app_icon)

        self._build_layout()
        self._build_status_bar()
        self._update_run_button_state()
        self._restore_collections()

    def _build_layout(self) -> None:
        """Assemble top header bar and resizable collection/workspace splitter."""
        root = QWidget(self)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_header_bar())

        self._splitter = QSplitter(Qt.Orientation.Horizontal)
        self._explorer = CollectionExplorerPanel()
        self._explorer.request_selected.connect(self._on_request_selected)
        self._explorer.collection_selected.connect(self._on_collection_selected)
        self._explorer.selection_cleared.connect(self._on_selection_cleared)
        self._explorer.remove_collection_requested.connect(self._on_remove_collection)

        self._workspace = RequestWorkspaceWidget()

        self._splitter.addWidget(self._explorer)
        self._splitter.addWidget(self._workspace)
        self._splitter.setStretchFactor(0, 0)
        self._splitter.setStretchFactor(1, 1)
        self._splitter.setSizes([285, 855])
        self._splitter.setChildrenCollapsible(False)

        root_layout.addWidget(self._splitter, stretch=1)
        self.setCentralWidget(root)

    def _build_header_bar(self) -> QWidget:
        """Create the clean top header with branding and contextual actions."""
        bar = QWidget()
        bar.setObjectName("HeaderBar")
        bar.setFixedHeight(54)

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(8)

        layout.addWidget(self._build_brand_widget())
        layout.addSpacing(14)

        self._import_button = QPushButton("Import Collection")
        self._import_button.setObjectName("PrimaryButton")
        self._import_button.setToolTip("Import a Postman Collection v2.1 JSON file")
        self._import_button.clicked.connect(self._on_import_collection)
        layout.addWidget(self._import_button)

        self._csv_button = QPushButton("Load CSV")
        self._csv_button.setToolTip("Select and preview a CSV input file")
        self._csv_button.clicked.connect(self._on_load_csv)
        layout.addWidget(self._csv_button)

        layout.addStretch()

        self._run_button = QPushButton("Run")
        self._run_button.setObjectName("RunButton")
        self._run_button.setEnabled(False)
        self._run_button.setToolTip("Select a request to open execution setup")
        self._run_button.clicked.connect(self._on_open_run_setup)
        layout.addWidget(self._run_button)

        self._executions_button = QPushButton("Executions")
        self._executions_button.setObjectName("SubtleButton")
        self._executions_button.setToolTip("Open execution monitor (no active run)")
        self._executions_button.clicked.connect(self._on_open_monitor)
        layout.addWidget(self._executions_button)

        self._settings_button = QPushButton("Settings")
        self._settings_button.setObjectName("SubtleButton")
        self._settings_button.setToolTip("View active runtime settings and storage path")
        self._settings_button.clicked.connect(self._on_open_settings)
        layout.addWidget(self._settings_button)

        self._help_button = QPushButton("Help")
        self._help_button.setObjectName("SubtleButton")
        self._help_button.setToolTip("About BriskRun")
        self._help_button.clicked.connect(self._show_about_dialog)
        layout.addWidget(self._help_button)

        return bar

    def _build_brand_widget(self) -> QWidget:
        """Display the BriskRun logo image from assets/brand with graceful fallback."""
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        logo_pixmap = load_brand_logo(height=28)
        if logo_pixmap is not None:
            logo_label = QLabel()
            logo_label.setPixmap(logo_pixmap)
            logo_label.setScaledContents(False)
            logo_label.setFixedSize(logo_pixmap.size())
            logo_label.setAccessibleName(WINDOW_TITLE)
            layout.addWidget(logo_label)
            return container

        wordmark = QLabel(WINDOW_TITLE)
        wordmark.setObjectName("BrandWordmark")
        layout.addWidget(wordmark)
        return container

    def _build_status_bar(self) -> None:
        """Initialize the bottom status bar with contextual CSV status."""
        status_bar = self.statusBar()
        status_bar.setContentsMargins(12, 2, 12, 2)

        self._csv_status_label = QLabel("No CSV loaded")
        self._csv_status_label.setObjectName("BadgeNeutral")
        status_bar.addPermanentWidget(self._csv_status_label)

        mode_label = QLabel(
            f"Sequential · {self._settings_service.settings.thread_count} thread"
        )
        mode_label.setObjectName("MutedText")
        status_bar.addPermanentWidget(mode_label)
        status_bar.showMessage("Ready")

    def _restore_collections(self, select_collection_id: str | None = None) -> None:
        """Load persisted collections from local storage and update the UI."""
        collections, errors = self._collection_library.load_all_collections()
        self._collections = collections
        self._explorer.set_collections(
            collections,
            select_collection_id=select_collection_id,
        )
        self._update_restore_status(collections, errors)

    def _update_restore_status(
        self,
        collections: list[StoredCollection],
        errors: list[CollectionLoadError],
    ) -> None:
        """Show a concise status summary after restoring local collections."""
        if errors:
            self.statusBar().showMessage(
                f"Restored {len(collections)} collection(s); "
                f"{len(errors)} saved file(s) could not be loaded (see logs)."
            )
            return
        if collections:
            self.statusBar().showMessage(
                f"Ready — {len(collections)} collection(s) loaded from local library"
            )
            return
        self.statusBar().showMessage(
            "Ready — Import a Postman Collection v2.1 to get started"
        )

    def _on_import_collection(self) -> None:
        """Prompt for a Postman Collection JSON file and save it locally."""
        file_path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Import Postman Collection v2.1",
            "",
            "JSON Files (*.json);;All Files (*)",
        )
        if not file_path_str:
            return

        source_path = Path(file_path_str)
        try:
            result = self._collection_library.import_collection(source_path)
        except CollectionLibraryError as error:
            QMessageBox.warning(
                self,
                "Import Failed",
                f"Could not import '{source_path.name}'.\n\n{error}",
            )
            self.statusBar().showMessage(f"Import failed: {source_path.name}")
            return

        self._restore_collections(
            select_collection_id=result.collection.metadata.collection_id
        )
        self.statusBar().showMessage(result.message)
        if result.status == ImportStatus.DUPLICATE_SKIPPED:
            QMessageBox.information(self, "Collection Already Imported", result.message)

    def _on_remove_collection(self, collection_id: str) -> None:
        """Confirm and delete a collection from the local library."""
        target = next(
            (
                item
                for item in self._collections
                if item.metadata.collection_id == collection_id
            ),
            None,
        )
        if target is None:
            return

        answer = QMessageBox.question(
            self,
            "Remove Collection",
            f"Remove '{target.metadata.name}' from the local BriskRun library?\n\n"
            "Your original source file will not be deleted.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            removed = self._collection_library.remove_collection(collection_id)
        except CollectionLibraryError as error:
            QMessageBox.warning(
                self,
                "Removal Failed",
                f"Could not remove '{target.metadata.name}'.\n\n{error}",
            )
            return

        if removed:
            if (
                self._selected_collection is not None
                and self._selected_collection.metadata.collection_id == collection_id
            ):
                self._on_selection_cleared()
            self._restore_collections()
            self.statusBar().showMessage(
                f"Removed '{target.metadata.name}' from local library."
            )

    def _can_open_run_setup(self) -> bool:
        """Return True only when both a request and a valid CSV are selected."""
        return (
            self._selected_request is not None
            and self._csv_preview is not None
            and self._csv_preview.is_valid
        )

    def _update_run_button_state(self) -> None:
        """Synchronize Run button availability and tooltip with active selections."""
        has_request = self._selected_request is not None
        has_valid_csv = self._csv_preview is not None and self._csv_preview.is_valid
        enabled = has_request and has_valid_csv
        self._run_button.setEnabled(enabled)
        if enabled and self._selected_request is not None:
            self._run_button.setToolTip(
                f"Open execution setup for '{self._selected_request.name}' (preview only)"
            )
        elif not has_request and not has_valid_csv:
            self._run_button.setToolTip(
                "Select a request and load a valid CSV file to enable Run"
            )
        elif not has_request:
            self._run_button.setToolTip("Select a request from a collection to enable Run")
        else:
            self._run_button.setToolTip("Load a valid CSV file to enable Run")

    def _apply_csv_preview(self, preview: CsvPreview | None) -> None:
        """Store a valid CSV preview (or clear it) and update status badge and Run."""
        if preview is not None and preview.is_valid:
            self._csv_preview = preview
            self._csv_status_label.setText(
                f"CSV: {preview.filename} ({preview.row_count:,} rows, "
                f"{preview.column_count} cols)"
            )
            self._csv_status_label.setObjectName("BadgeActive")
            self.statusBar().showMessage(preview.status_message)
        else:
            self._csv_preview = None
            self._csv_status_label.setText("No CSV loaded")
            self._csv_status_label.setObjectName("BadgeNeutral")
            self.statusBar().showMessage(
                preview.status_message if preview is not None else "CSV cleared"
            )
        self._csv_status_label.style().unpolish(self._csv_status_label)
        self._csv_status_label.style().polish(self._csv_status_label)
        self._update_run_button_state()

    def _on_request_selected(
        self,
        request: RequestSummary,
        collection: StoredCollection | None,
    ) -> None:
        """Display the selected request in the workspace and refresh Run state."""
        self._selected_request = request
        self._selected_collection = collection
        self._workspace.show_request(request, collection)
        self._update_run_button_state()
        self.statusBar().showMessage(f"{request.method.value} {request.name}")

    def _on_collection_selected(self, collection: StoredCollection) -> None:
        """Track collection selection while keeping Run disabled until request pick."""
        self._selected_request = None
        self._selected_collection = collection
        self._workspace.show_empty()
        self._update_run_button_state()
        self.statusBar().showMessage(
            f"Collection: {collection.metadata.name} "
            f"({collection.metadata.request_count} requests)"
        )

    def _on_selection_cleared(self) -> None:
        """Reset workspace and Run button when nothing is selected."""
        self._selected_request = None
        self._selected_collection = None
        self._workspace.show_empty()
        self._update_run_button_state()

    def _on_load_csv(self) -> None:
        """Open the contextual CSV input and preview dialog."""
        dialog = CsvInputDialog(
            preview_service=self._csv_preview_service,
            current_preview=self._csv_preview,
            parent=self,
        )
        if dialog.exec() != CsvInputDialog.DialogCode.Accepted:
            return

        if dialog.was_cleared:
            self._apply_csv_preview(None)
            return

        preview = dialog.selected_preview
        if preview is not None and preview.is_valid:
            self._apply_csv_preview(preview)
        else:
            self._apply_csv_preview(None)

    def _on_open_run_setup(self) -> None:
        """Open execution setup only when both a request and valid CSV are active."""
        if not self._can_open_run_setup():
            self._update_run_button_state()
            QMessageBox.information(
                self,
                "Execution Setup Unavailable",
                "Select a request from an imported collection and load a valid CSV file first.",
            )
            return

        dialog = ExecutionSetupDialog(
            settings_service=self._settings_service,
            request=self._selected_request,
            collection=self._selected_collection,
            csv_preview=self._csv_preview,
            parent=self,
        )
        dialog.exec()

    def _on_open_monitor(self) -> None:
        """Open the on-demand execution monitor dialog."""
        dialog = ExecutionMonitorDialog(parent=self)
        dialog.exec()

    def _on_open_settings(self) -> None:
        """Open the read-only application settings summary dialog."""
        dialog = SettingsDialog(
            settings_service=self._settings_service,
            collections_directory=self._collection_library.storage_directory,
            parent=self,
        )
        dialog.exec()

    def _show_about_dialog(self) -> None:
        """Display the About BriskRun dialog."""
        QMessageBox.about(
            self,
            f"About {WINDOW_TITLE}",
            f"<h3>{WINDOW_TITLE} v{self._app_version}</h3>"
            "<p>An open-source, offline-first desktop API runner for executing "
            "Postman Collection v2.1 requests against CSV data.</p>"
            "<p><b>Current milestone:</b> Phase 1.1 — UI Refinement &amp; "
            "Local Collection Persistence</p>"
            f"<p><b>Local collections:</b> "
            f"{self._collection_library.storage_directory}</p>",
        )
