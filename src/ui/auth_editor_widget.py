"""Reusable authentication editor widget for collection, folder, and request levels."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.models.auth_models import (
    ApiKeyLocation,
    AuthConfig,
    AuthSource,
    AuthType,
    ResolvedAuth,
)
from src.services.auth_resolver import build_auth_config

_TYPE_LABELS: dict[AuthType, str] = {
    AuthType.INHERIT: "Inherit from parent",
    AuthType.NO_AUTH: "No Auth",
    AuthType.BEARER: "Bearer Token",
    AuthType.BASIC: "Basic Auth",
    AuthType.API_KEY: "API Key",
}

_DISPLAY_AUTH_NAMES: dict[AuthType, str] = {
    AuthType.NO_AUTH: "No Auth",
    AuthType.BEARER: "Bearer Token",
    AuthType.BASIC: "Basic Auth",
    AuthType.API_KEY: "API Key",
}


class AuthEditorWidget(QWidget):
    """Edit Postman v2.1 authentication with default secret masking and inheritance info."""

    save_requested = Signal(object)

    def __init__(
        self,
        scope: AuthSource,
        allow_inherit: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        """Initialize the authentication editor for the given hierarchy scope."""
        super().__init__(parent)
        self._scope = scope
        self._allow_inherit = allow_inherit
        self._direct_config: AuthConfig | None = None
        self._resolved_auth: ResolvedAuth | None = None
        self._saved_type: AuthType = AuthType.INHERIT if allow_inherit else AuthType.NO_AUTH
        self._saved_fields: tuple[str, str, str, str, str, ApiKeyLocation] = (
            "",
            "",
            "",
            "",
            "",
            ApiKeyLocation.HEADER,
        )
        self._has_unsupported_saved = False
        self._populating = False
        self._is_dirty = False

        self._build_ui()

    @property
    def is_dirty(self) -> bool:
        """Return True when the editor holds unsaved authentication changes."""
        return self._is_dirty

    @property
    def scope(self) -> AuthSource:
        """Return the hierarchy scope edited by this widget."""
        return self._scope

    def _build_ui(self) -> None:
        """Construct effective-auth summary, type selector, forms, and action bar."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        self._effective_group = QGroupBox("Effective Authentication")
        eff_layout = QHBoxLayout(self._effective_group)
        eff_layout.setContentsMargins(12, 8, 12, 8)
        eff_layout.setSpacing(10)
        self._effective_badge = QLabel("No Auth")
        self._effective_badge.setObjectName("BadgeNeutral")
        self._effective_detail = QLabel("No authentication configured.")
        self._effective_detail.setObjectName("MutedText")
        self._effective_detail.setWordWrap(True)
        eff_layout.addWidget(self._effective_badge)
        eff_layout.addWidget(self._effective_detail, stretch=1)
        layout.addWidget(self._effective_group)

        self._unsupported_banner = QLabel("")
        self._unsupported_banner.setStyleSheet(
            "color: #92400E; background-color: #FEF3C7; "
            "border: 1px solid #FDE68A; border-radius: 6px; padding: 8px 10px;"
        )
        self._unsupported_banner.setWordWrap(True)
        self._unsupported_banner.setVisible(False)
        layout.addWidget(self._unsupported_banner)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        toolbar.addWidget(QLabel("Type:"))

        self._type_combo = QComboBox()
        allowed_types = (
            (AuthType.INHERIT, AuthType.NO_AUTH, AuthType.BEARER, AuthType.BASIC, AuthType.API_KEY)
            if self._allow_inherit
            else (AuthType.NO_AUTH, AuthType.BEARER, AuthType.BASIC, AuthType.API_KEY)
        )
        for auth_type in allowed_types:
            self._type_combo.addItem(_TYPE_LABELS[auth_type], auth_type.value)
        self._type_combo.setMinimumWidth(180)
        self._type_combo.currentIndexChanged.connect(self._on_type_changed)
        toolbar.addWidget(self._type_combo)
        toolbar.addStretch()

        self._status_badge = QLabel("Saved")
        self._status_badge.setObjectName("BadgeNeutral")
        self._revert_button = QPushButton("Revert")
        self._revert_button.setEnabled(False)
        self._revert_button.clicked.connect(self.revert_changes)
        self._save_button = QPushButton("Save Auth")
        self._save_button.setObjectName("PrimaryButton")
        self._save_button.setEnabled(False)
        self._save_button.clicked.connect(self.save_current_auth)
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

        self._forms_stack = QStackedWidget()
        self._forms_stack.addWidget(
            self._build_info_page(
                "Inherits authentication from the nearest parent folder or collection."
            )
        )
        self._forms_stack.addWidget(
            self._build_info_page(
                "Explicitly disables authentication and stops inheritance from parent levels."
            )
        )
        self._forms_stack.addWidget(self._build_bearer_page())
        self._forms_stack.addWidget(self._build_basic_page())
        self._forms_stack.addWidget(self._build_apikey_page())
        layout.addWidget(self._forms_stack)

        note = QLabel(
            "Supports {{VariableName}} placeholders. Credential values are masked by "
            "default and never written to application logs."
        )
        note.setObjectName("MutedText")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()

    def _build_info_page(self, text: str) -> QWidget:
        """Build a simple informational form page for Inherit and No Auth."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(2, 6, 2, 6)
        label = QLabel(text)
        label.setObjectName("MutedText")
        label.setWordWrap(True)
        layout.addWidget(label)
        return widget

    def _build_secret_row(self, placeholder: str) -> tuple[QWidget, QLineEdit, QPushButton]:
        """Create a masked input field paired with a Show/Hide toggle button."""
        row_widget = QWidget()
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(6)

        line_edit = QLineEdit()
        line_edit.setPlaceholderText(placeholder)
        line_edit.setEchoMode(QLineEdit.EchoMode.Password)
        line_edit.textChanged.connect(self._on_field_changed)

        toggle = QPushButton("Show")
        toggle.setCheckable(True)
        toggle.setFixedWidth(64)
        toggle.toggled.connect(
            lambda checked, edit=line_edit, btn=toggle: self._toggle_secret(edit, btn, checked)
        )

        row_layout.addWidget(line_edit, stretch=1)
        row_layout.addWidget(toggle)
        return row_widget, line_edit, toggle

    def _toggle_secret(self, edit: QLineEdit, button: QPushButton, reveal: bool) -> None:
        """Switch a single secret input between Password and Normal echo modes."""
        edit.setEchoMode(QLineEdit.EchoMode.Normal if reveal else QLineEdit.EchoMode.Password)
        button.setText("Hide" if reveal else "Show")

    def _build_bearer_page(self) -> QWidget:
        """Create the Bearer Token form."""
        widget = QWidget()
        form = QFormLayout(widget)
        form.setContentsMargins(2, 6, 2, 6)
        form.setHorizontalSpacing(18)
        row, self._bearer_token_edit, self._bearer_toggle = self._build_secret_row(
            "Enter token or {{Token}}"
        )
        form.addRow("Token:", row)
        return widget

    def _build_basic_page(self) -> QWidget:
        """Create the Basic Auth form."""
        widget = QWidget()
        form = QFormLayout(widget)
        form.setContentsMargins(2, 6, 2, 6)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(8)
        self._basic_username_edit = QLineEdit()
        self._basic_username_edit.setPlaceholderText("Enter username or {{Username}}")
        self._basic_username_edit.textChanged.connect(self._on_field_changed)
        pwd_row, self._basic_password_edit, self._basic_toggle = self._build_secret_row(
            "Enter password or {{Password}}"
        )
        form.addRow("Username:", self._basic_username_edit)
        form.addRow("Password:", pwd_row)
        return widget

    def _build_apikey_page(self) -> QWidget:
        """Create the API Key form with Header / Query Parameter selector."""
        widget = QWidget()
        form = QFormLayout(widget)
        form.setContentsMargins(2, 6, 2, 6)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(8)

        self._apikey_name_edit = QLineEdit()
        self._apikey_name_edit.setPlaceholderText("e.g. X-API-Key or api_key")
        self._apikey_name_edit.textChanged.connect(self._on_field_changed)

        val_row, self._apikey_value_edit, self._apikey_toggle = self._build_secret_row(
            "Enter key value or {{APIKey}}"
        )

        self._apikey_location_combo = QComboBox()
        self._apikey_location_combo.addItem("Header", ApiKeyLocation.HEADER.value)
        self._apikey_location_combo.addItem("Query Parameter", ApiKeyLocation.QUERY.value)
        self._apikey_location_combo.currentIndexChanged.connect(self._on_field_changed)

        form.addRow("Key:", self._apikey_name_edit)
        form.addRow("Value:", val_row)
        form.addRow("Add to:", self._apikey_location_combo)
        return widget

    def load_context(
        self,
        direct_config: AuthConfig | None,
        resolved_auth: ResolvedAuth,
    ) -> None:
        """Display direct configuration and resolver-computed effective auth."""
        self._direct_config = direct_config
        self._resolved_auth = resolved_auth
        self._has_unsupported_saved = (
            direct_config is not None and direct_config.auth_type == AuthType.UNSUPPORTED
        )
        self._update_effective_banner(resolved_auth)
        self._reset_secret_visibility()

        if direct_config is None or direct_config.is_inherit:
            self._saved_type = AuthType.INHERIT if self._allow_inherit else AuthType.NO_AUTH
            self._saved_fields = ("", "", "", "", "", ApiKeyLocation.HEADER)
        elif direct_config.auth_type == AuthType.UNSUPPORTED:
            # Do not silently convert unsupported auth to No Auth; keep existing
            # JSON intact until the user intentionally selects a supported type.
            self._saved_type = AuthType.UNSUPPORTED
            self._saved_fields = ("", "", "", "", "", ApiKeyLocation.HEADER)
        else:
            self._saved_type = direct_config.auth_type
            self._saved_fields = (
                direct_config.bearer_token or "",
                direct_config.basic_username or "",
                direct_config.basic_password or "",
                direct_config.api_key_name or "",
                direct_config.api_key_value or "",
                direct_config.api_key_location,
            )

        self._apply_saved_state_to_widgets()
        self._clear_error()
        self._set_dirty(False)

    def _update_effective_banner(self, resolved: ResolvedAuth) -> None:
        """Render the resolved effective auth type and inheritance source."""
        cfg = resolved.config
        if cfg.auth_type == AuthType.UNSUPPORTED:
            type_text = f"Unsupported ({cfg.raw_type})"
            is_active = False
        elif cfg.auth_type == AuthType.API_KEY:
            loc = "Query" if cfg.api_key_location == ApiKeyLocation.QUERY else "Header"
            type_text = f"API Key ({loc})"
            is_active = True
        else:
            type_text = _DISPLAY_AUTH_NAMES.get(cfg.auth_type, cfg.raw_type)
            is_active = cfg.auth_type != AuthType.NO_AUTH

        self._effective_badge.setText(type_text)
        self._effective_badge.setObjectName("BadgeActive" if is_active else "BadgeNeutral")
        self._effective_badge.style().unpolish(self._effective_badge)
        self._effective_badge.style().polish(self._effective_badge)

        if resolved.source == AuthSource.NONE:
            detail = "No authentication configured."
        elif resolved.explicit_noauth:
            if resolved.source == self._scope:
                detail = "Explicit No Auth — inheritance disabled."
            else:
                detail = (
                    f"Explicit No Auth inherited from '{resolved.source_name}' "
                    f"({resolved.source.value})."
                )
        elif resolved.source == self._scope:
            detail = f"Configured directly on this {self._scope.value}."
        else:
            detail = (
                f"Inherited from '{resolved.source_name}' ({resolved.source.value})."
            )
        self._effective_detail.setText(detail)

    def _reset_secret_visibility(self) -> None:
        """Re-mask all credential inputs so secrets stay hidden by default."""
        for toggle in (self._bearer_toggle, self._basic_toggle, self._apikey_toggle):
            toggle.setChecked(False)

    def _apply_saved_state_to_widgets(self) -> None:
        """Load the saved auth snapshot into form controls without marking dirty."""
        self._populating = True
        try:
            if self._has_unsupported_saved and self._direct_config is not None:
                self._unsupported_banner.setText(
                    f"Unsupported authentication type '{self._direct_config.raw_type}'. "
                    "Its existing configuration is preserved and will not be overwritten "
                    "unless you intentionally select a supported type and save."
                )
                self._unsupported_banner.setVisible(True)
                self._type_combo.setCurrentIndex(-1)
                self._forms_stack.setVisible(False)
            else:
                self._unsupported_banner.setVisible(False)
                self._forms_stack.setVisible(True)
                self._select_combo_value(self._type_combo, self._saved_type.value)
                self._switch_form_for_type(self._saved_type)

            token, user, pwd, key_name, key_val, location = self._saved_fields
            self._bearer_token_edit.setText(token)
            self._basic_username_edit.setText(user)
            self._basic_password_edit.setText(pwd)
            self._apikey_name_edit.setText(key_name)
            self._apikey_value_edit.setText(key_val)
            self._select_combo_value(self._apikey_location_combo, location.value)
        finally:
            self._populating = False

    def _select_combo_value(self, combo: QComboBox, target_value: str) -> None:
        """Select a combo item matching target_value in itemData."""
        index = combo.findData(target_value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _selected_auth_type(self) -> AuthType | None:
        """Return the currently selected AuthType, or None for unsupported display."""
        data = self._type_combo.currentData()
        if not isinstance(data, str):
            return None
        return AuthType.from_raw(data)

    def _switch_form_for_type(self, auth_type: AuthType | None) -> None:
        """Display the form page matching auth_type."""
        page_map = {
            AuthType.INHERIT: 0,
            AuthType.NO_AUTH: 1,
            AuthType.BEARER: 2,
            AuthType.BASIC: 3,
            AuthType.API_KEY: 4,
        }
        if auth_type is None or auth_type not in page_map:
            self._forms_stack.setVisible(False)
            return
        self._forms_stack.setVisible(True)
        self._forms_stack.setCurrentIndex(page_map[auth_type])

    def _current_fields(self) -> tuple[str, str, str, str, str, ApiKeyLocation]:
        """Read current input values as a comparison tuple."""
        loc_data = self._apikey_location_combo.currentData()
        location = ApiKeyLocation.from_raw(str(loc_data) if loc_data else "header")
        return (
            self._bearer_token_edit.text(),
            self._basic_username_edit.text(),
            self._basic_password_edit.text(),
            self._apikey_name_edit.text(),
            self._apikey_value_edit.text(),
            location,
        )

    def _on_type_changed(self) -> None:
        """Switch visible auth form and update dirty state."""
        if self._populating:
            return
        selected = self._selected_auth_type()
        self._switch_form_for_type(selected)
        self._clear_error()
        self._recompute_dirty_state()

    def _on_field_changed(self) -> None:
        """Re-evaluate dirty state after editing any auth field."""
        if self._populating:
            return
        self._clear_error()
        self._recompute_dirty_state()

    def _recompute_dirty_state(self) -> None:
        """Compare current UI state against the saved snapshot."""
        selected = self._selected_auth_type()
        if selected is None:
            self._set_dirty(False)
            return
        dirty = selected != self._saved_type or self._current_fields() != self._saved_fields
        self._set_dirty(dirty)

    def _set_dirty(self, dirty: bool) -> None:
        """Update status pill and Save/Revert button availability."""
        self._is_dirty = dirty
        self._save_button.setEnabled(dirty)
        self._revert_button.setEnabled(dirty)
        self._status_badge.setText("Unsaved changes" if dirty else "Saved")
        self._status_badge.setObjectName("BadgeActive" if dirty else "BadgeNeutral")
        self._status_badge.style().unpolish(self._status_badge)
        self._status_badge.style().polish(self._status_badge)

    def build_current_auth_config(self) -> AuthConfig | None:
        """Construct an AuthConfig (or None for Inherit) from current form fields."""
        selected = self._selected_auth_type()
        if selected is None:
            raise ValueError("Select a supported authentication type before saving.")
        token, user, pwd, key_name, key_val, location = self._current_fields()
        return build_auth_config(
            selected,
            bearer_token=token,
            basic_username=user,
            basic_password=pwd,
            api_key_name=key_name,
            api_key_value=key_val,
            api_key_location=location,
        )

    def save_current_auth(self) -> bool:
        """Validate current fields and emit save_requested."""
        if not self._is_dirty:
            return False
        selected = self._selected_auth_type()
        if selected is None:
            self._show_error("Select a supported authentication type before saving.")
            return False
        if selected == AuthType.API_KEY and not self._apikey_name_edit.text().strip():
            self._show_error("API Key name must not be empty.")
            return False

        config = self.build_current_auth_config()
        self._clear_error()
        self.save_requested.emit(config)
        return True

    def revert_changes(self) -> None:
        """Restore form inputs back to the last persisted auth state."""
        self._reset_secret_visibility()
        self._apply_saved_state_to_widgets()
        self._clear_error()
        self._set_dirty(False)

    def show_save_error(self, message: str) -> None:
        """Display a non-sensitive save error banner."""
        self._show_error(message)

    def _show_error(self, message: str) -> None:
        self._error_label.setText(message)
        self._error_label.setVisible(True)

    def _clear_error(self) -> None:
        self._error_label.setText("")
        self._error_label.setVisible(False)
