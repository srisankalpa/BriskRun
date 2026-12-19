"""Light-theme styling tokens and Qt stylesheet for BriskRun."""

from src.models.collection_models import HttpMethod

# Palette: clean light surfaces with teal & blue accents.
COLOR_BG_APP = "#F8FAFC"
COLOR_BG_SURFACE = "#FFFFFF"
COLOR_BG_SUBTLE = "#F1F5F9"
COLOR_BORDER = "#E2E8F0"
COLOR_BORDER_STRONG = "#CBD5E1"
COLOR_TEXT_PRIMARY = "#0F172A"
COLOR_TEXT_SECONDARY = "#475569"
COLOR_TEXT_MUTED = "#94A3B8"
COLOR_ACCENT_TEAL = "#0D9488"
COLOR_ACCENT_TEAL_HOVER = "#0F766E"
COLOR_ACCENT_BLUE = "#0284C7"
COLOR_ACCENT_BLUE_SOFT = "#E0F2FE"
COLOR_DANGER = "#DC2626"

METHOD_COLORS: dict[HttpMethod, tuple[str, str]] = {
    HttpMethod.GET: ("#0F766E", "#CCFBF1"),
    HttpMethod.POST: ("#0369A1", "#E0F2FE"),
    HttpMethod.PUT: ("#B45309", "#FEF3C7"),
    HttpMethod.PATCH: ("#6D28D9", "#EDE9FE"),
    HttpMethod.DELETE: ("#B91C1C", "#FEE2E2"),
    HttpMethod.HEAD: ("#475569", "#F1F5F9"),
    HttpMethod.OPTIONS: ("#475569", "#F1F5F9"),
    HttpMethod.OTHER: ("#475569", "#F1F5F9"),
}


