"""
Styling and Design System Tokens for AlphaNumeric Pattern Series Generator.
Implements the Windows 11 Precision Studio design system defined in DESIGN.md:
- Dark mode primary palette with crisp Light mode toggle and Windows System sync
- Segoe UI Variable typography & Cascadia Mono formula/code telemetry
- Strict 8px spatial rhythm, subtle 1px borders, and 8px/12px rounded corners
"""

from typing import Dict, Tuple


ACCENT_PRESETS: Dict[str, Dict[str, Dict[str, str]]] = {
    "azure": {
        "label": "Azure Blue",
        "dark": {
            "accent_primary": "#4CC2FF",
            "accent_solid": "#0078D4",
            "accent_solid_hover": "#1886DF",
            "accent_solid_pressed": "#005A9E",
            "accent_tint": "#173047",
            "border_focus": "#4CC2FF",
            "table_select_bg": "#153D5E",
            "table_select_fg": "#F3F5F8",
        },
        "light": {
            "accent_primary": "#0078D4",
            "accent_solid": "#0078D4",
            "accent_solid_hover": "#106EBE",
            "accent_solid_pressed": "#005A9E",
            "accent_tint": "#E0F2FE",
            "border_focus": "#0078D4",
            "table_select_bg": "#E0F2FE",
            "table_select_fg": "#0369A1",
        },
    },
    "emerald": {
        "label": "Emerald",
        "dark": {
            "accent_primary": "#34D399",
            "accent_solid": "#059669",
            "accent_solid_hover": "#10B981",
            "accent_solid_pressed": "#047857",
            "accent_tint": "#113A2F",
            "border_focus": "#34D399",
            "table_select_bg": "#114436",
            "table_select_fg": "#ECFDF5",
        },
        "light": {
            "accent_primary": "#047857",
            "accent_solid": "#047857",
            "accent_solid_hover": "#065F46",
            "accent_solid_pressed": "#064E3B",
            "accent_tint": "#D1FAE5",
            "border_focus": "#047857",
            "table_select_bg": "#D1FAE5",
            "table_select_fg": "#065F46",
        },
    },
    "violet": {
        "label": "Violet",
        "dark": {
            "accent_primary": "#A78BFA",
            "accent_solid": "#7C3AED",
            "accent_solid_hover": "#8B5CF6",
            "accent_solid_pressed": "#6D28D9",
            "accent_tint": "#2A1F47",
            "border_focus": "#A78BFA",
            "table_select_bg": "#362761",
            "table_select_fg": "#F5F3FF",
        },
        "light": {
            "accent_primary": "#6D28D9",
            "accent_solid": "#6D28D9",
            "accent_solid_hover": "#5B21B6",
            "accent_solid_pressed": "#4C1D95",
            "accent_tint": "#EDE9FE",
            "border_focus": "#6D28D9",
            "table_select_bg": "#EDE9FE",
            "table_select_fg": "#5B21B6",
        },
    },
    "amber": {
        "label": "Amber",
        "dark": {
            "accent_primary": "#FBBF24",
            "accent_solid": "#B45309",
            "accent_solid_hover": "#D97706",
            "accent_solid_pressed": "#92400E",
            "accent_tint": "#3D2B10",
            "border_focus": "#FBBF24",
            "table_select_bg": "#4B3513",
            "table_select_fg": "#FFFBEB",
        },
        "light": {
            "accent_primary": "#B45309",
            "accent_solid": "#B45309",
            "accent_solid_hover": "#92400E",
            "accent_solid_pressed": "#78350F",
            "accent_tint": "#FEF3C7",
            "border_focus": "#B45309",
            "table_select_bg": "#FEF3C7",
            "table_select_fg": "#92400E",
        },
    },
    "rose": {
        "label": "Rose",
        "dark": {
            "accent_primary": "#FB7185",
            "accent_solid": "#E11D48",
            "accent_solid_hover": "#F43F5E",
            "accent_solid_pressed": "#BE123C",
            "accent_tint": "#451220",
            "border_focus": "#FB7185",
            "table_select_bg": "#581629",
            "table_select_fg": "#FFF1F2",
        },
        "light": {
            "accent_primary": "#BE123C",
            "accent_solid": "#BE123C",
            "accent_solid_hover": "#9F1239",
            "accent_solid_pressed": "#881337",
            "accent_tint": "#FFE4E6",
            "border_focus": "#BE123C",
            "table_select_bg": "#FFE4E6",
            "table_select_fg": "#9F1239",
        },
    },
    "slate": {
        "label": "Slate",
        "dark": {
            "accent_primary": "#94A3B8",
            "accent_solid": "#475569",
            "accent_solid_hover": "#64748B",
            "accent_solid_pressed": "#334155",
            "accent_tint": "#1E293B",
            "border_focus": "#94A3B8",
            "table_select_bg": "#334155",
            "table_select_fg": "#F8FAFC",
        },
        "light": {
            "accent_primary": "#334155",
            "accent_solid": "#334155",
            "accent_solid_hover": "#1E293B",
            "accent_solid_pressed": "#0F172A",
            "accent_tint": "#E2E8F0",
            "border_focus": "#334155",
            "table_select_bg": "#E2E8F0",
            "table_select_fg": "#1E293B",
        },
    },
}

