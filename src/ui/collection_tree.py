"""Left sidebar collection explorer with search and HTTP method badges."""

from PySide6.QtCore import QModelIndex, QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.models.collection_models import (
    FolderNode,
    HttpMethod,
    RequestSummary,
    StoredCollection,
)
from src.ui.theme import METHOD_COLORS

ROLE_ITEM_KIND = Qt.ItemDataRole.UserRole + 1
ROLE_PAYLOAD = Qt.ItemDataRole.UserRole + 2
ROLE_HTTP_METHOD = Qt.ItemDataRole.UserRole + 3

KIND_COLLECTION = "collection"
KIND_FOLDER = "folder"
KIND_REQUEST = "request"


class HttpMethodDelegate(QStyledItemDelegate):
    """Render compact colored HTTP method pills for request tree rows."""

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex,
    ) -> None:
        """Draw method pill before the request label; use default rendering otherwise."""
        kind = index.data(ROLE_ITEM_KIND)
        raw_method = index.data(ROLE_HTTP_METHOD)
        if kind != KIND_REQUEST or raw_method is None:
            super().paint(painter, option, index)
            return

        method = (
            raw_method
            if isinstance(raw_method, HttpMethod)
            else HttpMethod.from_raw(str(raw_method))
        )

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#E0F2FE"))
            painter.drawRoundedRect(option.rect.adjusted(0, 1, -2, -1), 5, 5)
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#F1F5F9"))
            painter.drawRoundedRect(option.rect.adjusted(0, 1, -2, -1), 5, 5)

        fg_hex, bg_hex = METHOD_COLORS.get(method, METHOD_COLORS[HttpMethod.OTHER])
        badge_text = "DEL" if method == HttpMethod.DELETE else method.value[:5]
        badge_rect = QRect(
            option.rect.left() + 4,
            option.rect.top() + (option.rect.height() - 18) // 2,
            44,
            18,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(bg_hex))
        painter.drawRoundedRect(badge_rect, 4, 4)

        badge_font = QFont(option.font)
        badge_font.setPointSizeF(7.2)
        badge_font.setBold(True)
        painter.setFont(badge_font)
        painter.setPen(QColor(fg_hex))
        painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, badge_text)

        text_rect = option.rect.adjusted(54, 0, -4, 0)
        painter.setFont(option.font)
        painter.setPen(QColor("#0F172A"))
        elided = option.fontMetrics.elidedText(
            str(index.data(Qt.ItemDataRole.DisplayRole) or ""),
            Qt.TextElideMode.ElideRight,
            text_rect.width(),
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            elided,
        )
        painter.restore()


