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

from src.models.collection_models import (
    KeyValuePair,
    RequestSummary,
    StoredCollection,
)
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
        self._stack.setCurrentIndex(0)

    @property
    def collection_panel(self) -> CollectionVariablesPanel:
        """Expose the contextual collection overview and variables panel."""
        return self._collection_panel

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
        self._auth_tab, self._auth_type_label, self._auth_table = self._build_auth_tab()
        self._body_tab, self._body_mode_label, self._body_editor = self._build_body_tab()

        self._tabs.addTab(self._params_table, "Params")
        self._tabs.addTab(self._headers_table, "Headers")
        self._tabs.addTab(self._auth_tab, "Auth")
        self._tabs.addTab(self._body_tab, "Body")
        layout.addWidget(self._tabs, stretch=1)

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

    def _build_auth_tab(self) -> tuple[QWidget, QLabel, QTableWidget]:
        """Create the read-only Authentication summary tab."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        type_label = QLabel("Auth type: inherit")
        font = type_label.font()
        font.setBold(True)
        type_label.setFont(font)

        note_label = QLabel(
            "Sensitive authentication values are masked in the viewer and logs."
        )
        note_label.setObjectName("MutedText")

        table = QTableWidget(0, 2)
        table.setHorizontalHeaderLabels(["Field", "Value"])
        table.verticalHeader().setVisible(False)
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        table.setColumnWidth(0, 190)

        layout.addWidget(type_label)
        layout.addWidget(note_label)
        layout.addWidget(table, stretch=1)
        return widget, type_label, table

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

    def show_collection(self, collection: StoredCollection) -> None:
        """Display the collection overview and variables editor."""
        self._collection_panel.show_collection(collection)
        self._stack.setCurrentIndex(2)

    def show_request(
        self,
        request: RequestSummary,
        collection: StoredCollection | None = None,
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

        self._auth_type_label.setText(f"Auth type: {request.auth.auth_type}")
        self._auth_table.setRowCount(len(request.auth.details))
        for row_idx, (field_name, field_value) in enumerate(request.auth.details):
            self._auth_table.setItem(row_idx, 0, QTableWidgetItem(field_name))
            self._auth_table.setItem(row_idx, 1, QTableWidgetItem(field_value))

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