DEFAULT_ACCENT = "azure"


DARK_PALETTE: Dict[str, str] = {
    "mode": "dark",
    "bg_canvas": "#111318",
    "bg_chrome": "#171A21",
    "bg_surface": "#1E222B",
    "bg_surface_elevated": "#252A36",
    "bg_surface_hover": "#2E3443",
    "bg_surface_pressed": "#1A1E26",
    "bg_preview": "#141821",
    "border_subtle": "#2C3240",
    "border_control": "#3B4354",
    "border_focus": "#4CC2FF",
    "text_primary": "#F3F5F8",
    "text_secondary": "#9CA6B8",
    "text_muted": "#697386",
    "accent_primary": "#4CC2FF",
    "accent_solid": "#0078D4",
    "accent_solid_hover": "#1886DF",
    "accent_solid_pressed": "#005A9E",
    "accent_tint": "#173047",
    "status_success": "#34D399",
    "status_success_solid": "#107C41",
    "status_success_hover": "#148E4A",
    "status_warning": "#FBBF24",
    "status_danger": "#EF4444",
    "status_danger_solid": "#DC2626",
    "table_grid": "#262C38",
    "table_row_sep": "#222733",
    "table_select_bg": "#153D5E",
    "table_select_fg": "#F3F5F8",
}

LIGHT_PALETTE: Dict[str, str] = {
    "mode": "light",
    "bg_canvas": "#F4F6F9",
    "bg_chrome": "#ECEFF4",
    "bg_surface": "#FFFFFF",
    "bg_surface_elevated": "#F8FAFC",
    "bg_surface_hover": "#E8EDF5",
    "bg_surface_pressed": "#DCE3EE",
    "bg_preview": "#F1F5F9",
    "border_subtle": "#DDE3EC",
    "border_control": "#CBD5E1",
    "border_focus": "#0078D4",
    "text_primary": "#0F172A",
    "text_secondary": "#475569",
    "text_muted": "#94A3B8",
    "accent_primary": "#0078D4",
    "accent_solid": "#0078D4",
    "accent_solid_hover": "#106EBE",
    "accent_solid_pressed": "#005A9E",
    "accent_tint": "#E0F2FE",
    "status_success": "#0E7A3D",
    "status_success_solid": "#107C41",
    "status_success_hover": "#0F703B",
    "status_warning": "#D97706",
    "status_danger": "#DC2626",
    "status_danger_solid": "#DC2626",
    "table_grid": "#E2E8F0",
    "table_row_sep": "#F1F5F9",
    "table_select_bg": "#E0F2FE",
    "table_select_fg": "#0369A1",
}

UI_FONT_STACK = (
    "'Segoe UI Variable', 'Segoe UI Variable Text', 'Segoe UI Variable Display', "
    "'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif"
)
DISPLAY_FONT_STACK = (
    "'Segoe UI Variable Display', 'Segoe UI Variable', 'Segoe UI', "
    "-apple-system, BlinkMacSystemFont, sans-serif"
)
MONO_FONT_STACK = "'Cascadia Mono', 'Cascadia Code', 'Consolas', monospace"


