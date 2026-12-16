"""
Crisp SVG vector icon rendering for Windows 11 Fluent UI controls.
Renders inline 24x24 Fluent stroke icons dynamically tinted to match the active
Dark or Light palette without requiring external icon asset files.
"""

from typing import Dict
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap

try:
    from PySide6.QtSvg import QSvgRenderer
    HAS_QTSVG = True
except ImportError:
    HAS_QTSVG = False


_SVG_PATHS: Dict[str, str] = {
    "menu": (
        '<line x1="4" y1="7" x2="20" y2="7" />'
        '<line x1="4" y1="12" x2="20" y2="12" />'
        '<line x1="4" y1="17" x2="20" y2="17" />'
    ),
    "generator": (
        '<rect x="3" y="3" width="8" height="8" rx="2" />'
        '<rect x="13" y="3" width="8" height="8" rx="2" />'
        '<rect x="3" y="13" width="8" height="8" rx="2" />'
        '<path d="M17 13v8M13 17h8" />'
    ),
    "database": (
        '<ellipse cx="12" cy="5.5" rx="8" ry="3" />'
        '<path d="M4 5.5v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6" />'
        '<path d="M4 11.5v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6" />'
    ),
    "notes": (
        '<path d="M6 3h9l4 4v14a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z" />'
        '<path d="M15 3v4h4" />'
        '<line x1="8" y1="12" x2="16" y2="12" />'
        '<line x1="8" y1="16" x2="13" y2="16" />'
    ),
    "cpu": (
        '<rect x="7" y="7" width="10" height="10" rx="2" />'
        '<path d="M9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4" />'
    ),
    "info": (
        '<circle cx="12" cy="12" r="9" />'
        '<line x1="12" y1="11" x2="12" y2="16" />'
        '<circle cx="12" cy="8" r="0.7" fill="currentColor" />'
    ),
    "moon": (
        '<path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11z" />'
    ),
    "sun": (
        '<circle cx="12" cy="12" r="4" />'
        '<path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41'
        'M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41" />'
    ),
    "sound_on": (
        '<polygon points="4,9 8,9 13,5 13,19 8,15 4,15" />'
        '<path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12" />'
    ),
    "sound_off": (
        '<polygon points="4,9 8,9 13,5 13,19 8,15 4,15" />'
        '<line x1="16" y1="9" x2="21" y2="15" />'
        '<line x1="21" y1="9" x2="16" y2="15" />'
    ),
    "play": '<polygon points="6,4 20,12 6,20" />',
    "stop": '<rect x="5" y="5" width="14" height="14" rx="2" />',
    "save": (
        '<path d="M5 3h11l3 3v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z" />'
        '<path d="M8 3v5h8V3M8 21v-7h8v7" />'
    ),
    "copy": (
        '<rect x="9" y="9" width="11" height="11" rx="2" />'
        '<path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1" />'
    ),
    "export": (
        '<path d="M12 3v12M8 11l4 4 4-4" />'
        '<path d="M4 17v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" />'
    ),
    "upload": (
        '<path d="M12 15V3M8 7l4-4 4 4" />'
        '<path d="M4 17v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" />'
    ),
    "spark": (
        '<path d="M13 2L4 14h7l-1 8 9-12h-7l1-8z" />'
    ),
    "chevron_left": '<polyline points="15,6 9,12 15,18" />',
    "chevron_right": '<polyline points="9,6 15,12 9,18" />',
    "command": (
        '<path d="M18 3a3 3 0 0 0-3 3v12a3 3 0 0 0 3 3 3 3 0 0 0 3-3 3 3 0 0 0-3-3H6a3 3 0 0 0-3 3 3 3 0 0 0 3 3 3 3 0 0 0 3-3V6a3 3 0 0 0-3-3 3 3 0 0 0-3 3 3 3 0 0 0 3 3h12a3 3 0 0 0 3-3 3 3 0 0 0-3-3z" />'
    ),
    "palette": (
        '<circle cx="13.5" cy="6.5" r=".5" fill="currentColor" />'
        '<circle cx="17.5" cy="10.5" r=".5" fill="currentColor" />'
        '<circle cx="8.5" cy="7.5" r=".5" fill="currentColor" />'
        '<circle cx="6.5" cy="12.5" r=".5" fill="currentColor" />'
        '<path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.926 0 1.648-.746 1.648-1.688 0-.437-.18-.835-.437-1.125-.29-.289-.438-.652-.438-1.125a1.64 1.64 0 0 1 1.668-1.668h1.996c3.051 0 5.555-2.503 5.555-5.554C21.965 6.012 17.461 2 12 2z" />'
    ),
    "tray": (
        '<path d="M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5" />'
        '<path d="M12 4v11M8 11l4 4 4-4" />'
    ),
    "check": '<polyline points="20,6 9,17 4,12" />',
    "power": (
        '<path d="M18.36 6.64a9 9 0 1 1-12.73 0" />'
        '<line x1="12" y1="2" x2="12" y2="12" />'
    ),
    "clock": (
        '<circle cx="12" cy="12" r="9" />'
        '<polyline points="12,7 12,12 15,14" />'
    ),
}


def render_svg_icon(name: str, color: str = "#F3F5F8", size: int = 18) -> QIcon:
    """
    Render a named Fluent vector icon to a HiDPI QIcon with the given hex color.
    """
    body = _SVG_PATHS.get(name, "")
    if not body or not HAS_QTSVG:
        return QIcon()

    svg_str = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round">'
        f"{body.replace('currentColor', color)}"
        "</svg>"
    )
    renderer = QSvgRenderer(QByteArray(svg_str.encode("utf-8")))
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2.0)
    return QIcon(pixmap)