def build_app_stylesheet() -> str:
    """Return the light-mode Qt stylesheet for the BriskRun desktop interface."""
    return f"""
    QMainWindow, QDialog {{
        background-color: {COLOR_BG_APP};
        color: {COLOR_TEXT_PRIMARY};
        font-family: "Segoe UI", "Inter", sans-serif;
        font-size: 9.5pt;
    }}
    QWidget#HeaderBar {{
        background-color: {COLOR_BG_SURFACE};
        border-bottom: 1px solid {COLOR_BORDER};
    }}
    QWidget#SidebarPanel, QWidget#WorkspacePanel {{
        background-color: {COLOR_BG_SURFACE};
    }}
    QWidget#SidebarPanel {{
        border-right: 1px solid {COLOR_BORDER};
    }}
    QLabel#BrandWordmark {{
        color: {COLOR_TEXT_PRIMARY};
        font-size: 13pt;
        font-weight: 700;
        letter-spacing: 0.2px;
    }}
    QLabel#BrandMark {{
        background-color: {COLOR_ACCENT_TEAL};
        color: #FFFFFF;
        border-radius: 6px;
        font-size: 9pt;
        font-weight: 700;
        padding: 3px 7px;
    }}
    QLabel#SectionTitle {{
        color: {COLOR_TEXT_SECONDARY};
        font-size: 8.5pt;
        font-weight: 600;
        letter-spacing: 0.5px;
    }}
    QLabel#MutedText {{
        color: {COLOR_TEXT_SECONDARY};
        font-size: 9pt;
    }}
    QLabel#EmptyTitle {{
        color: {COLOR_TEXT_PRIMARY};
        font-size: 14pt;
        font-weight: 600;
    }}
    QLabel#BadgeNeutral {{
        background-color: {COLOR_BG_SUBTLE};
        color: {COLOR_TEXT_SECONDARY};
        border: 1px solid {COLOR_BORDER};
        border-radius: 10px;
        padding: 2px 9px;
        font-size: 8.5pt;
    }}
    QLabel#BadgeActive {{
        background-color: {COLOR_ACCENT_BLUE_SOFT};
        color: #0369A1;
        border: 1px solid #BAE6FD;
        border-radius: 10px;
        padding: 2px 9px;
        font-size: 8.5pt;
        font-weight: 600;
    }}
    QPushButton {{
        background-color: {COLOR_BG_SURFACE};
        color: {COLOR_TEXT_PRIMARY};
        border: 1px solid {COLOR_BORDER_STRONG};
        border-radius: 6px;
        padding: 6px 12px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {COLOR_BG_SUBTLE};
        border-color: #94A3B8;
    }}
    QPushButton:pressed {{
        background-color: #E2E8F0;
    }}
    QPushButton:disabled {{
        background-color: {COLOR_BG_SUBTLE};
        color: {COLOR_TEXT_MUTED};
        border-color: {COLOR_BORDER};
    }}
    QPushButton#PrimaryButton {{
        background-color: {COLOR_ACCENT_TEAL};
        color: #FFFFFF;
        border: 1px solid {COLOR_ACCENT_TEAL};
        font-weight: 600;
    }}
    QPushButton#PrimaryButton:hover {{
        background-color: {COLOR_ACCENT_TEAL_HOVER};
        border-color: {COLOR_ACCENT_TEAL_HOVER};
    }}
    QPushButton#PrimaryButton:disabled {{
        background-color: #99F6E4;
        border-color: #99F6E4;
        color: #FFFFFF;
    }}
    QPushButton#RunButton {{
        background-color: {COLOR_ACCENT_BLUE};
        color: #FFFFFF;
        border: 1px solid {COLOR_ACCENT_BLUE};
        font-weight: 600;
    }}
    QPushButton#RunButton:hover {{
        background-color: #0369A1;
        border-color: #0369A1;
    }}
    QPushButton#RunButton:disabled {{
        background-color: {COLOR_BG_SUBTLE};
        color: {COLOR_TEXT_MUTED};
        border-color: {COLOR_BORDER};
    }}
    QPushButton#SubtleButton {{
        background-color: transparent;
        color: {COLOR_TEXT_SECONDARY};
        border: 1px solid transparent;
        padding: 6px 10px;
    }}
    QPushButton#SubtleButton:hover {{
        background-color: {COLOR_BG_SUBTLE};
        color: {COLOR_TEXT_PRIMARY};
    }}
    QPushButton#DangerSubtleButton {{
        background-color: transparent;
        color: {COLOR_DANGER};
        border: 1px solid transparent;
        padding: 3px 8px;
        font-size: 8.5pt;
    }}
    QPushButton#DangerSubtleButton:hover {{
        background-color: #FEE2E2;
        border-color: #FECACA;
    }}
    QPushButton#DangerSubtleButton:disabled {{
        color: {COLOR_TEXT_MUTED};
    }}
    QLineEdit, QPlainTextEdit {{
        background-color: {COLOR_BG_SURFACE};
        color: {COLOR_TEXT_PRIMARY};
        border: 1px solid {COLOR_BORDER_STRONG};
        border-radius: 6px;
        padding: 6px 9px;
        selection-background-color: {COLOR_ACCENT_BLUE_SOFT};
        selection-color: {COLOR_TEXT_PRIMARY};
    }}
    QLineEdit:focus, QPlainTextEdit:focus {{
        border-color: {COLOR_ACCENT_BLUE};
    }}
    QLineEdit#UrlBar {{
        background-color: {COLOR_BG_APP};
        border: 1px solid {COLOR_BORDER};
        font-family: "Cascadia Code", "Consolas", monospace;
        font-size: 9.5pt;
        padding: 7px 10px;
    }}
    QTreeWidget {{
        background-color: {COLOR_BG_SURFACE};
        border: none;
        outline: 0;
        padding: 2px 4px;
    }}
    QTreeWidget::item {{
        height: 28px;
        border-radius: 5px;
        padding: 1px 4px;
    }}
    QTreeWidget::item:hover {{
        background-color: {COLOR_BG_SUBTLE};
    }}
    QTreeWidget::item:selected {{
        background-color: {COLOR_ACCENT_BLUE_SOFT};
        color: {COLOR_TEXT_PRIMARY};
    }}
    QTabWidget::pane {{
        border: 1px solid {COLOR_BORDER};
        border-radius: 6px;
        background-color: {COLOR_BG_SURFACE};
        top: -1px;
    }}
    QTabBar::tab {{
        background-color: transparent;
        color: {COLOR_TEXT_SECONDARY};
        border: none;
        border-bottom: 2px solid transparent;
        padding: 7px 14px;
        margin-right: 4px;
        font-weight: 500;
    }}
    QTabBar::tab:selected {{
        color: {COLOR_ACCENT_TEAL};
        border-bottom: 2px solid {COLOR_ACCENT_TEAL};
        font-weight: 600;
    }}
    QTabBar::tab:hover:!selected {{
        color: {COLOR_TEXT_PRIMARY};
    }}
    QTableWidget {{
        background-color: {COLOR_BG_SURFACE};
        border: 1px solid {COLOR_BORDER};
        border-radius: 6px;
        gridline-color: {COLOR_BORDER};
        alternate-background-color: {COLOR_BG_APP};
    }}
    QHeaderView::section {{
        background-color: {COLOR_BG_SUBTLE};
        color: {COLOR_TEXT_SECONDARY};
        border: none;
        border-bottom: 1px solid {COLOR_BORDER};
        border-right: 1px solid {COLOR_BORDER};
        padding: 6px 8px;
        font-size: 8.5pt;
        font-weight: 600;
    }}
    QGroupBox {{
        background-color: {COLOR_BG_SURFACE};
        border: 1px solid {COLOR_BORDER};
        border-radius: 8px;
        margin-top: 10px;
        padding: 12px 14px 10px 14px;
        font-weight: 600;
        color: {COLOR_TEXT_PRIMARY};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 12px;
        padding: 0 5px;
    }}
    QSplitter::handle {{
        background-color: {COLOR_BORDER};
        width: 1px;
    }}
    QStatusBar {{
        background-color: {COLOR_BG_SURFACE};
        border-top: 1px solid {COLOR_BORDER};
        color: {COLOR_TEXT_SECONDARY};
        font-size: 8.5pt;
    }}
    QStatusBar::item {{
        border: none;
    }}
    """