def _ensure_chevron_icon_paths(mode: str, color: str) -> Dict[str, str]:
    """
    Generate crisp tiny PNG chevron icons for QComboBox and QSpinBox controls
    into a user temp cache folder so QSS renders sharp arrows in both themes.
    """
    import os
    import tempfile

    paths: Dict[str, str] = {"up": "", "down": ""}
    try:
        from PySide6.QtCore import QByteArray, Qt
        from PySide6.QtGui import QPainter, QPixmap
        from PySide6.QtSvg import QSvgRenderer
        from PySide6.QtWidgets import QApplication

        if QApplication.instance() is None:
            return paths

        cache_dir = os.path.join(tempfile.gettempdir(), "anps_fluent_icons")
        os.makedirs(cache_dir, exist_ok=True)
        specs = {
            "up": '<polyline points="6,15 12,9 18,15" />',
            "down": '<polyline points="6,9 12,15 18,9" />',
        }
        for key, body in specs.items():
            out_path = os.path.join(cache_dir, f"chevron_{key}_{mode}.png")
            if not os.path.isfile(out_path):
                svg = (
                    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
                    f'fill="none" stroke="{color}" stroke-width="2.2" '
                    'stroke-linecap="round" stroke-linejoin="round">'
                    f"{body}</svg>"
                )
                renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
                pm = QPixmap(12, 12)
                pm.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pm)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                renderer.render(painter)
                painter.end()
                pm.save(out_path, "PNG")
            paths[key] = out_path.replace("\\", "/")
    except Exception:
        pass
    return paths


