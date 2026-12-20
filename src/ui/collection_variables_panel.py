"""Collection overview and variable management panel (Phase 2.1)."""

from PySide6.QtCore import QModelIndex, Qt, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.models.auth_models import AuthConfig, AuthSource, ResolvedAuth
from src.models.collection_models import CollectionVariable, StoredCollection
from src.services.collection_variable_validator import (
    VariableValidationError,
    validate_collection_variables,
)
from src.ui.auth_editor_widget import AuthEditorWidget
from src.utils.secret_masker import is_sensitive_key

ROLE_VAR_META = Qt.ItemDataRole.UserRole + 1
MASK_DISPLAY = "••••••••"

_COL_ENABLED = 0
_COL_KEY = 1
_COL_VALUE = 2
_COL_CURRENT = 3
_COL_DESC = 4


class _SensitiveValueDelegate(QStyledItemDelegate):
    """Mask display and inline editing for sensitive variable values when hidden.

    Keeping masking strictly in the delegate ensures the underlying table item
    always retains the real value and can never accidentally save mask bullets.
    """

    def __init__(self, table: QTableWidget, parent: QWidget | None = None) -> None:
        """Bind the delegate to the variables table."""
        super().__init__(parent)
        self._table = table
        self._reveal_secrets = False

    @property
    def reveal_secrets(self) -> bool:
        """Return True when sensitive variable values are currently revealed."""
        return self._reveal_secrets

    def set_reveal_secrets(self, reveal: bool) -> None:
        """Toggle visibility of sensitive variable values and trigger repaint."""
        self._reveal_secrets = reveal
        self._table.viewport().update()

    def _should_mask_index(self, index: QModelIndex) -> bool:
        """Return True when the cell belongs to a sensitive key and is hidden."""
        if self._reveal_secrets or index.column() not in {_COL_VALUE, _COL_CURRENT}:
            return False
        key_item = self._table.item(index.row(), _COL_KEY)
        if key_item is None:
            return False
        return is_sensitive_key(key_item.text())

    def displayText(self, value: object, locale: object) -> str:  # type: ignore[override]
        """Defer masking to initStyleOption so row key lookup is available."""
        return super().displayText(value, locale)  # type: ignore[arg-type]

    def initStyleOption(self, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        """Replace painted text with mask bullets for hidden sensitive values."""
        super().initStyleOption(option, index)
        if self._should_mask_index(index) and option.text:
            option.text = MASK_DISPLAY

    def createEditor(
        self,
        parent: QWidget,
        option: QStyleOptionViewItem,
        index: QModelIndex,
    ) -> QWidget:
        """Use Password echo mode when editing a sensitive value while hidden."""
        editor = super().createEditor(parent, option, index)
        if isinstance(editor, QLineEdit) and self._should_mask_index(index):
            editor.setEchoMode(QLineEdit.EchoMode.Password)
        return editor


class CollectionVariablesPanel(QWidget):
    """Display collection overview and editable Postman v2.1 collection variables."""

    save_requested = Signal(str, list)
    auth_save_requested = Signal(str, object)
    export_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        """Initialize the collection overview and variables editor panel."""
        super().__init__(parent)
        self._collection: StoredCollection | None = None
        self._saved_snapshot: tuple[CollectionVariable, ...] = ()
        self._populating = False
        self._is_dirty = False

        self._build_ui()

    @property
    def is_dirty(self) -> bool:
        """Return True when the variables table has unsaved edits."""
        return self._is_dirty

    @property
    def is_auth_dirty(self) -> bool:
        """Return True when collection-level auth has unsaved edits."""
        return self._auth_editor.is_dirty

    @property
    def auth_editor(self) -> AuthEditorWidget:
        """Expose the collection-level authentication editor."""
        return self._auth_editor

    @property
    def active_collection_id(self) -> str | None:
        """Return the currently displayed collection ID, if any."""
        return (
            self._collection.metadata.collection_id
            if self._collection is not None
            else None
        )

    def _build_ui(self) -> None:
        """Construct collection header, Variables tab, and Overview tab."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        header_row = QHBoxLayout()
        header_row.setSpacing(12)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self._title_label = QLabel("")
        title_font = self._title_label.font()
        title_font.setPointSize(13)
        title_font.setBold(True)
        self._title_label.setFont(title_font)
        self._meta_label = QLabel("")
        self._meta_label.setObjectName("MutedText")
        title_col.addWidget(self._title_label)
        title_col.addWidget(self._meta_label)

        header_row.addLayout(title_col, stretch=1)
        self._export_button = QPushButton("Export Collection")
        self._export_button.setToolTip("Export collection as Postman Collection v2.1 JSON")
        self._export_button.clicked.connect(self._on_export_clicked)
        header_row.addWidget(self._export_button)
        layout.addLayout(header_row)

        self._auth_editor = AuthEditorWidget(
            scope=AuthSource.COLLECTION,
            allow_inherit=False,
            parent=self,
        )
        self._auth_editor.save_requested.connect(self._on_auth_save_requested)

        self._tabs = QTabWidget()
        self._tabs.addTab(self._build_variables_tab(), "Variables")
        self._tabs.addTab(self._auth_editor, "Auth")
        self._tabs.addTab(self._build_overview_tab(), "Overview")
        layout.addWidget(self._tabs, stretch=1)

    def _build_variables_tab(self) -> QWidget:
        """Create the editable collection variables table and action toolbar."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        self._add_button = QPushButton("Add Variable")
        self._add_button.clicked.connect(self.add_variable_row)
        self._delete_button = QPushButton("Delete Variable")
        self._delete_button.setObjectName("DangerSubtleButton")
        self._delete_button.clicked.connect(self.delete_selected_row)
        self._delete_button.setEnabled(False)

        self._toggle_secrets_button = QPushButton("Show Secrets")
        self._toggle_secrets_button.setCheckable(True)
        self._toggle_secrets_button.setToolTip(
            "Show or hide values for sensitive variables (e.g. Token, Password, APIKey)"
        )
        self._toggle_secrets_button.toggled.connect(self._on_toggle_secrets)

        self._status_badge = QLabel("Saved")
        self._status_badge.setObjectName("BadgeNeutral")

        self._revert_button = QPushButton("Revert")
        self._revert_button.setEnabled(False)
        self._revert_button.clicked.connect(self.revert_changes)

        self._save_button = QPushButton("Save Variables")
        self._save_button.setObjectName("PrimaryButton")
        self._save_button.setEnabled(False)
        self._save_button.clicked.connect(self._on_save_clicked)

        toolbar.addWidget(self._add_button)
        toolbar.addWidget(self._delete_button)
        toolbar.addWidget(self._toggle_secrets_button)
        toolbar.addStretch()
        toolbar.addWidget(self._status_badge)
        toolbar.addWidget(self._revert_button)
        toolbar.addWidget(self._save_button)
        layout.addLayout(toolbar)

        self._error_label = QLabel("")
        self._error_label.setStyleSheet(
            "color: #B91C1C; background-color: #FEE2E2; "
            "border: 1px solid #FECACA; border-radius: 6px; padding: 6px 10px;"
        )
        self._error_label.setWordWrap(True)
        self._error_label.setVisible(False)
        layout.addWidget(self._error_label)

        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(
            ["Enabled", "Variable", "Initial Value", "Current Value", "Description"]
        )
        self._table.verticalHeader().setVisible(False)
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(_COL_ENABLED, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(_COL_KEY, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(_COL_VALUE, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(_COL_CURRENT, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(_COL_DESC, QHeaderView.ResizeMode.Stretch)
        self._table.setColumnWidth(_COL_KEY, 180)
        self._value_delegate = _SensitiveValueDelegate(self._table, self._table)
        self._table.setItemDelegateForColumn(_COL_VALUE, self._value_delegate)
        self._table.setItemDelegateForColumn(_COL_CURRENT, self._value_delegate)
        self._table.itemChanged.connect(self._on_table_item_changed)
        self._table.itemSelectionChanged.connect(self._on_selection_changed)
        layout.addWidget(self._table, stretch=1)

        note = QLabel(
            "Reference variables in requests using {{VariableName}}. "
            "Variable values are stored locally and never written to application logs."
        )
        note.setObjectName("MutedText")
        note.setWordWrap(True)
        layout.addWidget(note)
        return widget

    def _build_overview_tab(self) -> QWidget:
        """Create a read-only summary tab for collection description, auth, and events."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        desc_group = QGroupBox("Description")
        desc_layout = QVBoxLayout(desc_group)
        self._desc_view = QPlainTextEdit()
        self._desc_view.setReadOnly(True)
        self._desc_view.setPlaceholderText("No collection description.")
        self._desc_view.setMaximumHeight(110)
        desc_layout.addWidget(self._desc_view)
        layout.addWidget(desc_group)

        meta_group = QGroupBox("Metadata && Configuration")
        self._meta_form = QFormLayout(meta_group)
        self._meta_form.setVerticalSpacing(6)
        self._meta_form.setHorizontalSpacing(20)
        self._auth_label = QLabel("inherit")
        self._events_label = QLabel("None")
        self._schema_label = QLabel("—")
        self._source_label = QLabel("—")
        self._meta_form.addRow("Source file:", self._source_label)
        self._meta_form.addRow("Schema:", self._schema_label)
        self._meta_form.addRow("Collection auth:", self._auth_label)
        self._meta_form.addRow("Scripts / events:", self._events_label)
        layout.addWidget(meta_group)
        layout.addStretch()
        return widget

    def show_collection(
        self,
        collection: StoredCollection,
        direct_auth: AuthConfig | None = None,
        resolved_auth: ResolvedAuth | None = None,
    ) -> None:
        """Load collection metadata, variables, and optional auth context."""
        self._collection = collection
        self._saved_snapshot = tuple(collection.variables)

        meta = collection.metadata
        self._title_label.setText(meta.name)
        self._meta_label.setText(
            f"{meta.request_count} request(s) · Source: {meta.original_filename}"
        )
        self._desc_view.setPlainText(collection.description)
        self._source_label.setText(meta.original_filename)
        self._schema_label.setText(meta.schema or "—")
        self._auth_label.setText(collection.auth.auth_type)
        if collection.events:
            summary = ", ".join(
                f"{event.listen} ({len(event.exec_lines)} line(s))"
                for event in collection.events
            )
            self._events_label.setText(summary)
        else:
            self._events_label.setText("None")

        if resolved_auth is not None:
            self._auth_editor.load_context(direct_auth, resolved_auth)

        self._toggle_secrets_button.setChecked(False)
        self._populate_table(self._saved_snapshot)
        self._clear_error()
        self._set_dirty(False)
        self._update_tab_label()

    def _on_auth_save_requested(self, auth_config: object) -> None:
        """Forward collection-level auth save request with active collection ID."""
        if self._collection is None:
            return
        self.auth_save_requested.emit(
            self._collection.metadata.collection_id,
            auth_config,
        )

    def _populate_table(self, variables: tuple[CollectionVariable, ...]) -> None:
        """Populate table rows from CollectionVariable models without marking dirty."""
        self._populating = True
        try:
            self._table.setRowCount(0)
            for variable in variables:
                self._append_row(variable)
        finally:
            self._populating = False
        self._on_selection_changed()

    def _append_row(self, variable: CollectionVariable) -> int:
        """Append a single variable row and return its row index."""
        row_idx = self._table.rowCount()
        self._table.insertRow(row_idx)

        enabled_item = QTableWidgetItem()
        enabled_item.setFlags(
            Qt.ItemFlag.ItemIsEnabled
            | Qt.ItemFlag.ItemIsSelectable
            | Qt.ItemFlag.ItemIsUserCheckable
        )
        enabled_item.setCheckState(
            Qt.CheckState.Checked if variable.enabled else Qt.CheckState.Unchecked
        )
        enabled_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

        key_item = QTableWidgetItem(variable.key)
        key_item.setData(
            ROLE_VAR_META,
            (variable.var_type or "string", variable.source_index),
        )
        val_item = QTableWidgetItem(variable.value)
        cur_item = QTableWidgetItem(
            "" if variable.current_value is None else variable.current_value
        )
        desc_item = QTableWidgetItem(variable.description)

        self._table.setItem(row_idx, _COL_ENABLED, enabled_item)
        self._table.setItem(row_idx, _COL_KEY, key_item)
        self._table.setItem(row_idx, _COL_VALUE, val_item)
        self._table.setItem(row_idx, _COL_CURRENT, cur_item)
        self._table.setItem(row_idx, _COL_DESC, desc_item)
        return row_idx

    def add_variable_row(self) -> int:
        """Append a blank editable variable row and focus its name cell."""
        self._populating = True
        try:
            row_idx = self._append_row(CollectionVariable(key=""))
        finally:
            self._populating = False
        self._table.setCurrentCell(row_idx, _COL_KEY)
        self._table.editItem(self._table.item(row_idx, _COL_KEY))
        self._clear_error()
        self._set_dirty(True)
        self._update_tab_label()
        return row_idx

    def delete_selected_row(self) -> None:
        """Delete the currently selected variable row."""
        row_idx = self._table.currentRow()
        if row_idx < 0:
            return
        self._table.removeRow(row_idx)
        self._clear_error()
        self._recompute_dirty_state()
        self._update_tab_label()

    def revert_changes(self) -> None:
        """Restore table rows to the last persisted collection variable snapshot."""
        self._populate_table(self._saved_snapshot)
        self._clear_error()
        self._set_dirty(False)
        self._update_tab_label()

    def read_variables_from_table(self) -> list[CollectionVariable]:
        """Collect all current table rows into CollectionVariable objects."""
        variables: list[CollectionVariable] = []
        for row_idx in range(self._table.rowCount()):
            enabled_item = self._table.item(row_idx, _COL_ENABLED)
            key_item = self._table.item(row_idx, _COL_KEY)
            val_item = self._table.item(row_idx, _COL_VALUE)
            cur_item = self._table.item(row_idx, _COL_CURRENT)
            desc_item = self._table.item(row_idx, _COL_DESC)

            meta = key_item.data(ROLE_VAR_META) if key_item is not None else None
            var_type = meta[0] if isinstance(meta, tuple) and len(meta) == 2 else "string"
            source_index = meta[1] if isinstance(meta, tuple) and len(meta) == 2 else None

            cur_text = cur_item.text() if cur_item is not None else ""
            # Preserve None when an entry never had a currentValue and remains blank.
            orig_had_current = source_index is not None and any(
                v.source_index == source_index and v.current_value is not None
                for v in self._saved_snapshot
            )
            current_value = cur_text if (cur_text != "" or orig_had_current) else None

            variables.append(
                CollectionVariable(
                    key=key_item.text() if key_item is not None else "",
                    value=val_item.text() if val_item is not None else "",
                    var_type=var_type,
                    description=desc_item.text() if desc_item is not None else "",
                    enabled=(
                        enabled_item.checkState() == Qt.CheckState.Checked
                        if enabled_item is not None
                        else True
                    ),
                    current_value=current_value,
                    source_index=source_index,
                )
            )
        return variables

    def save_current_variables(self) -> bool:
        """Validate current rows and emit save_requested if valid."""
        if self._collection is None:
            return False
        raw_variables = self.read_variables_from_table()
        try:
            validated = validate_collection_variables(raw_variables)
        except VariableValidationError as error:
            self._show_error(str(error))
            return False

        self._clear_error()
        self.save_requested.emit(
            self._collection.metadata.collection_id,
            list(validated),
        )
        return True

    def show_save_error(self, message: str) -> None:
        """Display a persistence failure message inline."""
        self._show_error(message)

    def update_auth_summary(self, auth_type: str) -> None:
        """Refresh the Overview tab's auth type label without touching Variables."""
        self._auth_label.setText(auth_type)

    def _on_save_clicked(self) -> None:
        """Validate and trigger saving the edited collection variables."""
        self.save_current_variables()

    def _on_export_clicked(self) -> None:
        """Emit export request for the currently displayed collection."""
        if self._collection is None:
            return
        self.export_requested.emit(self._collection.metadata.collection_id)

    def _on_toggle_secrets(self, checked: bool) -> None:
        """Show or hide sensitive variable values without modifying stored data."""
        self._value_delegate.set_reveal_secrets(checked)
        self._toggle_secrets_button.setText("Hide Secrets" if checked else "Show Secrets")

    def _on_table_item_changed(self, item: QTableWidgetItem) -> None:
        """Re-evaluate dirty status after any inline variable edit."""
        if self._populating:
            return
        if item.column() == _COL_KEY:
            self._table.viewport().update()
        self._clear_error()
        self._recompute_dirty_state()

    def _on_selection_changed(self) -> None:
        """Enable Delete Variable only when a table row is selected."""
        self._delete_button.setEnabled(self._table.currentRow() >= 0)

    def _recompute_dirty_state(self) -> None:
        """Compare live table rows against the last saved variable snapshot."""
        current = tuple(self.read_variables_from_table())
        self._set_dirty(current != self._saved_snapshot)

    def _set_dirty(self, dirty: bool) -> None:
        """Update status badge and Save/Revert button availability."""
        self._is_dirty = dirty
        self._save_button.setEnabled(dirty)
        self._revert_button.setEnabled(dirty)
        self._status_badge.setText("Unsaved changes" if dirty else "Saved")
        self._status_badge.setObjectName("BadgeActive" if dirty else "BadgeNeutral")
        self._status_badge.style().unpolish(self._status_badge)
        self._status_badge.style().polish(self._status_badge)

    def _update_tab_label(self) -> None:
        """Keep the Variables tab count aligned with table row count."""
        count = self._table.rowCount()
        self._tabs.setTabText(0, f"Variables ({count})" if count else "Variables")

    def _show_error(self, message: str) -> None:
        """Display an inline validation or save error banner."""
        self._error_label.setText(message)
        self._error_label.setVisible(True)

    def _clear_error(self) -> None:
        """Hide the inline error banner."""
        self._error_label.setText("")
        self._error_label.setVisible(False)
