"""
Styling and Theme Definitions for AlphaNumeric Pattern Series Generator.
Windows 11 Fluent-inspired Light, Dark, and System Themes.
"""

from typing import Dict

LIGHT_THEME_QSS = """
/* Windows 11 Fluent Light Theme */
QWidget {
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
    font-size: 13px;
    color: #1c1c1c;
    background-color: #f3f3f3;
}

QMainWindow, QDialog {
    background-color: #f3f3f3;
}

/* Card Containers */
QFrame#CardFrame {
    background-color: #ffffff;
    border: 1px solid #e5e5e5;
    border-radius: 8px;
}

QFrame#PreviewCard {
    background-color: #f9fafb;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
}

/* Typography */
QLabel#HeaderTitle {
    font-size: 20px;
    font-weight: 600;
    color: #0f172a;
}

QLabel#HeaderSubtitle {
    font-size: 12px;
    color: #64748b;
}

QLabel#SectionHeader {
    font-size: 13px;
    font-weight: 600;
    color: #334155;
}

QLabel#PreviewLabel {
    font-family: 'Cascadia Mono', 'Consolas', monospace;
    font-size: 12px;
    color: #0369a1;
    background-color: transparent;
}

QLabel#BadgeLabel {
    background-color: #e0f2fe;
    color: #0369a1;
    border-radius: 4px;
    padding: 2px 8px;
    font-weight: 600;
    font-size: 11px;
}

/* Inputs */
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextEdit {
    background-color: #ffffff;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    padding: 7px 11px;
    color: #111827;
    font-size: 13px;
    selection-background-color: #0078d4;
    selection-color: #ffffff;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {
    border: 2px solid #0078d4;
    padding: 6px 10px;
}

QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {
    background-color: #f3f4f6;
    color: #9ca3af;
    border-color: #e5e7eb;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border-left: none;
}

/* Buttons */
QPushButton {
    background-color: #ffffff;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    color: #1f2937;
    padding: 7px 16px;
    font-weight: 500;
    font-size: 13px;
}

QPushButton:hover {
    background-color: #f9fafb;
    border-color: #9ca3af;
}

QPushButton:pressed {
    background-color: #f3f4f6;
    border-color: #6b7280;
}

QPushButton:disabled {
    background-color: #f3f4f6;
    color: #9ca3af;
    border-color: #e5e7eb;
}

/* Primary Action Button */
QPushButton#PrimaryButton {
    background-color: #0078d4;
    border: 1px solid #0067b8;
    color: #ffffff;
    font-weight: 600;
}

QPushButton#PrimaryButton:hover {
    background-color: #106ebe;
    border-color: #005a9e;
}

QPushButton#PrimaryButton:pressed {
    background-color: #005a9e;
}

QPushButton#PrimaryButton:disabled {
    background-color: #c7e0f4;
    border-color: #b4d6f1;
    color: #ffffff;
}

/* Success Button */
QPushButton#SuccessButton {
    background-color: #107c41;
    border: 1px solid #0b6a37;
    color: #ffffff;
    font-weight: 600;
}

QPushButton#SuccessButton:hover {
    background-color: #0f703b;
}

QPushButton#SuccessButton:pressed {
    background-color: #0b5c30;
}

/* Danger Button */
QPushButton#DangerButton {
    background-color: #dc2626;
    border: 1px solid #b91c1c;
    color: #ffffff;
    font-weight: 600;
}

QPushButton#DangerButton:hover {
    background-color: #b91c1c;
}

QPushButton#DangerButton:pressed {
    background-color: #991b1b;
}

/* Table View */
QTableView {
    background-color: #ffffff;
    border: 1px solid #e5e5e5;
    border-radius: 6px;
    gridline-color: #e2e8f0;
    color: #0f172a;
    selection-background-color: #e0f2fe;
    selection-color: #0f172a;
    font-size: 13px;
    outline: none;
}

QTableView::item {
    padding: 4px 8px;
    border-bottom: 1px solid #f1f5f9;
}

QTableView::item:selected {
    background-color: #e0f2fe;
    color: #0369a1;
}

QHeaderView::section {
    background-color: #f8fafc;
    color: #475569;
    padding: 8px 10px;
    border: none;
    border-right: 1px solid #e2e8f0;
    border-bottom: 2px solid #cbd5e1;
    font-weight: 600;
    font-size: 12px;
}

/* Scrollbars */
QScrollBar:vertical {
    border: none;
    background: #f1f5f9;
    width: 12px;
    margin: 0px;
    border-radius: 6px;
}

QScrollBar::handle:vertical {
    background: #cbd5e1;
    min-height: 24px;
    border-radius: 5px;
    margin: 2px;
}

QScrollBar::handle:vertical:hover {
    background: #94a3b8;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    border: none;
    background: #f1f5f9;
    height: 12px;
    margin: 0px;
    border-radius: 6px;
}

QScrollBar::handle:horizontal {
    background: #cbd5e1;
    min-width: 24px;
    border-radius: 5px;
    margin: 2px;
}

QScrollBar::handle:horizontal:hover {
    background: #94a3b8;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

/* Status Bar */
QStatusBar {
    background-color: #ffffff;
    border-top: 1px solid #e5e5e5;
    color: #475569;
    font-size: 12px;
    padding: 4px 8px;
}

QProgressBar {
    border: 1px solid #e2e8f0;
    border-radius: 4px;
    text-align: center;
    background-color: #f1f5f9;
    height: 14px;
    font-size: 10px;
    color: #334155;
}

QProgressBar::chunk {
    background-color: #0078d4;
    border-radius: 3px;
}
"""

