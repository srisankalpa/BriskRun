"""Service for providing application settings outside the UI layer."""

from src.models.app_settings import AppSettings


class SettingsService:
    """Provide access to validated BriskRun application settings."""

    def __init__(self, settings: AppSettings | None = None) -> None:
        """Initialize the service with supplied or default settings."""
        self._settings = settings if settings is not None else AppSettings()

    @property
    def settings(self) -> AppSettings:
        """Return the active immutable application settings."""
        return self._settings

    def summary_fields(self) -> tuple[tuple[str, str], ...]:
        """Return non-sensitive setting labels and formatted values for display."""
        s = self._settings
        return (
            ("Request timeout", f"{s.request_timeout_seconds:g} s"),
            ("Retry count", str(s.retry_count)),
            ("Delay between requests", f"{s.delay_seconds:g} s"),
            ("Execution mode", f"Sequential ({s.thread_count} thread)"),
            ("Output directory", str(s.output_directory)),
            ("Log directory", str(s.log_directory)),
        )