def _build_stylesheet(p: Dict[str, str]) -> str:
    chevrons = _ensure_chevron_icon_paths(p["mode"], p["text_secondary"])
    down_arrow_rule = (
        f"image: url({chevrons['down']}); width: 12px; height: 12px;"
        if chevrons["down"]
        else ""
    )
    up_arrow_rule = (
        f"image: url({chevrons['up']}); width: 10px; height: 10px;"
        if chevrons["up"]
        else ""
    )
    spin_down_rule = (
        f"image: url({chevrons['down']}); width: 10px; height: 10px;"
        if chevrons["down"]
        else ""
    )
    return f"""
/* Windows 11 Precision Studio ({p['mode'].title()} Mode) */
QWidget {{
    font-family: {UI_FONT_STACK};
    font-size: 13px;
    color: {p['text_primary']};
    background-color: {p['bg_canvas']};
}}

QMainWindow, QDialog {{
    background-color: {p['bg_canvas']};
}}

QWidget#WorkspaceScrollContent {{
    background-color: {p['bg_canvas']};
}}

QScrollArea {{
    border: none;
    background-color: {p['bg_canvas']};
}}

/* Top Header Bar (56px fixed height) */
QFrame#TopHeaderBar {{
    background-color: {p['bg_chrome']};
    border-bottom: 1px solid {p['border_subtle']};
}}

QFrame#TopHeaderBar QLabel {{
    background-color: transparent;
}}

/* Collapsible Left Navigation Rail */
QFrame#NavigationRail {{
    background-color: {p['bg_chrome']};
    border-right: 1px solid {p['border_subtle']};
}}

QFrame#NavigationRail QLabel {{
    background-color: transparent;
}}

QFrame#RailDivider {{
    background-color: {p['border_subtle']};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}

QPushButton#RailCollapseBtn {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 8px;
    min-height: 36px;
    max-height: 36px;
}}

QPushButton#RailCollapseBtn:hover {{
    background-color: {p['bg_surface_hover']};
    border-color: {p['border_subtle']};
}}

QPushButton#NavRailItem {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    color: {p['text_secondary']};
    padding: 8px 12px;
    text-align: left;
    font-weight: 500;
    font-size: 13px;
    min-height: 40px;
}}

QPushButton#NavRailItem:hover {{
    background-color: {p['bg_surface_hover']};
    color: {p['text_primary']};
}}

QPushButton#NavRailItem[active="true"] {{
    background-color: {p['bg_surface']};
    border: 1px solid {p['border_subtle']};
    color: {p['text_primary']};
    font-weight: 600;
}}

/* Modular Content Cards (8px grid, 1px subtle border, 8px radius) */
QFrame#CardFrame {{
    background-color: {p['bg_surface']};
    border: 1px solid {p['border_subtle']};
    border-radius: 8px;
}}

QFrame#CardFrame QLabel {{
    background-color: transparent;
}}

QFrame#PreviewCard {{
    background-color: {p['bg_preview']};
    border: 1px solid {p['border_subtle']};
    border-radius: 12px;
}}

QFrame#PreviewCard QLabel {{
    background-color: transparent;
}}

QFrame#TelemetryTile {{
    background-color: {p['bg_surface_elevated']};
    border: 1px solid {p['border_subtle']};
    border-radius: 8px;
}}

QFrame#TelemetryTile QLabel {{
    background-color: transparent;
}}

/* Typography */
QLabel#HeaderTitle {{
    font-family: {DISPLAY_FONT_STACK};
    font-size: 18px;
    font-weight: 600;
    color: {p['text_primary']};
}}

QLabel#HeaderBreadcrumb {{
    font-family: {UI_FONT_STACK};
    font-size: 12px;
    font-weight: 500;
    color: {p['text_secondary']};
}}

QLabel#HeaderSubtitle {{
    font-size: 12px;
    color: {p['text_secondary']};
}}

QLabel#CardTitle {{
    font-size: 14px;
    font-weight: 600;
    color: {p['text_primary']};
}}

QLabel#SectionHeader {{
    font-size: 13px;
    font-weight: 600;
    color: {p['text_primary']};
}}

QLabel#PreviewLabel {{
    font-family: {MONO_FONT_STACK};
    font-size: 13px;
    font-weight: 500;
    color: {p['accent_primary']};
    background-color: transparent;
}}

QLabel#TelemetryValue {{
    font-family: {MONO_FONT_STACK};
    font-size: 13px;
    font-weight: 600;
    color: {p['text_primary']};
}}

QLabel#BadgeLabel {{
    background-color: {p['accent_tint']};
    color: {p['accent_primary']};
    border: 1px solid {p['border_subtle']};
    border-radius: 4px;
    padding: 3px 8px;
    font-weight: 600;
    font-size: 11px;
}}

/* Inputs */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
    background-color: {p['bg_surface_elevated']};
    border: 1px solid {p['border_control']};
    border-radius: 8px;
    padding: 7px 11px;
    color: {p['text_primary']};
    font-size: 13px;
    min-height: 20px;
    selection-background-color: {p['accent_solid']};
    selection-color: #ffffff;
}}

QLineEdit#CodeInput {{
    font-family: {MONO_FONT_STACK};
    font-size: 13px;
    font-weight: 500;
}}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
    border: 2px solid {p['border_focus']};
    padding: 6px 10px;
}}

QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{
    background-color: {p['bg_surface_pressed']};
    color: {p['text_muted']};
    border-color: {p['border_subtle']};
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 28px;
    border: none;
    background: transparent;
}}

QComboBox::down-arrow {{
    {down_arrow_rule}
}}

QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    background: transparent;
    border: none;
    border-left: 1px solid {p['border_subtle']};
    width: 22px;
}}

QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {{
    background-color: {p['bg_surface_hover']};
}}

QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    {up_arrow_rule}
}}

QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    {spin_down_rule}
}}

QComboBox QAbstractItemView {{
    background-color: {p['bg_surface']};
    border: 1px solid {p['border_control']};
    color: {p['text_primary']};
    selection-background-color: {p['accent_tint']};
    selection-color: {p['text_primary']};
    outline: none;
}}

/* Buttons */
QPushButton {{
    background-color: {p['bg_surface_elevated']};
    border: 1px solid {p['border_control']};
    border-radius: 8px;
    color: {p['text_primary']};
    padding: 7px 14px;
    font-weight: 500;
    font-size: 13px;
}}

QPushButton:hover {{
    background-color: {p['bg_surface_hover']};
    border-color: {p['accent_primary']};
}}

QPushButton:pressed {{
    background-color: {p['bg_surface_pressed']};
}}

QPushButton:disabled {{
    background-color: {p['bg_surface_pressed']};
    color: {p['text_muted']};
    border-color: {p['border_subtle']};
}}

QPushButton#HeaderChipBtn {{
    background-color: {p['bg_surface']};
    border: 1px solid {p['border_subtle']};
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 500;
    min-height: 22px;
}}

QPushButton#HeaderChipBtn:hover {{
    background-color: {p['bg_surface_hover']};
    border-color: {p['border_control']};
}}

QPushButton#PresetChipBtn {{
    background-color: {p['bg_surface_elevated']};
    border: 1px solid {p['border_subtle']};
    border-radius: 4px;
    color: {p['text_secondary']};
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
}}

QPushButton#PresetChipBtn:hover {{
    background-color: {p['accent_tint']};
    color: {p['accent_primary']};
    border-color: {p['accent_primary']};
}}

/* Primary Action Button */
QPushButton#PrimaryButton {{
    background-color: {p['accent_solid']};
    border: 1px solid {p['accent_solid_hover']};
    border-radius: 8px;
    color: #ffffff;
    font-weight: 600;
}}

QPushButton#PrimaryButton:hover {{
    background-color: {p['accent_solid_hover']};
}}

QPushButton#PrimaryButton:pressed {{
    background-color: {p.get('accent_solid_pressed', p['accent_solid_hover'])};
}}

QPushButton#PrimaryButton:disabled {{
    background-color: {p['bg_surface_pressed']};
    border-color: {p['border_subtle']};
    color: {p['text_muted']};
}}

/* Success Button */
QPushButton#SuccessButton {{
    background-color: {p['status_success_solid']};
    border: 1px solid {p['status_success_hover']};
    border-radius: 8px;
    color: #ffffff;
    font-weight: 600;
}}

QPushButton#SuccessButton:hover {{
    background-color: {p['status_success_hover']};
}}

QPushButton#SuccessButton:pressed {{
    background-color: #0B5C30;
}}

QPushButton#SuccessButton:disabled {{
    background-color: {p['bg_surface_pressed']};
    border-color: {p['border_subtle']};
    color: {p['text_muted']};
}}

/* Danger Button */
QPushButton#DangerButton {{
    background-color: {p['status_danger_solid']};
    border: 1px solid {p['status_danger']};
    border-radius: 8px;
    color: #ffffff;
    font-weight: 600;
}}

QPushButton#DangerButton:hover {{
    background-color: {p['status_danger']};
}}

/* Table View */
QTableView {{
    background-color: {p['bg_preview']};
    border: 1px solid {p['border_subtle']};
    border-radius: 8px;
    gridline-color: {p['table_grid']};
    color: {p['text_primary']};
    selection-background-color: {p['table_select_bg']};
    selection-color: {p['table_select_fg']};
    font-size: 13px;
    outline: none;
}}

QTableView::item {{
    padding: 4px 8px;
    border-bottom: 1px solid {p['table_row_sep']};
}}

QTableView::item:selected {{
    background-color: {p['table_select_bg']};
    color: {p['table_select_fg']};
}}

QHeaderView::section {{
    background-color: {p['bg_surface_elevated']};
    color: {p['text_secondary']};
    padding: 8px 10px;
    border: none;
    border-right: 1px solid {p['border_subtle']};
    border-bottom: 1px solid {p['border_control']};
    font-weight: 600;
    font-size: 12px;
}}

/* Scrollbars */
QScrollBar:vertical {{
    border: none;
    background: transparent;
    width: 10px;
    margin: 2px 0;
}}

QScrollBar::handle:vertical {{
    background: {p['border_control']};
    min-height: 24px;
    border-radius: 4px;
    margin: 2px;
}}

QScrollBar::handle:vertical:hover {{
    background: {p['text_secondary']};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    border: none;
    background: transparent;
    height: 10px;
    margin: 0 2px;
}}

QScrollBar::handle:horizontal {{
    background: {p['border_control']};
    min-width: 24px;
    border-radius: 4px;
    margin: 2px;
}}

QScrollBar::handle:horizontal:hover {{
    background: {p['text_secondary']};
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

/* Status Bar */
QStatusBar {{
    background-color: {p['bg_chrome']};
    border-top: 1px solid {p['border_subtle']};
    color: {p['text_secondary']};
    font-size: 12px;
    padding: 4px 12px;
}}

QStatusBar QLabel {{
    background-color: transparent;
    color: {p['text_secondary']};
    font-size: 12px;
}}

QProgressBar {{
    border: 1px solid {p['border_subtle']};
    border-radius: 4px;
    text-align: center;
    background-color: {p['bg_surface_elevated']};
    height: 14px;
    font-size: 10px;
    color: {p['text_primary']};
}}

QProgressBar::chunk {{
    background-color: {p['accent_solid']};
    border-radius: 3px;
}}

QSlider::groove:horizontal {{
    border: none;
    height: 4px;
    background: {p['border_control']};
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background: {p['accent_primary']};
    border: 2px solid {p['bg_surface']};
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
}}

/* v3.0 Fluent Toasts, Command Palette, Sparkline & Mini Actions */
QFrame#ToastCard {{
    background-color: {p['bg_surface_elevated']};
    border: 1px solid {p['border_control']};
    border-radius: 10px;
}}

QFrame#ToastCard QLabel {{
    background-color: transparent;
}}

QPushButton#ToastActionBtn {{
    background-color: {p['accent_tint']};
    color: {p['accent_primary']};
    border: 1px solid {p['accent_solid']};
    border-radius: 6px;
    padding: 4px 10px;
    min-height: 24px;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton#ToastActionBtn:hover {{
    background-color: {p['accent_solid']};
    color: #FFFFFF;
}}

QPushButton#ToastCloseBtn {{
    background-color: transparent;
    color: {p['text_muted']};
    border: none;
    border-radius: 4px;
    padding: 2px 6px;
    min-height: 20px;
    font-weight: 700;
}}

QPushButton#ToastCloseBtn:hover {{
    background-color: {p['bg_surface_hover']};
    color: {p['text_primary']};
}}

QFrame#CommandPalette {{
    background-color: {p['bg_surface']};
    border: 1px solid {p['border_control']};
    border-radius: 12px;
}}

QFrame#CommandPalette QLabel {{
    background-color: transparent;
}}

QLineEdit#CommandSearchInput {{
    background-color: {p['bg_surface_elevated']};
    border: 1px solid {p['border_control']};
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 14px;
    color: {p['text_primary']};
}}

QLineEdit#CommandSearchInput:focus {{
    border: 1px solid {p['border_focus']};
}}

QListWidget#CommandList {{
    background-color: {p['bg_surface']};
    border: none;
    outline: none;
}}

QListWidget#CommandList::item {{
    padding: 8px 12px;
    border-radius: 6px;
    color: {p['text_primary']};
}}

QListWidget#CommandList::item:selected {{
    background-color: {p['accent_tint']};
    color: {p['accent_primary']};
}}

QListWidget#CommandList::item:hover:!selected {{
    background-color: {p['bg_surface_hover']};
}}

QPushButton#MiniCopyBtn {{
    background-color: {p['bg_surface_elevated']};
    color: {p['text_primary']};
    border: 1px solid {p['border_control']};
    border-radius: 6px;
    padding: 4px 10px;
    min-height: 26px;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton#MiniCopyBtn:hover {{
    background-color: {p['bg_surface_hover']};
    border-color: {p['accent_primary']};
    color: {p['accent_primary']};
}}

QFrame#SparklineCard {{
    background-color: {p['bg_surface_elevated']};
    border: 1px solid {p['border_subtle']};
    border-radius: 8px;
}}

/* v4.0 Hardware Telemetry Strip & Capsule Pill */
QFrame#HardwareTelemetryStrip {{
    background-color: {p['bg_chrome']};
    border-bottom: 1px solid {p['border_subtle']};
}}

QFrame#HardwareTelemetryPill {{
    background-color: {p['bg_surface']};
    border: 1px solid {p['border_control']};
    border-radius: 13px;
}}
"""