DARK_THEME_QSS = """
/* Windows 11 Fluent Dark Theme */
QWidget {
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
    font-size: 13px;
    color: #f3f4f6;
    background-color: #202020;
}

QMainWindow, QDialog {
    background-color: #202020;
}

/* Card Containers */
QFrame#CardFrame {
    background-color: #2b2b2b;
    border: 1px solid #383838;
    border-radius: 8px;
}

QFrame#PreviewCard {
    background-color: #1f242d;
    border: 1px solid #333d4b;
    border-radius: 6px;
}

/* Typography */
QLabel#HeaderTitle {
    font-size: 20px;
    font-weight: 600;
    color: #f8fafc;
}

QLabel#HeaderSubtitle {
    font-size: 12px;
    color: #94a3b8;
}

QLabel#SectionHeader {
    font-size: 13px;
    font-weight: 600;
    color: #e2e8f0;
}

QLabel#PreviewLabel {
    font-family: 'Cascadia Mono', 'Consolas', monospace;
    font-size: 12px;
    color: #38bdf8;
    background-color: transparent;
}

QLabel#BadgeLabel {
    background-color: #0c4a6e;
    color: #7dd3fc;
    border-radius: 4px;
    padding: 2px 8px;
    font-weight: 600;
    font-size: 11px;
}

/* Inputs */
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextEdit {
    background-color: #1e1e1e;
    border: 1px solid #404040;
    border-radius: 6px;
    padding: 7px 11px;
    color: #f3f4f6;
    font-size: 13px;
    selection-background-color: #0078d4;
    selection-color: #ffffff;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {
    border: 2px solid #60cdff;
    padding: 6px 10px;
}

QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {
    background-color: #262626;
    color: #6b7280;
    border-color: #333333;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border-left: none;
}

/* Buttons */
QPushButton {
    background-color: #2d2d2d;
    border: 1px solid #404040;
    border-radius: 6px;
    color: #f3f4f6;
    padding: 7px 16px;
    font-weight: 500;
    font-size: 13px;
}

QPushButton:hover {
    background-color: #383838;
    border-color: #555555;
}

QPushButton:pressed {
    background-color: #1f1f1f;
    border-color: #303030;
}

QPushButton:disabled {
    background-color: #262626;
    color: #555555;
    border-color: #333333;
}

/* Primary Action Button */
QPushButton#PrimaryButton {
    background-color: #0078d4;
    border: 1px solid #0086f0;
    color: #ffffff;
    font-weight: 600;
}

QPushButton#PrimaryButton:hover {
    background-color: #1886df;
}

QPushButton#PrimaryButton:pressed {
    background-color: #006cbd;
}

QPushButton#PrimaryButton:disabled {
    background-color: #1c3d5a;
    border-color: #234d70;
    color: #6b8ba4;
}

/* Success Button */
QPushButton#SuccessButton {
    background-color: #107c41;
    border: 1px solid #16934e;
    color: #ffffff;
    font-weight: 600;
}

QPushButton#SuccessButton:hover {
    background-color: #148e4a;
}

QPushButton#SuccessButton:pressed {
    background-color: #0e6b37;
}

/* Danger Button */
QPushButton#DangerButton {
    background-color: #dc2626;
    border: 1px solid #ef4444;
    color: #ffffff;
    font-weight: 600;
}

QPushButton#DangerButton:hover {
    background-color: #ef4444;
}

QPushButton#DangerButton:pressed {
    background-color: #b91c1c;
}

/* Table View */
QTableView {
    background-color: #1e1e1e;
    border: 1px solid #383838;
    border-radius: 6px;
    gridline-color: #333333;
    color: #f1f5f9;
    selection-background-color: #004c87;
    selection-color: #ffffff;
    font-size: 13px;
    outline: none;
}

QTableView::item {
    padding: 4px 8px;
    border-bottom: 1px solid #2a2a2a;
}

QTableView::item:selected {
    background-color: #004c87;
    color: #ffffff;
}

QHeaderView::section {
    background-color: #262626;
    color: #cbd5e1;
    padding: 8px 10px;
    border: none;
    border-right: 1px solid #383838;
    border-bottom: 2px solid #404040;
    font-weight: 600;
    font-size: 12px;
}

/* Scrollbars */
QScrollBar:vertical {
    border: none;
    background: #1e1e1e;
    width: 12px;
    margin: 0px;
    border-radius: 6px;
}

QScrollBar::handle:vertical {
    background: #404040;
    min-height: 24px;
    border-radius: 5px;
    margin: 2px;
}

QScrollBar::handle:vertical:hover {
    background: #555555;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    border: none;
    background: #1e1e1e;
    height: 12px;
    margin: 0px;
    border-radius: 6px;
}

QScrollBar::handle:horizontal {
    background: #404040;
    min-width: 24px;
    border-radius: 5px;
    margin: 2px;
}

QScrollBar::handle:horizontal:hover {
    background: #555555;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

/* Status Bar */
QStatusBar {
    background-color: #2b2b2b;
    border-top: 1px solid #383838;
    color: #94a3b8;
    font-size: 12px;
    padding: 4px 8px;
}

QProgressBar {
    border: 1px solid #404040;
    border-radius: 4px;
    text-align: center;
    background-color: #1e1e1e;
    height: 14px;
    font-size: 10px;
    color: #e2e8f0;
}

QProgressBar::chunk {
    background-color: #0078d4;
    border-radius: 3px;
}
"""


def detect_windows_dark_mode() -> bool:
    """
    Detect if Windows 10/11 system apps use dark mode via Windows Registry.
    """
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        )
        val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        winreg.CloseKey(key)
        return val == 0
    except Exception:
        return False


def get_stylesheet(theme_mode: str = "light") -> str:
    """
    Get stylesheet for given theme: 'light', 'dark', or 'system'.
    """
    mode = theme_mode.lower()
    if mode == "system":
        is_dark = detect_windows_dark_mode()
        return DARK_THEME_QSS if is_dark else LIGHT_THEME_QSS
    elif mode == "dark":
        return DARK_THEME_QSS
    else:
        return LIGHT_THEME_QSS
