"""Automated tests for Phase 2.2.2 authentication editing UI and persistence."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from loguru import logger
import orjson
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox
import pytest

from src.main import APP_VERSION
from src.models.app_settings import AppSettings
from src.models.auth_models import ApiKeyLocation, AuthSource, AuthType
from src.models.collection_models import CollectionVariable
from src.services.collection_library_service import CollectionLibraryService
from src.services.logging_service import configure_logging, shutdown_logging
from src.services.settings_service import SettingsService
from src.ui.main_window import MainWindow


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication(["BriskRun-Auth-UI-Tests"])


def _sample_hierarchy_collection() -> dict[str, object]:
    return {
        "info": {
            "name": "Auth Editing API",
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "variable": [{"key": "BaseURL", "value": "https://api.example.com"}],
        "item": [
            {
                "name": "Outer Folder",
                "description": "Top-level API group",
                "item": [
                    {
                        "name": "Inner Folder",
                        "item": [
                            {
                                "name": "Get Member",
                                "request": {
                                    "method": "GET",
                                    "url": "{{BaseURL}}/members",
                                },
                            }
                        ],
                    }
                ],
            },
            {
                "name": "OAuth Request",
                "request": {
                    "method": "POST",
                    "url": "{{BaseURL}}/oauth",
                    "auth": {
                        "type": "oauth2",
                        "oauth2": [
                            {
                                "key": "accessToken",
                                "value": "keep-this-oauth-secret",
                                "type": "string",
                            }
                        ],
                        "customFlag": True,
                    },
                },
            },
        ],
    }


def _setup_window(tmp_path: Path) -> tuple[MainWindow, CollectionLibraryService, Path, bytes]:
    _ensure_qt_app()
    source_path = tmp_path / "source_auth.json"
    source_bytes = orjson.dumps(_sample_hierarchy_collection(), option=orjson.OPT_INDENT_2)
    source_path.write_bytes(source_bytes)

    settings_svc = SettingsService(
        AppSettings(log_directory=tmp_path / "logs", output_directory=tmp_path / "out")
    )
    library = CollectionLibraryService(storage_directory=tmp_path / "library")
    library.import_collection(source_path)
    window = MainWindow(settings_svc, APP_VERSION, collection_library=library)
    return window, library, source_path, source_bytes


def _select_combo_by_data(combo: object, target_value: str) -> None:
    index = combo.findData(target_value)  # type: ignore[attr-defined]
    assert index >= 0
    combo.setCurrentIndex(index)  # type: ignore[attr-defined]


def test_collection_folder_and_request_auth_editing_and_inheritance(tmp_path: Path) -> None:
    """Editing auth at collection, nested folder, and request follows v2.1 inheritance."""
    window, library, source_path, source_bytes = _setup_window(tmp_path)
    col = window._collections[0]
    col_id = col.metadata.collection_id
    outer_folder = col.folders[0]
    inner_folder = outer_folder.folders[0]
    get_member = inner_folder.requests[0]

    # 1. Collection-level Bearer Token with {{VariableName}} placeholder.
    window._on_collection_selected(col)
    col_editor = window._workspace.collection_panel.auth_editor
    assert col_editor._bearer_token_edit.echoMode() == QLineEdit.EchoMode.Password
    _select_combo_by_data(col_editor._type_combo, AuthType.BEARER.value)
    col_editor._bearer_token_edit.setText("{{ColToken}}")
    assert col_editor.is_dirty is True
    assert col_editor.save_current_auth() is True
    assert col_editor.is_dirty is False
    assert window._workspace.collection_panel._auth_label.text() == "bearer"

    # Child request inherits collection Bearer token.
    window._on_request_selected(get_member, window._collections[0])
    req_editor = window._workspace.request_auth_editor
    assert req_editor._effective_badge.text() == "Bearer Token"
    assert "Auth Editing API" in req_editor._effective_detail.text()
    assert "(collection)" in req_editor._effective_detail.text()

    # 2. Nested folder Basic Auth overrides collection without touching child request JSON.
    window._on_folder_selected(inner_folder, window._collections[0])
    assert window._run_button.isEnabled() is False
    folder_editor = window._workspace.folder_auth_editor
    assert folder_editor._basic_password_edit.echoMode() == QLineEdit.EchoMode.Password
    _select_combo_by_data(folder_editor._type_combo, AuthType.BASIC.value)
    folder_editor._basic_username_edit.setText("{{ApiUser}}")
    folder_editor._basic_password_edit.setText("super-basic-pass")
    assert folder_editor.save_current_auth() is True

    # Show/Hide toggle reveals and re-masks password.
    folder_editor._basic_toggle.setChecked(True)
    assert folder_editor._basic_password_edit.echoMode() == QLineEdit.EchoMode.Normal
    assert folder_editor._basic_toggle.text() == "Hide"
    folder_editor._basic_toggle.setChecked(False)
    assert folder_editor._basic_password_edit.echoMode() == QLineEdit.EchoMode.Password

    # Child request now inherits Basic Auth from Inner Folder.
    window._on_request_selected(get_member, window._collections[0])
    assert req_editor._effective_badge.text() == "Basic Auth"
    assert "Inner Folder" in req_editor._effective_detail.text()
    assert "(folder)" in req_editor._effective_detail.text()
    raw_working = orjson.loads(library.working_collection_path(col_id).read_bytes())
    assert "auth" not in raw_working["item"][0]["item"][0]["item"][0]["request"]

    # 3. Request-level API Key (Header) override.
    _select_combo_by_data(req_editor._type_combo, AuthType.API_KEY.value)
    req_editor._apikey_name_edit.setText("X-API-Key")
    req_editor._apikey_value_edit.setText("{{ReqApiKey}}")
    assert req_editor._apikey_value_edit.echoMode() == QLineEdit.EchoMode.Password
    _select_combo_by_data(req_editor._apikey_location_combo, ApiKeyLocation.HEADER.value)
    assert req_editor.save_current_auth() is True
    assert req_editor._effective_badge.text() == "API Key (Header)"
    assert "directly" in req_editor._effective_detail.text().lower()

    # 4. Request-level API Key (Query Parameter).
    _select_combo_by_data(req_editor._apikey_location_combo, ApiKeyLocation.QUERY.value)
    assert req_editor.save_current_auth() is True
    assert req_editor._effective_badge.text() == "API Key (Query)"

    # 5. Explicit No Auth stops inheritance from folder/collection.
    _select_combo_by_data(req_editor._type_combo, AuthType.NO_AUTH.value)
    assert req_editor.save_current_auth() is True
    assert req_editor._effective_badge.text() == "No Auth"
    assert "inheritance disabled" in req_editor._effective_detail.text().lower()
    raw_after_noauth = orjson.loads(library.working_collection_path(col_id).read_bytes())
    assert raw_after_noauth["item"][0]["item"][0]["item"][0]["request"]["auth"] == {
        "type": "noauth"
    }

    # 6. Switching back to Inherit from parent removes request auth and restores folder inheritance.
    _select_combo_by_data(req_editor._type_combo, AuthType.INHERIT.value)
    assert req_editor.save_current_auth() is True
    assert req_editor._effective_badge.text() == "Basic Auth"
    assert "Inner Folder" in req_editor._effective_detail.text()
    raw_after_inherit = orjson.loads(library.working_collection_path(col_id).read_bytes())
    assert "auth" not in raw_after_inherit["item"][0]["item"][0]["item"][0]["request"]

    # 7. Simulated restart: working collection persisted cleanly; original & source untouched.
    restarted = CollectionLibraryService(storage_directory=library.storage_directory)
    direct_col, _ = restarted.load_auth_context(col_id, AuthSource.COLLECTION)
    direct_folder, _ = restarted.load_auth_context(col_id, AuthSource.FOLDER, inner_folder.id)
    assert direct_col is not None and direct_col.bearer_token == "{{ColToken}}"
    assert direct_folder is not None and direct_folder.basic_username == "{{ApiUser}}"
    assert direct_folder.basic_password == "super-basic-pass"
    assert library.original_collection_path(col_id).read_bytes() == source_bytes
    assert source_path.read_bytes() == source_bytes

    # 8. Postman-compatible export preserves edited auth across all levels.
    export_path = tmp_path / "exported_auth.postman_collection.json"
    restarted.export_collection(col_id, export_path)
    exported = orjson.loads(export_path.read_bytes())
    assert exported["auth"]["type"] == "bearer"
    assert exported["auth"]["bearer"][0]["value"] == "{{ColToken}}"
    assert exported["item"][0]["item"][0]["auth"]["type"] == "basic"
    assert "auth" not in exported["item"][0]["item"][0]["item"][0]["request"]

    window.close()


def test_unsupported_auth_preserved_until_intentionally_replaced(tmp_path: Path) -> None:
    """Unsupported auth (oauth2) displays notice and stays untouched unless replaced."""
    window, library, _source_path, _source_bytes = _setup_window(tmp_path)
    col = window._collections[0]
    col_id = col.metadata.collection_id
    oauth_req = col.requests[0]

    window._on_request_selected(oauth_req, col)
    req_editor = window._workspace.request_auth_editor
    assert req_editor._unsupported_banner.isHidden() is False
    assert "oauth2" in req_editor._unsupported_banner.text().lower()
    assert req_editor._save_button.isEnabled() is False
    assert req_editor.is_dirty is False

    # Saving unrelated collection variables must preserve oauth2 JSON verbatim.
    library.update_collection_variables(
        col_id,
        [CollectionVariable(key="BaseURL", value="https://changed.example.com")],
    )
    raw = orjson.loads(library.working_collection_path(col_id).read_bytes())
    oauth_block = raw["item"][1]["request"]["auth"]
    assert oauth_block["type"] == "oauth2"
    assert oauth_block["customFlag"] is True
    assert oauth_block["oauth2"][0]["value"] == "keep-this-oauth-secret"

    # Intentionally selecting Bearer Token replaces it cleanly.
    _select_combo_by_data(req_editor._type_combo, AuthType.BEARER.value)
    req_editor._bearer_token_edit.setText("intentional-token")
    assert req_editor.save_current_auth() is True
    raw_after = orjson.loads(library.working_collection_path(col_id).read_bytes())
    assert raw_after["item"][1]["request"]["auth"]["type"] == "bearer"

    window.close()


def test_unsaved_auth_changes_guard_and_no_secret_logging(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unsaved auth edits prompt Save/Discard/Cancel and never log secrets."""
    secret_token = "ultra_secret_bearer_token_xyz"
    log_dir = tmp_path / "logs"
    try:
        log_file = configure_logging(log_dir, level="DEBUG", enable_console=False)
        window, library, _source_path, _source_bytes = _setup_window(tmp_path)
        col = window._collections[0]
        outer_folder = col.folders[0]
        get_member = outer_folder.folders[0].requests[0]

        window._on_request_selected(get_member, col)
        req_editor = window._workspace.request_auth_editor
        _select_combo_by_data(req_editor._type_combo, AuthType.BEARER.value)
        req_editor._bearer_token_edit.setText(secret_token)
        assert req_editor.is_dirty is True

        def mock_choice(label: str) -> None:
            def fake_exec(self: QMessageBox) -> int:
                for btn in self.buttons():
                    if btn.text() == label:
                        self._picked = btn  # type: ignore[attr-defined]
                        return 0
                raise AssertionError(label)

            monkeypatch.setattr(QMessageBox, "exec", fake_exec)
            monkeypatch.setattr(
                QMessageBox,
                "clickedButton",
                lambda self: getattr(self, "_picked", None),
            )

        # Cancel keeps request active with unsaved auth edits.
        mock_choice("Cancel")
        window._on_folder_selected(outer_folder, col)
        assert window._selected_request is get_member
        assert req_editor.is_dirty is True

        # Save Changes persists auth and navigates to folder.
        mock_choice("Save Changes")
        window._on_folder_selected(outer_folder, col)
        assert window._selected_folder is outer_folder
        assert req_editor.is_dirty is False

        logger.debug("Completed auth save check")
    finally:
        shutdown_logging()

    log_content = log_file.read_text(encoding="utf-8")
    assert secret_token not in log_content
    assert window._workspace.request_auth_editor._bearer_token_edit.echoMode() == (
        QLineEdit.EchoMode.Password
    )
    window.close()
