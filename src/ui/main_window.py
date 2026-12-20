"""Main application window for BriskRun (Phase 1.1)."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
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

from src.models.auth_models import AuthConfig, AuthSource
from src.models.collection_models import (
    CollectionLoadError,
    CollectionVariable,
    CsvPreview,
    FolderNode,
    ImportStatus,
    RequestSummary,
    StoredCollection,
)
from src.services.collection_export_service import default_export_filename
from src.services.collection_library_service import (
    CollectionLibraryError,
    CollectionLibraryService,
)
from src.services.collection_variable_validator import VariableValidationError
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
        self._selected_folder: FolderNode | None = None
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
        self._explorer.folder_selected.connect(self._on_folder_selected)
        self._explorer.collection_selected.connect(self._on_collection_selected)
        self._explorer.selection_cleared.connect(self._on_selection_cleared)
        self._explorer.remove_collection_requested.connect(self._on_remove_collection)

        self._workspace = RequestWorkspaceWidget()
        self._workspace.collection_panel.save_requested.connect(
            self._on_save_collection_variables
        )
        self._workspace.collection_panel.auth_save_requested.connect(
            self._on_save_collection_auth
        )
        self._workspace.collection_panel.export_requested.connect(
            self._on_export_collection
        )
        self._workspace.folder_auth_editor.save_requested.connect(
            self._on_save_folder_auth
        )
        self._workspace.request_auth_editor.save_requested.connect(
            self._on_save_request_auth
        )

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
                if self._workspace.collection_panel.active_collection_id == collection_id:
                    self._workspace.collection_panel.revert_changes()
                    self._workspace.collection_panel.auth_editor.revert_changes()
                self._workspace.folder_auth_editor.revert_changes()
                self._workspace.request_auth_editor.revert_changes()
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

    def _restore_current_tree_selection(self) -> None:
        """Re-highlight the active request, folder, or collection without signals."""
        if self._selected_collection is None:
            return
        col_id = self._selected_collection.metadata.collection_id
        if self._selected_request is not None:
            self._explorer.select_request(col_id, self._selected_request.id)
        elif self._selected_folder is not None and self._selected_folder.id:
            self._explorer.select_folder(col_id, self._selected_folder.id)
        else:
            self._explorer.select_collection(col_id)

    def _dirty_editor_info(self) -> tuple[str, object] | None:
        """Return (label, editor) for the first dirty editor, or None."""
        panel = self._workspace.collection_panel
        if panel.is_dirty:
            return "collection variable changes", panel
        if panel.is_auth_dirty:
            return "collection authentication changes", panel.auth_editor
        if self._workspace.folder_auth_editor.is_dirty:
            return "folder authentication changes", self._workspace.folder_auth_editor
        if self._workspace.request_auth_editor.is_dirty:
            return "request authentication changes", self._workspace.request_auth_editor
        return None

    def _confirm_unsaved_variable_changes(self, context_label: str) -> bool:
        """Prompt Save Changes / Discard Changes / Cancel for any dirty editor.

        Returns True only when safe to continue (no unsaved edits, saved cleanly,
        or discarded). Returns False on Cancel or if saving fails.
        """
        dirty = self._dirty_editor_info()
        if dirty is None:
            return True
        change_label, editor = dirty

        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Icon.Question)
        dialog.setWindowTitle("Unsaved Changes")
        dialog.setText(f"You have unsaved {change_label} {context_label}.")
        dialog.setInformativeText("What would you like to do?")
        save_button = dialog.addButton(
            "Save Changes", QMessageBox.ButtonRole.AcceptRole
        )
        discard_button = dialog.addButton(
            "Discard Changes", QMessageBox.ButtonRole.DestructiveRole
        )
        cancel_button = dialog.addButton(
            "Cancel", QMessageBox.ButtonRole.RejectRole
        )
        dialog.setDefaultButton(save_button)
        dialog.setEscapeButton(cancel_button)
        dialog.exec()

        clicked = dialog.clickedButton()
        if clicked is cancel_button or clicked is None:
            return False
        if clicked is discard_button:
            editor.revert_changes()  # type: ignore[attr-defined]
            return True
        if clicked is save_button:
            if hasattr(editor, "save_current_variables"):
                return bool(editor.save_current_variables()) and not editor.is_dirty  # type: ignore[attr-defined]
            return bool(editor.save_current_auth()) and not editor.is_dirty  # type: ignore[attr-defined]
        return False

    def _load_auth_context_safe(
        self,
        collection_id: str,
        scope: AuthSource,
        target_id: str = "",
    ) -> tuple[AuthConfig | None, object | None]:
        """Load direct and effective auth context from the library service."""
        try:
            return self._collection_library.load_auth_context(
                collection_id,
                scope,
                target_id=target_id,
            )
        except CollectionLibraryError as error:
            self.statusBar().showMessage(f"Could not load authentication: {error}")
            return None, None

    def _on_request_selected(
        self,
        request: RequestSummary,
        collection: StoredCollection | None,
    ) -> None:
        """Display the selected request with resolved auth context."""
        if (
            self._dirty_editor_info() is not None
            and not self._confirm_unsaved_variable_changes(
                "before switching to another request"
            )
        ):
            self._restore_current_tree_selection()
            return

        self._selected_request = request
        self._selected_folder = None
        self._selected_collection = collection
        direct_auth = None
        resolved_auth = None
        if collection is not None:
            direct_auth, resolved_auth = self._load_auth_context_safe(
                collection.metadata.collection_id,
                AuthSource.REQUEST,
                target_id=request.id,
            )
        self._workspace.show_request(
            request,
            collection,
            direct_auth=direct_auth,
            resolved_auth=resolved_auth,  # type: ignore[arg-type]
        )
        self._explorer.select_request(collection.metadata.collection_id, request.id) if collection else None
        self._update_run_button_state()
        self.statusBar().showMessage(f"{request.method.value} {request.name}")

    def _on_folder_selected(
        self,
        folder: FolderNode,
        collection: StoredCollection | None,
    ) -> None:
        """Display folder authentication editing view while keeping Run disabled."""
        if (
            self._dirty_editor_info() is not None
            and not self._confirm_unsaved_variable_changes(
                "before switching to another folder"
            )
        ):
            self._restore_current_tree_selection()
            return

        self._selected_request = None
        self._selected_folder = folder
        self._selected_collection = collection
        direct_auth = None
        resolved_auth = None
        if collection is not None and folder.id:
            direct_auth, resolved_auth = self._load_auth_context_safe(
                collection.metadata.collection_id,
                AuthSource.FOLDER,
                target_id=folder.id,
            )
        self._workspace.show_folder(
            folder,
            collection,
            direct_auth=direct_auth,
            resolved_auth=resolved_auth,  # type: ignore[arg-type]
        )
        if collection is not None and folder.id:
            self._explorer.select_folder(collection.metadata.collection_id, folder.id)
        self._update_run_button_state()
        self.statusBar().showMessage(f"Folder: {folder.name}")

    def _on_collection_selected(self, collection: StoredCollection) -> None:
        """Show collection overview, variables, and auth while keeping Run disabled."""
        panel = self._workspace.collection_panel
        is_same_collection = (
            panel.active_collection_id == collection.metadata.collection_id
            and self._selected_request is None
            and self._selected_folder is None
        )
        if (
            not is_same_collection
            and self._dirty_editor_info() is not None
            and not self._confirm_unsaved_variable_changes(
                "before switching to another collection"
            )
        ):
            self._restore_current_tree_selection()
            return

        self._selected_request = None
        self._selected_folder = None
        self._selected_collection = collection
        direct_auth, resolved_auth = self._load_auth_context_safe(
            collection.metadata.collection_id,
            AuthSource.COLLECTION,
        )
        self._workspace.show_collection(
            collection,
            direct_auth=direct_auth,
            resolved_auth=resolved_auth,  # type: ignore[arg-type]
        )
        self._explorer.select_collection(collection.metadata.collection_id)
        self._update_run_button_state()
        self.statusBar().showMessage(
            f"Collection: {collection.metadata.name} "
            f"({collection.metadata.request_count} requests, "
            f"{len(collection.variables)} variables)"
        )

    def _on_save_collection_variables(
        self,
        collection_id: str,
        variables: list[CollectionVariable],
    ) -> None:
        """Persist validated collection variable edits locally without touching source."""
        try:
            updated = self._collection_library.update_collection_variables(
                collection_id,
                variables,
            )
        except (VariableValidationError, CollectionLibraryError) as error:
            self._workspace.collection_panel.show_save_error(str(error))
            self.statusBar().showMessage("Could not save collection variables.")
            return

        direct_auth, resolved_auth = self._load_auth_context_safe(
            collection_id,
            AuthSource.COLLECTION,
        )
        self._selected_collection = updated
        self._workspace.show_collection(
            updated,
            direct_auth=direct_auth,
            resolved_auth=resolved_auth,  # type: ignore[arg-type]
        )
        self._restore_collections(select_collection_id=collection_id)
        self.statusBar().showMessage(
            f"Saved {len(updated.variables)} variable(s) for '{updated.metadata.name}'."
        )

    def _on_save_collection_auth(
        self,
        collection_id: str,
        auth_config: object,
    ) -> None:
        """Persist collection-level auth on the working collection only."""
        self._save_auth_edit(
            collection_id=collection_id,
            scope=AuthSource.COLLECTION,
            target_id="",
            auth_config=auth_config if isinstance(auth_config, AuthConfig) else None,
        )

    def _on_save_folder_auth(self, auth_config: object) -> None:
        """Persist folder-level auth on the working collection only."""
        if self._selected_collection is None or self._selected_folder is None:
            return
        self._save_auth_edit(
            collection_id=self._selected_collection.metadata.collection_id,
            scope=AuthSource.FOLDER,
            target_id=self._selected_folder.id,
            auth_config=auth_config if isinstance(auth_config, AuthConfig) else None,
        )

    def _on_save_request_auth(self, auth_config: object) -> None:
        """Persist request-level auth on the working collection only."""
        if self._selected_collection is None or self._selected_request is None:
            return
        self._save_auth_edit(
            collection_id=self._selected_collection.metadata.collection_id,
            scope=AuthSource.REQUEST,
            target_id=self._selected_request.id,
            auth_config=auth_config if isinstance(auth_config, AuthConfig) else None,
        )

    def _save_auth_edit(
        self,
        *,
        collection_id: str,
        scope: AuthSource,
        target_id: str,
        auth_config: AuthConfig | None,
    ) -> None:
        """Save auth edits atomically and refresh effective auth in the active editor."""
        editor_map = {
            AuthSource.COLLECTION: self._workspace.collection_panel.auth_editor,
            AuthSource.FOLDER: self._workspace.folder_auth_editor,
            AuthSource.REQUEST: self._workspace.request_auth_editor,
        }
        editor = editor_map[scope]
        try:
            updated = self._collection_library.update_auth(
                collection_id,
                scope,
                auth_config,
                target_id=target_id,
            )
        except CollectionLibraryError as error:
            editor.show_save_error(str(error))
            self.statusBar().showMessage("Could not save authentication settings.")
            return

        direct_auth, resolved_auth = self._load_auth_context_safe(
            collection_id,
            scope,
            target_id=target_id,
        )
        self._selected_collection = updated
        if resolved_auth is not None:
            editor.load_context(direct_auth, resolved_auth)  # type: ignore[arg-type]
        if scope == AuthSource.COLLECTION:
            self._workspace.collection_panel.update_auth_summary(updated.auth.auth_type)
        self._restore_collections(select_collection_id=collection_id)
        if scope == AuthSource.FOLDER and target_id:
            self._explorer.select_folder(collection_id, target_id)
        elif scope == AuthSource.REQUEST and target_id:
            self._explorer.select_request(collection_id, target_id)

        auth_type_label = "inherit" if auth_config is None else auth_config.raw_type
        self.statusBar().showMessage(
            f"Saved {scope.value} authentication ({auth_type_label})."
        )

    def _on_export_collection(self, collection_id: str) -> None:
        """Export a persisted collection as Postman Collection v2.1 JSON."""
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

        if (
            self._selected_collection is not None
            and self._selected_collection.metadata.collection_id == collection_id
            and self._dirty_editor_info() is not None
            and not self._confirm_unsaved_variable_changes("before exporting")
        ):
            return

        default_name = default_export_filename(target.metadata.name)
        output_path_str, _ = QFileDialog.getSaveFileName(
            self,
            "Export Postman Collection v2.1",
            default_name,
            "Postman Collection (*.json);;All Files (*)",
        )
        if not output_path_str:
            return

        output_path = Path(output_path_str)
        try:
            self._collection_library.export_collection(collection_id, output_path)
        except CollectionLibraryError as error:
            QMessageBox.warning(
                self,
                "Export Failed",
                f"Could not export '{target.metadata.name}'.\n\n{error}",
            )
            self.statusBar().showMessage(f"Export failed: {output_path.name}")
            return

        self.statusBar().showMessage(
            f"Exported '{target.metadata.name}' to '{output_path.name}'."
        )

    def closeEvent(self, event: QCloseEvent) -> None:
        """Prompt before discarding unsaved collection/auth edits on exit."""
        if not self._confirm_unsaved_variable_changes("before closing BriskRun"):
            event.ignore()
            return
        super().closeEvent(event)

    def _on_selection_cleared(self) -> None:
        """Reset workspace and Run button when nothing is selected."""
        if (
            self._dirty_editor_info() is not None
            and not self._confirm_unsaved_variable_changes(
                "before leaving this item"
            )
        ):
            self._restore_current_tree_selection()
            return

        self._selected_request = None
        self._selected_folder = None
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
            "<p><b>Current milestone:</b> Phase 2.2.2 — Authentication Editing UI</p>"
            f"<p><b>Local collections:</b> "
            f"{self._collection_library.storage_directory}</p>",
        )
