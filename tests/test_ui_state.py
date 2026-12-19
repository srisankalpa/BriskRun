"""Automated UI state tests for branding, execution monitor, and Run button logic."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import orjson
from PySide6.QtWidgets import QApplication, QGroupBox, QLabel, QPlainTextEdit, QPushButton
import pytest

from src.main import APP_VERSION
from src.models.app_settings import AppSettings
from src.models.collection_models import CsvPreview, HttpMethod, RequestSummary
from src.services.collection_library_service import CollectionLibraryService
from src.services.settings_service import SettingsService
from src.ui.branding import load_app_icon, load_brand_logo
from src.ui.execution_monitor_dialog import ExecutionMonitorDialog
from src.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    """Provide a shared offscreen QApplication instance for UI tests."""
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication(["BriskRun-Tests"])


def _build_window(tmp_path: Path) -> tuple[MainWindow, CollectionLibraryService]:
    """Create a MainWindow backed by isolated temporary directories."""
    settings_service = SettingsService(
        AppSettings(
            log_directory=tmp_path / "logs",
            output_directory=tmp_path / "output",
        )
    )
    library = CollectionLibraryService(storage_directory=tmp_path / "collections")
    window = MainWindow(
        settings_service=settings_service,
        app_version=APP_VERSION,
        collection_library=library,
    )
    return window, library


def _sample_collection(tmp_path: Path) -> Path:
    """Write a two-request Postman Collection v2.1 JSON file."""
    payload = {
        "info": {
            "name": "UI Test API",
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "item": [
            {"name": "First", "request": {"method": "GET", "url": "https://example.com/1"}},
            {"name": "Second", "request": {"method": "POST", "url": "https://example.com/2"}},
        ],
    }
    path = tmp_path / "ui_test.json"
    path.write_bytes(orjson.dumps(payload))
    return path


def test_branding_loads_supplied_assets_and_handles_missing_dir(
    qt_app: QApplication,
    tmp_path: Path,
) -> None:
    """Branding helper loads logo PNG & ICO cleanly and returns None when missing."""
    logo = load_brand_logo(height=28)
    icon = load_app_icon()

    assert logo is not None and not logo.isNull()
    assert logo.height() == 28
    assert abs((logo.width() / logo.height()) - 4.0) < 0.2
    assert icon is not None and not icon.isNull()

    assert load_brand_logo(brand_dir=tmp_path / "missing") is None
    assert load_app_icon(brand_dir=tmp_path / "missing") is None


def test_execution_monitor_wording_has_no_dev_references(qt_app: QApplication) -> None:
    """Execution monitor should show finished product copy with controls disabled."""
    dialog = ExecutionMonitorDialog()
    assert dialog.windowTitle() == "Execution Monitor"

    labels = [lbl.text() for lbl in dialog.findChildren(QLabel)]
    group_titles = [grp.title() for grp in dialog.findChildren(QGroupBox)]
    editors = dialog.findChildren(QPlainTextEdit)
    buttons = {btn.text(): btn for btn in dialog.findChildren(QPushButton)}

    assert "Idle — No active execution" in labels
    assert "Run Metrics" in group_titles
    assert editors[0].placeholderText() == "No execution logs available."

    all_text = " ".join(labels + group_titles + [editors[0].placeholderText()])
    for forbidden in ("Phase 3", "Future Live View", "live execution output"):
        assert forbidden.lower() not in all_text.lower()

    for control_name in ("Pause", "Resume", "Stop"):
        assert buttons[control_name].isEnabled() is False


def test_run_button_state_matrix(qt_app: QApplication, tmp_path: Path) -> None:
    """Run button must be enabled strictly when both request and valid CSV are set."""
    window, library = _build_window(tmp_path)
    imported = library.import_collection(_sample_collection(tmp_path))
    first_req = imported.collection.requests[0]
    second_req = imported.collection.requests[1]
    valid_csv = CsvPreview(
        file_path=tmp_path / "valid.csv",
        filename="valid.csv",
        is_valid=True,
        status_message="Valid CSV",
        columns=("id",),
        rows=(("1",),),
        row_count=1,
        column_count=1,
    )
    invalid_csv = CsvPreview(
        file_path=tmp_path / "bad.csv",
        filename="bad.csv",
        is_valid=False,
        status_message="Invalid CSV",
    )

    # No request, no CSV -> Disabled
    assert window._run_button.isEnabled() is False
    assert window._can_open_run_setup() is False

    # Request selected, no CSV -> Disabled
    window._on_request_selected(first_req, imported.collection)
    assert window._run_button.isEnabled() is False

    # Request selected, invalid CSV -> Disabled and not stored
    window._apply_csv_preview(invalid_csv)
    assert window._csv_preview is None
    assert window._run_button.isEnabled() is False

    # No request, valid CSV -> Disabled
    window._on_selection_cleared()
    window._apply_csv_preview(valid_csv)
    assert window._run_button.isEnabled() is False

    # Request selected, valid CSV -> Enabled
    window._on_request_selected(first_req, imported.collection)
    assert window._run_button.isEnabled() is True
    assert window._can_open_run_setup() is True

    # Selecting another valid request keeps Run enabled
    window._on_request_selected(second_req, imported.collection)
    assert window._run_button.isEnabled() is True

    # Clearing CSV disables Run immediately
    window._apply_csv_preview(None)
    assert window._run_button.isEnabled() is False

    # Re-loading valid CSV enables Run, then clearing request disables it
    window._apply_csv_preview(valid_csv)
    assert window._run_button.isEnabled() is True
    window._on_selection_cleared()
    assert window._run_button.isEnabled() is False
    assert isinstance(RequestSummary(id="x", name="x", method=HttpMethod.GET, url=""), RequestSummary)

    window.close()
