"""Main workspace panel for inspecting a selected Postman request."""

import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.models.auth_models import AuthConfig, AuthSource, ResolvedAuth
from src.models.collection_models import (
    FolderNode,
    KeyValuePair,
    RequestSummary,
    StoredCollection,
)
from src.ui.auth_editor_widget import AuthEditorWidget
from src.ui.collection_variables_panel import CollectionVariablesPanel
from src.ui.theme import METHOD_COLORS
from src.utils.secret_masker import is_sensitive_header, mask_secret


class RequestWorkspaceWidget(QWidget):
    """Right-hand workspace showing either a calm empty state or request details."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Initialize empty state and tabbed request inspector."""
        super().__init__(parent)
        self.setObjectName("WorkspacePanel")
        self._stack = QStackedWidget(self)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self._stack)

        self._collection_panel = CollectionVariablesPanel(self)

        self._stack.addWidget(self._build_empty_state())
        self._stack.addWidget(self._build_request_view())
        self._stack.addWidget(self._collection_panel)
        self._stack.addWidget(self._build_folder_view())
        self._stack.setCurrentIndex(0)

    @property
    def collection_panel(self) -> CollectionVariablesPanel:
        """Expose the contextual collection overview and variables panel."""
        return self._collection_panel

    @property
    def request_auth_editor(self) -> AuthEditorWidget:
        """Expose the request-level authentication editor."""
        return self._request_auth_editor

    @property
    def folder_auth_editor(self) -> AuthEditorWidget:
        """Expose the folder-level authentication editor."""
        return self._folder_auth_editor

    def _build_empty_state(self) -> QWidget:
        """Create a quiet welcome view with no permanent empty dashboards."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(10)

        title = QLabel("One CSV row → One API request")
        title.setObjectName("EmptyTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        subtitle = QLabel(
            "Import a Postman Collection v2.1 or select a request from the sidebar "
            "to inspect its URL, parameters, headers, authentication, and body."
        )
        subtitle.setObjectName("MutedText")
        subtitle.setWordWrap(True)
        subtitle.setMaximumWidth(520)
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(title)
        layout.addWidget(subtitle)
        return page

    def _build_request_view(self) -> QWidget:
        """Create the Postman-inspired request header and tabbed detail inspector."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        self._breadcrumb_label = QLabel("")
        self._breadcrumb_label.setObjectName("MutedText")
        layout.addWidget(self._breadcrumb_label)

        self._request_title_label = QLabel("")
        title_font = self._request_title_label.font()
        title_font.setPointSize(13)
        title_font.setBold(True)
        self._request_title_label.setFont(title_font)
        layout.addWidget(self._request_title_label)

        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        self._method_badge = QLabel("GET")
        self._method_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._method_badge.setMinimumWidth(68)
        self._url_input = QLineEdit()
        self._url_input.setObjectName("UrlBar")
        self._url_input.setReadOnly(True)
        self._url_input.setPlaceholderText("No request URL defined")
        url_row.addWidget(self._method_badge)
        url_row.addWidget(self._url_input, stretch=1)
        layout.addLayout(url_row)

        self._tabs = QTabWidget()
        self._params_table = self._create_kv_table()
        self._headers_table = self._create_kv_table()
        self._request_auth_editor = AuthEditorWidget(
            scope=AuthSource.REQUEST,
            allow_inherit=True,
            parent=self,
        )
        self._body_tab, self._body_mode_label, self._body_editor = self._build_body_tab()

        self._tabs.addTab(self._params_table, "Params")
        self._tabs.addTab(self._headers_table, "Headers")
        self._tabs.addTab(self._request_auth_editor, "Auth")
        self._tabs.addTab(self._body_tab, "Body")
        layout.addWidget(self._tabs, stretch=1)

        return page

    def _build_folder_view(self) -> QWidget:
        """Create the lightweight folder authentication view."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        self._folder_breadcrumb_label = QLabel("")
        self._folder_breadcrumb_label.setObjectName("MutedText")
        layout.addWidget(self._folder_breadcrumb_label)

        self._folder_title_label = QLabel("")
        title_font = self._folder_title_label.font()
        title_font.setPointSize(13)
        title_font.setBold(True)
        self._folder_title_label.setFont(title_font)
        layout.addWidget(self._folder_title_label)

        self._folder_desc_label = QLabel("")
        self._folder_desc_label.setObjectName("MutedText")
        self._folder_desc_label.setWordWrap(True)
        layout.addWidget(self._folder_desc_label)

        self._folder_auth_editor = AuthEditorWidget(
            scope=AuthSource.FOLDER,
            allow_inherit=True,
            parent=self,
        )
        tabs = QTabWidget()
        tabs.addTab(self._folder_auth_editor, "Auth")
        layout.addWidget(tabs, stretch=1)
        return page

    def _create_kv_table(self) -> QTableWidget:
        """Create a read-only Key / Value / Description table."""
        table = QTableWidget(0, 3)
        table.setHorizontalHeaderLabels(["Key", "Value", "Description"])
        table.verticalHeader().setVisible(False)
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        table.setColumnWidth(0, 190)
        return table

    def _build_body_tab(self) -> tuple[QWidget, QLabel, QPlainTextEdit]:
        """Create the read-only Body preview tab."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        mode_label = QLabel("Mode: none")
        mode_label.setObjectName("MutedText")

        editor = QPlainTextEdit()
        editor.setReadOnly(True)
        editor.setPlaceholderText("This request has no body.")
        mono = QFont("Cascadia Code")
        mono.setStyleHint(QFont.StyleHint.Monospace)
        mono.setPointSizeF(9.5)
        editor.setFont(mono)

        layout.addWidget(mode_label)
        layout.addWidget(editor, stretch=1)
        return widget, mode_label, editor

    def show_empty(self) -> None:
        """Return the workspace to the calm empty state."""
        self._stack.setCurrentIndex(0)

    def show_collection(
        self,
        collection: StoredCollection,
        direct_auth: AuthConfig | None = None,
        resolved_auth: ResolvedAuth | None = None,
    ) -> None:
        """Display the collection overview, variables, and auth editor."""
        self._collection_panel.show_collection(
            collection,
            direct_auth=direct_auth,
            resolved_auth=resolved_auth,
        )
        self._stack.setCurrentIndex(2)

    def show_folder(
        self,
        folder: FolderNode,
        collection: StoredCollection | None = None,
        direct_auth: AuthConfig | None = None,
        resolved_auth: ResolvedAuth | None = None,
    ) -> None:
        """Display folder authentication editing view."""
        collection_name = collection.metadata.name if collection is not None else "Collection"
        self._folder_breadcrumb_label.setText(collection_name)
        self._folder_title_label.setText(folder.name)
        self._folder_desc_label.setText(folder.description)
        self._folder_desc_label.setVisible(bool(folder.description))
        if resolved_auth is not None:
            self._folder_auth_editor.load_context(direct_auth, resolved_auth)
        self._stack.setCurrentIndex(3)

    def show_request(
        self,
        request: RequestSummary,
        collection: StoredCollection | None = None,
        direct_auth: AuthConfig | None = None,
        resolved_auth: ResolvedAuth | None = None,
    ) -> None:
        """Populate the workspace tabs for the selected request."""
        collection_name = collection.metadata.name if collection is not None else "Collection"
        self._breadcrumb_label.setText(collection_name)
        self._request_title_label.setText(request.name)
        self._url_input.setText(request.url)
        self._url_input.setCursorPosition(0)

        fg_hex, bg_hex = METHOD_COLORS.get(request.method, METHOD_COLORS[next(iter(METHOD_COLORS))])
        self._method_badge.setText(request.method.value)
        self._method_badge.setStyleSheet(
            f"background-color: {bg_hex}; color: {fg_hex}; "
            f"border: 1px solid {bg_hex}; border-radius: 6px; "
            f"padding: 6px 10px; font-weight: 700; font-size: 9pt;"
        )

        self._populate_kv_table(self._params_table, request.params, mask_sensitive=False)
        self._populate_kv_table(self._headers_table, request.headers, mask_sensitive=True)
        self._tabs.setTabText(0, f"Params ({len(request.params)})" if request.params else "Params")
        self._tabs.setTabText(
            1, f"Headers ({len(request.headers)})" if request.headers else "Headers"
        )

        if resolved_auth is not None:
            self._request_auth_editor.load_context(direct_auth, resolved_auth)

        self._body_mode_label.setText(f"Mode: {request.body_mode}")
        self._body_editor.setPlainText(self._format_body_for_display(request.body_content))
        self._stack.setCurrentIndex(1)

    def _populate_kv_table(
        self,
        table: QTableWidget,
        rows: tuple[KeyValuePair, ...],
        mask_sensitive: bool,
    ) -> None:
        """Populate a read-only parameter or header table."""
        table.setRowCount(len(rows))
        muted = QColor("#94A3B8")
        for idx, pair in enumerate(rows):
            display_value = (
                mask_secret(pair.value)
                if mask_sensitive and is_sensitive_header(pair.key)
                else pair.value
            )
            key_item = QTableWidgetItem(pair.key)
            val_item = QTableWidgetItem(display_value)
            desc_item = QTableWidgetItem(pair.description)
            if pair.disabled:
                key_item.setForeground(muted)
                val_item.setForeground(muted)
                desc_item.setForeground(muted)
            table.setItem(idx, 0, key_item)
            table.setItem(idx, 1, val_item)
            table.setItem(idx, 2, desc_item)

    def _format_body_for_display(self, body_text: str) -> str:
        """Pretty-print valid JSON bodies for readability without altering non-JSON."""
        stripped = body_text.strip()
        if not stripped or stripped[0] not in {"{", "["}:
            return body_text
        try:
            parsed = json.loads(stripped)
            return json.dumps(parsed, indent=2, ensure_ascii=False)
        except json.JSONDecodeError:
            return body_text
