"""Comprehensive tests for Phase 2.1 collection parsing, variables, and export."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from loguru import logger
import orjson
from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox, QStyleOptionViewItem
import pytest

from src.main import APP_VERSION
from src.models.app_settings import AppSettings
from src.models.collection_models import CollectionVariable, HttpMethod
from src.services.collection_export_service import (
    apply_variables_to_document,
    default_export_filename,
)
from src.services.collection_library_service import (
    CollectionLibraryError,
    CollectionLibraryService,
)
from src.services.collection_reader import (
    CollectionParseError,
    parse_collection_document,
)
from src.services.collection_variable_validator import (
    VariableValidationError,
    validate_collection_variables,
)
from src.services.logging_service import configure_logging, shutdown_logging
from src.services.settings_service import SettingsService
from src.ui.collection_variables_panel import MASK_DISPLAY
from src.ui.main_window import MainWindow
from src.utils.secret_masker import MASKED_VALUE


def _rich_v21_collection() -> dict[str, object]:
    """Build a realistic Postman Collection v2.1 dict with custom/unknown fields."""
    return {
        "info": {
            "_postman_id": "11111111-2222-3333-4444-555555555555",
            "name": "Loyalty Core API",
            "description": "Collection for loyalty workflows.",
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
            "customInfoFlag": True,
        },
        "auth": {
            "type": "bearer",
            "bearer": [{"key": "token", "value": "col-secret-token-value"}],
        },
        "event": [
            {
                "listen": "prerequest",
                "script": {
                    "type": "text/javascript",
                    "exec": ["console.log('collection pre');"],
                },
            }
        ],
        "variable": [
            {
                "id": "var-base-url",
                "key": "BaseURL",
                "value": "https://api.example.com",
                "type": "string",
                "description": "Primary API host",
                "enabled": True,
                "customVarMeta": {"owner": "techops"},
            },
            {
                "key": "Token",
                "value": "initial-secret-token",
                "currentValue": "current-secret-token",
                "type": "string",
                "disabled": True,
            },
        ],
        "protocolProfileBehavior": {"disableBodyPruning": True},
        "x_custom_extension": {"nested": [1, 2, 3]},
        "item": [
            {
                "name": "Members",
                "description": "Member management endpoints.",
                "auth": {
                    "type": "apikey",
                    "apikey": [
                        {"key": "key", "value": "X-API-Key"},
                        {"key": "value", "value": "folder-secret-key"},
                    ],
                },
                "event": [
                    {
                        "listen": "test",
                        "script": {"exec": ["pm.test('ok', function () {});"]},
                    }
                ],
                "item": [
                    {
                        "name": "Nested",
                        "item": [
                            {
                                "name": "Get Member",
                                "event": [
                                    {
                                        "listen": "prerequest",
                                        "script": {"exec": ["// request script"]},
                                    }
                                ],
                                "request": {
                                    "method": "GET",
                                    "description": "Fetch a single member.",
                                    "url": {
                                        "raw": "{{BaseURL}}/members/{{MemberId}}?a=1",
                                        "query": [{"key": "a", "value": "1"}],
                                    },
                                    "header": [{"key": "Accept", "value": "application/json"}],
                                },
                                "response": [],
                                "customReqMeta": "preserve-me",
                            }
                        ],
                    }
                ],
            }
        ],
    }


def _write_collection(path: Path, payload: dict[str, object]) -> bytes:
    """Write a collection JSON file and return its exact raw bytes."""
    raw = orjson.dumps(payload, option=orjson.OPT_INDENT_2)
    path.write_bytes(raw)
    return raw


def test_parse_full_v21_structure_and_masks_auth() -> None:
    """Parser reads collection/folder/request info, variables, events, and masks auth."""
    raw = orjson.dumps(_rich_v21_collection())
    parsed = parse_collection_document(raw, fallback_name="Fallback")

    assert parsed.name == "Loyalty Core API"
    assert parsed.description == "Collection for loyalty workflows."
    assert parsed.auth.auth_type == "bearer"
    assert parsed.auth.details == (("token", MASKED_VALUE),)
    assert "col-secret-token-value" not in str(parsed.auth)
    assert len(parsed.events) == 1
    assert parsed.events[0].listen == "prerequest"
    assert ("_postman_id", "11111111-2222-3333-4444-555555555555") in parsed.info_metadata

    assert len(parsed.variables) == 2
    assert parsed.variables[0].key == "BaseURL"
    assert parsed.variables[0].enabled is True
    assert parsed.variables[0].description == "Primary API host"
    assert parsed.variables[0].source_index == 0
    assert parsed.variables[1].key == "Token"
    assert parsed.variables[1].enabled is False
    assert parsed.variables[1].current_value == "current-secret-token"

    folder = parsed.folders[0]
    assert folder.name == "Members"
    assert folder.description == "Member management endpoints."
    assert folder.auth.auth_type == "apikey"
    assert "folder-secret-key" not in str(folder.auth)
    assert folder.events[0].listen == "test"

    request = folder.folders[0].requests[0]
    assert request.name == "Get Member"
    assert request.method == HttpMethod.GET
    assert request.description == "Fetch a single member."
    assert request.events[0].listen == "prerequest"
    assert parsed.request_count == 1


def test_parse_empty_collection_and_missing_optional_fields() -> None:
    """Empty Postman v2.1 collections with minimal fields should parse cleanly."""
    raw = orjson.dumps({"info": {"name": "Empty API"}, "item": []})
    parsed = parse_collection_document(raw, fallback_name="Empty")

    assert parsed.name == "Empty API"
    assert parsed.description == ""
    assert parsed.variables == ()
    assert parsed.events == ()
    assert parsed.auth.auth_type == "inherit"
    assert parsed.folders == ()
    assert parsed.requests == ()
    assert parsed.request_count == 0


def test_parse_invalid_json_raises_parse_error() -> None:
    """Invalid JSON bytes should raise CollectionParseError."""
    with pytest.raises(CollectionParseError, match="Invalid JSON"):
        parse_collection_document(b"{bad json", fallback_name="Broken")


def test_validate_variables_rejects_empty_and_duplicates_without_leaking_values() -> None:
    """Validator catches empty and duplicate names without exposing secret values."""
    with pytest.raises(VariableValidationError, match="empty name") as empty_err:
        validate_collection_variables(
            [CollectionVariable(key="   ", value="do-not-leak-empty")]
        )
    assert "do-not-leak-empty" not in str(empty_err.value)

    with pytest.raises(VariableValidationError, match="Duplicate variable name 'Token'") as dup_err:
        validate_collection_variables(
            [
                CollectionVariable(key="Token", value="secret-one"),
                CollectionVariable(key="Token", value="secret-two"),
            ]
        )
    assert "secret-one" not in str(dup_err.value)
    assert "secret-two" not in str(dup_err.value)


def test_variable_crud_persistence_and_export_roundtrip(tmp_path: Path) -> None:
    """Adding, editing, deleting, persisting, and exporting preserves all unknown JSON."""
    source_path = tmp_path / "source_loyalty.json"
    original_bytes = _write_collection(source_path, _rich_v21_collection())
    storage_dir = tmp_path / "library"

    service = CollectionLibraryService(storage_directory=storage_dir)
    imported = service.import_collection(source_path)
    collection_id = imported.collection.metadata.collection_id

    base_var = imported.collection.variables[0]
    edited_variables = [
        CollectionVariable(
            key=base_var.key,
            value="https://staging.example.com",
            var_type=base_var.var_type,
            description="Updated staging host",
            enabled=False,
            current_value="https://local.example.com",
            source_index=base_var.source_index,
        ),
        CollectionVariable(
            key="MemberId",
            value="M1001",
            var_type="string",
            description="Sample member identifier",
            enabled=True,
        ),
    ]
    # Note: original 'Token' variable is intentionally omitted (deleted).
    updated = service.update_collection_variables(collection_id, edited_variables)
    assert updated.metadata.collection_id == collection_id
    assert [var.key for var in updated.variables] == ["BaseURL", "MemberId"]

    # Simulate restart and confirm variable edits persisted cleanly.
    restarted = CollectionLibraryService(storage_directory=storage_dir)
    loaded, errors = restarted.load_all_collections()
    assert errors == []
    assert len(loaded) == 1
    restored = loaded[0]
    assert [var.key for var in restored.variables] == ["BaseURL", "MemberId"]
    assert restored.variables[0].value == "https://staging.example.com"
    assert restored.variables[0].current_value == "https://local.example.com"
    assert restored.variables[0].description == "Updated staging host"
    assert restored.variables[0].enabled is False
    assert restored.variables[1].value == "M1001"
    assert restored.variables[1].enabled is True

    # Export to a new file and confirm Postman structure + unknown fields preserved.
    export_path = tmp_path / default_export_filename(restored.metadata.name)
    assert export_path.name == "Loyalty_Core_API.postman_collection.json"
    restarted.export_collection(collection_id, export_path)
    exported_dict = orjson.loads(export_path.read_bytes())

    assert exported_dict["info"]["customInfoFlag"] is True
    assert exported_dict["protocolProfileBehavior"] == {"disableBodyPruning": True}
    assert exported_dict["x_custom_extension"] == {"nested": [1, 2, 3]}
    assert exported_dict["auth"]["type"] == "bearer"
    assert exported_dict["event"][0]["listen"] == "prerequest"
    req_node = exported_dict["item"][0]["item"][0]["item"][0]
    assert req_node["customReqMeta"] == "preserve-me"

    vars_out = exported_dict["variable"]
    assert len(vars_out) == 2
    assert vars_out[0]["id"] == "var-base-url"
    assert vars_out[0]["customVarMeta"] == {"owner": "techops"}
    assert vars_out[0]["value"] == "https://staging.example.com"
    assert vars_out[0]["currentValue"] == "https://local.example.com"
    assert vars_out[0]["enabled"] is False
    assert vars_out[0]["disabled"] is True
    assert vars_out[1]["key"] == "MemberId"
    assert vars_out[1]["value"] == "M1001"
    assert vars_out[1]["disabled"] is False

    # Original source file must remain byte-for-byte unchanged.
    assert source_path.read_bytes() == original_bytes

    # Overwriting original imported source file must be rejected.
    with pytest.raises(CollectionLibraryError, match="overwriting"):
        restarted.export_collection(collection_id, source_path)

    # Exported file must re-import cleanly into a fresh library.
    fresh_lib = CollectionLibraryService(storage_directory=tmp_path / "fresh_lib")
    reimported = fresh_lib.import_collection(export_path)
    assert [var.key for var in reimported.collection.variables] == ["BaseURL", "MemberId"]
    assert reimported.collection.metadata.request_count == 1


def test_variable_edits_isolate_collections_and_never_log_secrets(tmp_path: Path) -> None:
    """Editing one collection must not affect another, and logs must omit values."""
    src_a = tmp_path / "a.json"
    src_b = tmp_path / "b.json"
    _write_collection(src_a, {"info": {"name": "Alpha"}, "item": [], "variable": []})
    _write_collection(
        src_b,
        {
            "info": {"name": "Beta"},
            "item": [],
            "variable": [{"key": "Region", "value": "us-east-1"}],
        },
    )

    secret_val = "super_secret_var_value_999"
    log_dir = tmp_path / "logs"
    try:
        log_file = configure_logging(log_dir, level="DEBUG", enable_console=False)
        lib = CollectionLibraryService(storage_directory=tmp_path / "lib")
        alpha = lib.import_collection(src_a).collection
        beta = lib.import_collection(src_b).collection

        lib.update_collection_variables(
            alpha.metadata.collection_id,
            [CollectionVariable(key="ApiToken", value=secret_val)],
        )
        export_path = tmp_path / "alpha_export.json"
        lib.export_collection(alpha.metadata.collection_id, export_path)
        logger.debug("Finished test op")
    finally:
        shutdown_logging()

    reloaded, _ = CollectionLibraryService(storage_directory=tmp_path / "lib").load_all_collections()
    by_id = {col.metadata.collection_id: col for col in reloaded}
    assert [v.key for v in by_id[alpha.metadata.collection_id].variables] == ["ApiToken"]
    assert [v.key for v in by_id[beta.metadata.collection_id].variables] == ["Region"]
    assert secret_val not in log_file.read_text(encoding="utf-8")


def test_apply_variables_does_not_mutate_input_document() -> None:
    """Patching variables must return a deep copy without mutating the source dict."""
    doc = _rich_v21_collection()
    updated = apply_variables_to_document(
        doc,
        [CollectionVariable(key="OnlyOne", value="123")],
    )

    assert len(doc["variable"]) == 2  # type: ignore[arg-type]
    assert len(updated["variable"]) == 1


def test_ui_collection_variables_panel_edit_save_and_validation(tmp_path: Path) -> None:
    """Selecting a collection opens Variables editor, tracks dirty state, and persists."""
    existing = QApplication.instance()
    _app = existing if isinstance(existing, QApplication) else QApplication(["BriskRun-Tests"])

    source_path = tmp_path / "ui_vars.json"
    _write_collection(source_path, _rich_v21_collection())
    settings_svc = SettingsService(
        AppSettings(log_directory=tmp_path / "logs", output_directory=tmp_path / "out")
    )
    lib = CollectionLibraryService(storage_directory=tmp_path / "lib")
    imported = lib.import_collection(source_path)

    window = MainWindow(settings_svc, APP_VERSION, collection_library=lib)
    window._on_collection_selected(imported.collection)
    panel = window._workspace.collection_panel

    assert window._run_button.isEnabled() is False
    assert panel.is_dirty is False
    assert panel._status_badge.text() == "Saved"
    assert panel._table.rowCount() == 2

    # Add a blank row -> dirty, invalid empty key rejected inline.
    row = panel.add_variable_row()
    assert panel.is_dirty is True
    assert panel._status_badge.text() == "Unsaved changes"
    assert panel.save_current_variables() is False
    assert panel._error_label.isHidden() is False
    assert "empty name" in panel._error_label.text().lower()

    # Duplicate key rejected inline.
    panel._table.item(row, 1).setText("BaseURL")
    assert panel.save_current_variables() is False
    assert "duplicate" in panel._error_label.text().lower()

    # Fix to a unique key and save -> persisted & badge returns to Saved.
    panel._table.item(row, 1).setText("NewVar")
    panel._table.item(row, 2).setText("hello")
    panel._table.item(row, 4).setText("Added in UI")
    panel._table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
    assert panel.save_current_variables() is True
    assert panel.is_dirty is False
    assert panel._status_badge.text() == "Saved"

    reloaded, errors = lib.load_all_collections()
    assert errors == []
    vars_after = reloaded[0].variables
    assert [v.key for v in vars_after] == ["BaseURL", "Token", "NewVar"]
    assert vars_after[0].enabled is False
    assert vars_after[2].value == "hello"
    assert vars_after[2].description == "Added in UI"

    # Delete selected row and save.
    panel._table.setCurrentCell(2, 1)
    panel.delete_selected_row()
    assert panel.is_dirty is True
    assert panel.save_current_variables() is True
    reloaded2, _ = lib.load_all_collections()
    assert [v.key for v in reloaded2[0].variables] == ["BaseURL", "Token"]

    window.close()


def _mock_unsaved_dialog_choice(
    monkeypatch: pytest.MonkeyPatch,
    choice_label: str,
) -> list[list[str]]:
    """Intercept QMessageBox.exec() and click the requested button by exact label."""
    seen_buttons: list[list[str]] = []

    def fake_exec(self: QMessageBox) -> int:
        buttons = self.buttons()
        seen_buttons.append([btn.text() for btn in buttons])
        for btn in buttons:
            if btn.text() == choice_label:
                self._test_clicked = btn  # type: ignore[attr-defined]
                return 0
        raise AssertionError(f"Button '{choice_label}' not found in {[b.text() for b in buttons]}")

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    monkeypatch.setattr(
        QMessageBox,
        "clickedButton",
        lambda self: getattr(self, "_test_clicked", None),
    )
    return seen_buttons


def test_unsaved_changes_guard_for_navigation_and_close(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Guard prompts Save/Discard/Cancel when switching requests, collections, or closing."""
    existing = QApplication.instance()
    _app = existing if isinstance(existing, QApplication) else QApplication(["BriskRun-Tests"])

    src_a = tmp_path / "alpha.json"
    src_b = tmp_path / "beta.json"
    _write_collection(
        src_a,
        {
            "info": {"name": "Alpha"},
            "variable": [{"key": "BaseURL", "value": "https://a.example.com"}],
            "item": [
                {"name": "Ping", "request": {"method": "GET", "url": "{{BaseURL}}/ping"}}
            ],
        },
    )
    _write_collection(
        src_b,
        {
            "info": {"name": "Beta"},
            "variable": [{"key": "Env", "value": "qa"}],
            "item": [],
        },
    )

    settings_svc = SettingsService(
        AppSettings(log_directory=tmp_path / "logs", output_directory=tmp_path / "out")
    )
    lib = CollectionLibraryService(storage_directory=tmp_path / "lib")
    alpha = lib.import_collection(src_a).collection
    beta = lib.import_collection(src_b).collection
    ping_req = alpha.requests[0]

    window = MainWindow(settings_svc, APP_VERSION, collection_library=lib)
    panel = window._workspace.collection_panel
    window._on_collection_selected(alpha)

    # Dirty an edit.
    panel._table.item(0, 2).setText("https://modified.example.com")
    assert panel.is_dirty is True

    # 1. Cancel switching to request -> stays on Alpha with unsaved edits.
    seen = _mock_unsaved_dialog_choice(monkeypatch, "Cancel")
    window._on_request_selected(ping_req, alpha)
    assert len(seen) == 1
    assert set(seen[0]) == {"Save Changes", "Discard Changes", "Cancel"}
    assert panel.active_collection_id == alpha.metadata.collection_id
    assert panel.is_dirty is True
    assert window._workspace._stack.currentIndex() == 2

    # 2. Save Changes fails on invalid empty key -> refuses to navigate away.
    bad_row = panel.add_variable_row()
    _mock_unsaved_dialog_choice(monkeypatch, "Save Changes")
    window._on_collection_selected(beta)
    assert panel.active_collection_id == alpha.metadata.collection_id
    assert panel.is_dirty is True
    assert panel._error_label.isHidden() is False
    panel._table.removeRow(bad_row)

    # 3. Cancel closing application -> ignores close event.
    _mock_unsaved_dialog_choice(monkeypatch, "Cancel")
    close_event = QCloseEvent()
    window.closeEvent(close_event)
    assert close_event.isAccepted() is False
    assert panel.is_dirty is True

    # 4. Save Changes switching to another collection -> persists and navigates to Beta.
    _mock_unsaved_dialog_choice(monkeypatch, "Save Changes")
    window._on_collection_selected(beta)
    assert panel.active_collection_id == beta.metadata.collection_id
    assert panel.is_dirty is False
    reloaded, _ = lib.load_all_collections()
    alpha_after = next(c for c in reloaded if c.metadata.collection_id == alpha.metadata.collection_id)
    assert alpha_after.variables[0].value == "https://modified.example.com"

    # 5. Discard Changes switching to request -> discards edit and shows request.
    panel._table.item(0, 2).setText("prod")
    assert panel.is_dirty is True
    _mock_unsaved_dialog_choice(monkeypatch, "Discard Changes")
    window._on_request_selected(ping_req, alpha_after)
    assert window._workspace._stack.currentIndex() == 1
    reloaded2, _ = lib.load_all_collections()
    beta_after = next(c for c in reloaded2 if c.metadata.collection_id == beta.metadata.collection_id)
    assert beta_after.variables[0].value == "qa"

    # Clean close.
    window.close()


