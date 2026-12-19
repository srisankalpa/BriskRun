"""Brand asset discovery helpers for BriskRun."""

from pathlib import Path
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap

_LOGO_CANDIDATES = ("briskrun_logo.png", "briskrun_logo.svg")
_ICON_CANDIDATES = ("briskrun.ico", "briskrun_icon.svg", "briskrun_logo.png")


def get_brand_directory() -> Path:
    """Resolve assets/brand for both source runs and frozen PyInstaller builds."""
    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        return Path(bundle_root) / "assets" / "brand"
    return Path(__file__).resolve().parents[2] / "assets" / "brand"


def load_brand_logo(height: int = 30, brand_dir: Path | None = None) -> QPixmap | None:
    """Return a smoothly scaled header logo pixmap preserving aspect ratio."""
    if height <= 0:
        raise ValueError("Logo height must be greater than zero.")
    root = brand_dir if brand_dir is not None else get_brand_directory()
    for filename in _LOGO_CANDIDATES:
        candidate = root / filename
        if candidate.is_file():
            pixmap = QPixmap(str(candidate))
            if not pixmap.isNull():
                return pixmap.scaledToHeight(
                    height,
                    Qt.TransformationMode.SmoothTransformation,
                )
    return None


def load_app_icon(brand_dir: Path | None = None) -> QIcon | None:
    """Return the BriskRun window and taskbar icon if available."""
    root = brand_dir if brand_dir is not None else get_brand_directory()
    for filename in _ICON_CANDIDATES:
        candidate = root / filename
        if candidate.is_file():
            icon = QIcon(str(candidate))
            if not icon.isNull():
                return icon
    return None