class CollectionExplorerPanel(QWidget):
    """Sidebar widget showing locally stored collections, folders, and requests."""

    request_selected = Signal(object, object)
    folder_selected = Signal(object, object)
    collection_selected = Signal(object)
    selection_cleared = Signal()
    remove_collection_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        """Initialize the collection explorer sidebar."""
        super().__init__(parent)
        self.setObjectName("SidebarPanel")
        self.setMinimumWidth(230)
        self._collections: list[StoredCollection] = []

        self._build_ui()

    def _build_ui(self) -> None:
        """Assemble sidebar header, search input, tree view, and empty state."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 10)
        layout.setSpacing(8)

        header_row = QHBoxLayout()
        title_label = QLabel("COLLECTIONS")
        title_label.setObjectName("SectionTitle")
        header_row.addWidget(title_label)
        header_row.addStretch()

        self._remove_button = QPushButton("Remove")
        self._remove_button.setObjectName("DangerSubtleButton")
        self._remove_button.setToolTip("Remove selected collection from local library")
        self._remove_button.setEnabled(False)
        self._remove_button.clicked.connect(self._on_remove_clicked)
        header_row.addWidget(self._remove_button)
        layout.addLayout(header_row)

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search collections or requests...")
        self._search_input.setClearButtonEnabled(True)
        self._search_input.textChanged.connect(self._apply_filter)
        layout.addWidget(self._search_input)

        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_empty_state())
        self._stack.addWidget(self._build_tree())
        layout.addWidget(self._stack, stretch=1)

    def _build_empty_state(self) -> QWidget:
        """Create a minimal empty-state prompt when no collections are stored."""
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(12, 36, 12, 12)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)

        label = QLabel("No collections yet")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = label.font()
        font.setBold(True)
        label.setFont(font)

        hint = QLabel("Click Import Collection above to save a Postman v2.1 file locally.")
        hint.setObjectName("MutedText")
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(label)
        layout.addWidget(hint)
        return container

    def _build_tree(self) -> QTreeWidget:
        """Create the expandable collection hierarchy tree widget."""
        tree = QTreeWidget()
        tree.setHeaderHidden(True)
        tree.setIndentation(16)
        tree.setAnimated(False)
        tree.setMouseTracking(True)
        tree.setItemDelegate(HttpMethodDelegate(tree))
        tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        tree.itemSelectionChanged.connect(self._on_selection_changed)
        tree.customContextMenuRequested.connect(self._show_context_menu)
        self._tree = tree
        return tree

    def set_collections(
        self,
        collections: list[StoredCollection],
        select_collection_id: str | None = None,
    ) -> None:
        """Populate the tree from stored collections and preserve clean UI state."""
        self._collections = list(collections)
        self._tree.blockSignals(True)
        try:
            self._tree.clear()

            target_item: QTreeWidgetItem | None = None
            for collection in self._collections:
                root_item = self._create_collection_item(collection)
                self._tree.addTopLevelItem(root_item)
                if select_collection_id == collection.metadata.collection_id:
                    target_item = root_item
                    root_item.setExpanded(True)

            self._stack.setCurrentIndex(1 if self._collections else 0)
            self._apply_filter(self._search_input.text())

            if target_item is not None:
                self._tree.setCurrentItem(target_item)
                self._remove_button.setEnabled(True)
            else:
                self._remove_button.setEnabled(False)
        finally:
            self._tree.blockSignals(False)

    def select_collection(self, collection_id: str) -> None:
        """Select a collection root item without emitting selection signals."""
        self._select_matching_item(collection_id, kind=KIND_COLLECTION, target_id="")

    def select_folder(self, collection_id: str, folder_id: str) -> None:
        """Select a nested folder item without emitting selection signals."""
        self._select_matching_item(collection_id, kind=KIND_FOLDER, target_id=folder_id)

    def select_request(self, collection_id: str, request_id: str) -> None:
        """Select a request item without emitting selection signals."""
        self._select_matching_item(collection_id, kind=KIND_REQUEST, target_id=request_id)

    def _select_matching_item(
        self,
        collection_id: str,
        *,
        kind: str,
        target_id: str,
    ) -> None:
        """Locate and highlight an item inside collection_id with signals blocked."""
        self._tree.blockSignals(True)
        try:
            for index in range(self._tree.topLevelItemCount()):
                root = self._tree.topLevelItem(index)
                if root is None:
                    continue
                payload = root.data(0, ROLE_PAYLOAD)
                if (
                    not isinstance(payload, StoredCollection)
                    or payload.metadata.collection_id != collection_id
                ):
                    continue
                if kind == KIND_COLLECTION:
                    self._tree.setCurrentItem(root)
                    self._remove_button.setEnabled(True)
                    return
                match = self._find_descendant(root, kind, target_id)
                if match is not None:
                    self._expand_ancestors(match)
                    self._tree.setCurrentItem(match)
                    self._remove_button.setEnabled(True)
                    return
        finally:
            self._tree.blockSignals(False)

    def _find_descendant(
        self,
        item: QTreeWidgetItem,
        target_kind: str,
        target_id: str,
    ) -> QTreeWidgetItem | None:
        """Recursively find a folder or request item by positional ID."""
        for idx in range(item.childCount()):
            child = item.child(idx)
            if child is None:
                continue
            kind = child.data(0, ROLE_ITEM_KIND)
            payload = child.data(0, ROLE_PAYLOAD)
            if kind == target_kind and hasattr(payload, "id") and payload.id == target_id:
                return child
            nested = self._find_descendant(child, target_kind, target_id)
            if nested is not None:
                return nested
        return None

    def _expand_ancestors(self, item: QTreeWidgetItem) -> None:
        """Ensure every parent folder of item is expanded."""
        parent = item.parent()
        while parent is not None:
            parent.setExpanded(True)
            parent = parent.parent()

    def _create_collection_item(self, collection: StoredCollection) -> QTreeWidgetItem:
        """Build a collection root tree item with all nested folders and requests."""
        count = collection.metadata.request_count
        item = QTreeWidgetItem([f"{collection.metadata.name}  ({count})"])
        item.setData(0, ROLE_ITEM_KIND, KIND_COLLECTION)
        item.setData(0, ROLE_PAYLOAD, collection)
        item.setToolTip(
            0,
            f"{collection.metadata.name}\n"
            f"Source file: {collection.metadata.original_filename}\n"
            f"Requests: {count}",
        )
        root_font = item.font(0)
        root_font.setBold(True)
        item.setFont(0, root_font)

        for folder in collection.folders:
            item.addChild(self._create_folder_item(folder))
        for request in collection.requests:
            item.addChild(self._create_request_item(request))
        return item

    def _create_folder_item(self, folder: FolderNode) -> QTreeWidgetItem:
        """Recursively construct tree items for a Postman folder."""
        item = QTreeWidgetItem([folder.name])
        item.setData(0, ROLE_ITEM_KIND, KIND_FOLDER)
        item.setData(0, ROLE_PAYLOAD, folder)
        for sub_folder in folder.folders:
            item.addChild(self._create_folder_item(sub_folder))
        for request in folder.requests:
            item.addChild(self._create_request_item(request))
        return item

    def _create_request_item(self, request: RequestSummary) -> QTreeWidgetItem:
        """Construct a leaf tree item for an individual HTTP request."""
        item = QTreeWidgetItem([request.name])
        item.setData(0, ROLE_ITEM_KIND, KIND_REQUEST)
        item.setData(0, ROLE_PAYLOAD, request)
        item.setData(0, ROLE_HTTP_METHOD, request.method.value)
        item.setToolTip(0, f"{request.method.value} {request.url}")
        return item

    def _apply_filter(self, query: str) -> None:
        """Filter tree items case-insensitively while revealing matching branches."""
        needle = query.strip().lower()
        for index in range(self._tree.topLevelItemCount()):
            root = self._tree.topLevelItem(index)
            if root is not None:
                self._filter_item(root, needle)

    def _filter_item(self, item: QTreeWidgetItem, needle: str) -> bool:
        """Return True if the item or any descendant matches needle."""
        own_text = item.text(0).lower()
        payload = item.data(0, ROLE_PAYLOAD)
        extra_text = (
            payload.url.lower() + " " + payload.method.value.lower()
            if isinstance(payload, RequestSummary)
            else ""
        )
        matches_self = not needle or needle in own_text or needle in extra_text

        child_matched = False
        for idx in range(item.childCount()):
            child = item.child(idx)
            if child is not None and self._filter_item(child, needle):
                child_matched = True

        visible = matches_self or child_matched
        item.setHidden(not visible)
        if needle and child_matched:
            item.setExpanded(True)
        return visible

    def _parent_collection_for_item(
        self,
        item: QTreeWidgetItem | None,
    ) -> StoredCollection | None:
        """Walk up the tree to find the owning StoredCollection."""
        cursor = item
        while cursor is not None:
            if cursor.data(0, ROLE_ITEM_KIND) == KIND_COLLECTION:
                payload = cursor.data(0, ROLE_PAYLOAD)
                return payload if isinstance(payload, StoredCollection) else None
            cursor = cursor.parent()
        return None

    def _on_selection_changed(self) -> None:
        """Emit typed selection signals and update the Remove button state."""
        selected = self._tree.selectedItems()
        if not selected:
            self._remove_button.setEnabled(False)
            self.selection_cleared.emit()
            return

        item = selected[0]
        kind = item.data(0, ROLE_ITEM_KIND)
        payload = item.data(0, ROLE_PAYLOAD)
        owning_collection = self._parent_collection_for_item(item)
        self._remove_button.setEnabled(owning_collection is not None)

        if kind == KIND_REQUEST and isinstance(payload, RequestSummary):
            self.request_selected.emit(payload, owning_collection)
        elif kind == KIND_FOLDER and isinstance(payload, FolderNode):
            self.folder_selected.emit(payload, owning_collection)
        elif kind == KIND_COLLECTION and isinstance(payload, StoredCollection):
            self.collection_selected.emit(payload)
        else:
            self.selection_cleared.emit()

    def _on_remove_clicked(self) -> None:
        """Emit removal request for the currently selected collection."""
        selected = self._tree.selectedItems()
        if not selected:
            return
        collection = self._parent_collection_for_item(selected[0])
        if collection is not None:
            self.remove_collection_requested.emit(collection.metadata.collection_id)

    def _show_context_menu(self, position: QPoint) -> None:
        """Offer Remove Collection on collection root items."""
        item = self._tree.itemAt(position)
        collection = self._parent_collection_for_item(item)
        if collection is None:
            return

        menu = QMenu(self)
        remove_action = menu.addAction("Remove from Local Library")
        chosen = menu.exec(self._tree.viewport().mapToGlobal(position))
        if chosen == remove_action:
            self.remove_collection_requested.emit(collection.metadata.collection_id)