@pytest.mark.parametrize(
    "var_key",
    ["Token", "AccessToken", "Password", "Secret", "APIKey", "ClientSecret"],
)
def test_sensitive_variables_masked_by_default_and_preserved_on_export(
    tmp_path: Path,
    var_key: str,
) -> None:
    """Sensitive variable values mask in UI by default, reveal on toggle, and export intact."""
    existing = QApplication.instance()
    _app = existing if isinstance(existing, QApplication) else QApplication(["BriskRun-Tests"])

    secret_val = f"real-{var_key}-value-123"
    cur_val = f"cur-{var_key}-value-456"
    source_path = tmp_path / f"{var_key}.json"
    _write_collection(
        source_path,
        {
            "info": {"name": f"{var_key} Collection"},
            "variable": [
                {"key": "BaseURL", "value": "https://api.example.com"},
                {"key": var_key, "value": secret_val, "currentValue": cur_val},
            ],
            "item": [],
        },
    )
    settings_svc = SettingsService(
        AppSettings(log_directory=tmp_path / "logs", output_directory=tmp_path / "out")
    )
    lib = CollectionLibraryService(storage_directory=tmp_path / "lib")
    col = lib.import_collection(source_path).collection

    window = MainWindow(settings_svc, APP_VERSION, collection_library=lib)
    window._on_collection_selected(col)
    panel = window._workspace.collection_panel
    delegate = panel._value_delegate

    def rendered_text(row: int, col_idx: int) -> str:
        option = QStyleOptionViewItem()
        index = panel._table.model().index(row, col_idx)
        delegate.initStyleOption(option, index)
        return option.text

    def editor_echo_mode(row: int, col_idx: int) -> QLineEdit.EchoMode:
        option = QStyleOptionViewItem()
        index = panel._table.model().index(row, col_idx)
        editor = delegate.createEditor(panel._table, option, index)
        assert isinstance(editor, QLineEdit)
        return editor.echoMode()

    # Ordinary variable stays visible; sensitive values are masked by default.
    assert panel._toggle_secrets_button.isChecked() is False
    assert panel._toggle_secrets_button.text() == "Show Secrets"
    assert rendered_text(0, 2) == "https://api.example.com"
    assert editor_echo_mode(0, 2) == QLineEdit.EchoMode.Normal
    assert rendered_text(1, 2) == MASK_DISPLAY
    assert rendered_text(1, 3) == MASK_DISPLAY
    assert editor_echo_mode(1, 2) == QLineEdit.EchoMode.Password

    # Reveal secrets -> shows real values and allows normal editing.
    panel._toggle_secrets_button.setChecked(True)
    assert panel._toggle_secrets_button.text() == "Hide Secrets"
    assert rendered_text(1, 2) == secret_val
    assert rendered_text(1, 3) == cur_val
    assert editor_echo_mode(1, 2) == QLineEdit.EchoMode.Normal

    # Hide again -> masks again, yet saved/exported values stay real and intact.
    panel._toggle_secrets_button.setChecked(False)
    assert rendered_text(1, 2) == MASK_DISPLAY
    panel._table.item(1, 4).setText("Updated note while masked")
    assert panel.save_current_variables() is True

    export_path = tmp_path / f"{var_key}_export.json"
    lib.export_collection(col.metadata.collection_id, export_path)
    exported = orjson.loads(export_path.read_bytes())
    assert exported["variable"][1]["value"] == secret_val
    assert exported["variable"][1]["currentValue"] == cur_val
    assert exported["variable"][1]["description"] == "Updated note while masked"

    # Re-opening resets visibility to masked by default.
    panel._toggle_secrets_button.setChecked(True)
    window._on_collection_selected(col)
    assert panel._toggle_secrets_button.isChecked() is False

    window.close()