LIGHT_THEME_QSS = _build_stylesheet(LIGHT_PALETTE)
DARK_THEME_QSS = _build_stylesheet(DARK_PALETTE)


def detect_windows_dark_mode() -> bool:
    """
    Detect if Windows 10/11 system apps use dark mode via Windows Registry.
    Defaults to True (dark primary) if detection is unavailable.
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
        return True


def resolve_theme_mode(theme_mode: str = "dark") -> str:
    """
    Resolve 'dark', 'light', or 'system' into concrete 'dark' or 'light'.
    """
    mode = (theme_mode or "dark").lower()
    if mode == "system":
        return "dark" if detect_windows_dark_mode() else "light"
    return "light" if mode == "light" else "dark"


def resolve_accent_key(accent_key: str = DEFAULT_ACCENT) -> str:
    key = (accent_key or DEFAULT_ACCENT).lower().strip()
    return key if key in ACCENT_PRESETS else DEFAULT_ACCENT


def get_palette(theme_mode: str = "dark", accent_key: str = DEFAULT_ACCENT) -> Dict[str, str]:
    """
    Return the concrete token dictionary for 'dark', 'light', or 'system'
    merged with the chosen accent preset ('azure', 'emerald', 'violet', 'amber').
    """
    resolved = resolve_theme_mode(theme_mode)
    base = dict(LIGHT_PALETTE if resolved == "light" else DARK_PALETTE)
    acc = ACCENT_PRESETS[resolve_accent_key(accent_key)][resolved]
    base.update(acc)
    return base


_STYLESHEET_CACHE: Dict[Tuple[str, str], str] = {}


def get_stylesheet(theme_mode: str = "dark", accent_key: str = DEFAULT_ACCENT) -> str:
    """
    Get QSS stylesheet for given theme and accent preset.
    Built on demand once QApplication exists and cached per (resolved_mode, accent).
    """
    from PySide6.QtWidgets import QApplication

    resolved = resolve_theme_mode(theme_mode)
    acc_key = resolve_accent_key(accent_key)
    cache_key = (resolved, acc_key)
    if QApplication.instance() is not None and cache_key in _STYLESHEET_CACHE:
        return _STYLESHEET_CACHE[cache_key]
    qss = _build_stylesheet(get_palette(resolved, acc_key))
    if QApplication.instance() is not None:
        _STYLESHEET_CACHE[cache_key] = qss
    return qss


def detect_active_theme_mode(widget=None) -> str:
    """
    Resolve active theme mode ('dark' or 'light') from widget parent chain or app state.
    Defaults to Dark primary when no parent MainWindow attribute is found.
    """
    cur = widget
    while cur is not None:
        if hasattr(cur, "current_theme"):
            return resolve_theme_mode(getattr(cur, "current_theme"))
        cur = cur.parent() if hasattr(cur, "parent") and callable(cur.parent) else None

    try:
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            for top in app.topLevelWidgets():
                if hasattr(top, "current_theme"):
                    return resolve_theme_mode(getattr(top, "current_theme"))
    except Exception:
        pass
    return "dark"


def apply_windows_titlebar_theme(widget, theme_mode: str = "dark") -> None:
    """
    Enable native Windows 11 DWM dark/light titlebar attribute when running on Windows.
    Only applies once the widget is visible so unshown widgets/tests never force early HWND creation.
    """
    try:
        import sys
        if sys.platform != "win32" or not widget.isVisible():
            return
        import ctypes
        from ctypes import wintypes
        hwnd = int(widget.winId())
        if not hwnd:
            return
        dwmapi = ctypes.windll.dwmapi
        dwmapi.DwmSetWindowAttribute.argtypes = [
            wintypes.HWND,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
        is_dark = 1 if resolve_theme_mode(theme_mode) == "dark" else 0
        val = ctypes.c_int(is_dark)
        # DWMWA_USE_IMMERSIVE_DARK_MODE (20 on Win11/Win10 2004+, 19 fallback)
        for attr in (20, 19):
            res = dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                wintypes.DWORD(attr),
                ctypes.byref(val),
                ctypes.sizeof(val),
            )
            if res == 0:
                break

        # DWMWA_SYSTEMBACKDROP_TYPE (38): 4 = Tabbed Mica, 2 = Mica (Win11 22H2+)
        for backdrop_val in (4, 2):
            bval = ctypes.c_int(backdrop_val)
            res = dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                wintypes.DWORD(38),
                ctypes.byref(bval),
                ctypes.sizeof(bval),
            )
            if res == 0:
                break
    except Exception:
        pass
