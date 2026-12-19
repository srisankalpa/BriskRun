"""Application entry point for BriskRun."""

import ctypes
from pathlib import Path
import platform
import sys

from loguru import logger
from PySide6.QtWidgets import QApplication, QMessageBox

from src.services.collection_library_service import CollectionLibraryService
from src.services.logging_service import (
    configure_logging,
    log_exception,
    shutdown_logging,
)
from src.services.settings_service import SettingsService
from src.ui.branding import load_app_icon
from src.ui.main_window import MainWindow
from src.ui.theme import build_app_stylesheet
from src.utils.secret_masker import mask_text

APP_NAME = "BriskRun"
APP_ORGANIZATION = "BriskRun"
APP_VERSION = "0.1.1"
WINDOWS_APP_USER_MODEL_ID = "BriskRun.DesktopApp"


def _set_windows_app_user_model_id() -> None:
    """Associate Windows taskbar icon with BriskRun rather than python.exe."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            WINDOWS_APP_USER_MODEL_ID
        )
    except (AttributeError, OSError):
        logger.debug("Could not set Windows AppUserModelID.")


def create_application(argv: list[str] | None = None) -> QApplication:
    """Create or reuse the Qt application instance with metadata and light theme."""
    _set_windows_app_user_model_id()
    existing_app = QApplication.instance()
    if isinstance(existing_app, QApplication):
        existing_app.setStyleSheet(build_app_stylesheet())
        app_icon = load_app_icon()
        if app_icon is not None:
            existing_app.setWindowIcon(app_icon)
        return existing_app

    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_ORGANIZATION)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    app.setStyleSheet(build_app_stylesheet())
    app_icon = load_app_icon()
    if app_icon is not None:
        app.setWindowIcon(app_icon)
    return app


def _log_startup_info(
    settings_service: SettingsService,
    collection_library: CollectionLibraryService,
) -> None:
    """Log non-sensitive startup metadata and active settings."""
    settings = settings_service.settings
    logger.info(
        "{} v{} starting on {} (Python {})",
        APP_NAME,
        APP_VERSION,
        platform.platform(),
        platform.python_version(),
    )
    logger.info(
        "Active settings: timeout={}s, retries={}, delay={}s, threads={}, "
        "output_dir='{}', log_dir='{}', collections_dir='{}'",
        settings.request_timeout_seconds,
        settings.retry_count,
        settings.delay_seconds,
        settings.thread_count,
        settings.output_directory,
        settings.log_directory,
        collection_library.storage_directory,
    )


def _write_fallback_error(message: str) -> None:
    """Write a sanitized startup error to stderr when file logging is unavailable."""
    if sys.stderr is not None:
        sys.stderr.write(f"{mask_text(message)}\n")


def _show_fatal_error_dialog(message: str) -> None:
    """Display a critical error dialog if a Qt application instance exists."""
    if QApplication.instance() is not None:
        QMessageBox.critical(None, APP_NAME, message)


def run_app(
    argv: list[str] | None = None,
    settings_service: SettingsService | None = None,
    collection_library: CollectionLibraryService | None = None,
) -> int:
    """Initialize logging, launch the main window, and handle shutdown."""
    exit_code = 1
    logging_configured = False
    log_file_path: Path | None = None

    try:
        active_settings = (
            settings_service if settings_service is not None else SettingsService()
        )
        active_library = (
            collection_library
            if collection_library is not None
            else CollectionLibraryService()
        )
        log_file_path = configure_logging(active_settings.settings.log_directory)
        logging_configured = True
        _log_startup_info(active_settings, active_library)
        logger.info("Log file initialized at '{}'", log_file_path)

        app = create_application(argv)
        window = MainWindow(
            settings_service=active_settings,
            app_version=APP_VERSION,
            collection_library=active_library,
        )
        window.show()
        exit_code = app.exec()
        logger.info("{} exited with status code {}", APP_NAME, exit_code)
    except Exception as error:
        if logging_configured:
            log_exception(f"Unexpected error while running {APP_NAME}.", error)
        else:
            _write_fallback_error(
                f"Startup failed before logging was initialized ({type(error).__name__}): "
                f"{error}"
            )
        log_hint = (
            f"\nSee log file for details: {log_file_path}"
            if log_file_path is not None
            else "\nLogging could not be initialized."
        )
        _show_fatal_error_dialog(
            f"An unexpected error occurred and {APP_NAME} must close.{log_hint}"
        )
        exit_code = 1
    finally:
        if logging_configured:
            logger.info("{} shutdown complete.", APP_NAME)
            shutdown_logging()

    return exit_code


def main() -> None:
    """Start the BriskRun desktop application."""
    raise SystemExit(run_app())


if __name__ == "__main__":
    main()
