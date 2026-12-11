"""
Modular Windows 11 Fluent Desktop Components built strictly in Python + PySide6.

Provides:
- ModularCard: 1px bordered, 8px rounded container enforcing the 8px grid
- TelemetryTile: Compact stat block for monospace metrics
- NavRailButton: Navigation item with left active indicator pill and SVG icon
- NavigationRail: Smoothly collapsible left navigation rail (224px <-> 64px)
- TopHeaderBar: 56px top chrome bar with active view breadcrumb, Dark/Light toggle,
  Theme selector, Sound toggle, and About trigger
"""

from typing import Dict, List, Optional
from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.icons import render_svg_icon
from ui.styles import get_palette


class StatusBadge(QLabel):
    """Pill badge label that always recomputes geometry when text updates dynamically."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None):
        super().__init__(text, parent)
        self.setObjectName("BadgeLabel")
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def setText(self, text: str) -> None:
        super().setText(text)
        self.adjustSize()
        self.updateGeometry()


class ModularCard(QFrame):
    """
    Reusable Windows 11 modular card container with 1px subtle border,
    8px rounded corners, and 16px internal padding on the 8px spacing grid.
    """

    def __init__(
        self,
        title: str = "",
        badge_text: str = "",
        padding: int = 16,
        spacing: int = 8,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("CardFrame")
        self.body_layout = QVBoxLayout(self)
        self.body_layout.setContentsMargins(padding, padding, padding, padding)
        self.body_layout.setSpacing(spacing)

        self.header_row: Optional[QHBoxLayout] = None
        self.title_label: Optional[QLabel] = None
        self.badge_label: Optional[StatusBadge] = None

        if title:
            self.header_row = QHBoxLayout()
            self.header_row.setSpacing(8)
            self.title_label = QLabel(title)
            self.title_label.setObjectName("CardTitle")
            self.header_row.addWidget(self.title_label)
            if badge_text:
                self.badge_label = StatusBadge(badge_text)
                self.header_row.addWidget(self.badge_label)
            self.header_row.addStretch()
            self.body_layout.addLayout(self.header_row)


class TelemetryTile(QFrame):
    """
    Compact stat chip displaying a concise caption and monospace metric value.
    """

    def __init__(self, label: str, initial_value: str = "-", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("TelemetryTile")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(2)

        self.caption_lbl = QLabel(label)
        self.caption_lbl.setObjectName("HeaderSubtitle")
        self.value_lbl = QLabel(initial_value)
        self.value_lbl.setObjectName("TelemetryValue")
        self.value_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        layout.addWidget(self.caption_lbl)
        layout.addWidget(self.value_lbl)

    def set_value(self, value: str) -> None:
        self.value_lbl.setText(value)


class NavRailButton(QPushButton):
    """
    Navigation rail item with an animated/crisp Windows 11 active indicator pill
    along the left edge and dynamic SVG icon tinting.
    """

    def __init__(self, item_id: str, label: str, icon_name: str, parent: Optional[QWidget] = None):
        display_label = label.replace("&", "&&")
        super().__init__(display_label, parent)
        self.item_id = item_id
        self.full_label = display_label
        self.icon_name = icon_name
        self._active = False
        self._collapsed = False
        self._accent_color = QColor("#4CC2FF")

        self.setObjectName("NavRailItem")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setCheckable(False)
        self.setFixedHeight(40)
        self.setIconSize(QSize(18, 18))
        self.setToolTip(label)

    def set_active(self, active: bool) -> None:
        self._active = active
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = collapsed
        self.setText("" if collapsed else f"  {self.full_label}")
        self.setStyleSheet(
            "text-align: center; padding: 8px;" if collapsed else ""
        )

    def apply_theme(self, palette: Dict[str, str]) -> None:
        self._accent_color = QColor(palette["accent_primary"])
        icon_color = palette["accent_primary"] if self._active else palette["text_secondary"]
        self.setIcon(render_svg_icon(self.icon_name, color=icon_color, size=18))
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._active:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setBrush(self._accent_color)
            painter.setPen(Qt.PenStyle.NoPen)
            pill_h = 18
            pill_y = (self.height() - pill_h) // 2
            painter.drawRoundedRect(2, pill_y, 3, pill_h, 1.5, 1.5)
            painter.end()


class NavigationRail(QFrame):
    """
    Collapsible Windows 11 left Navigation Rail (224px expanded <-> 64px collapsed).
    """

    page_selected = Signal(str)
    collapsed_changed = Signal(bool)

    EXPANDED_WIDTH = 224
    COLLAPSED_WIDTH = 64

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("NavigationRail")
        self.setFixedWidth(self.EXPANDED_WIDTH)

        self.is_collapsed = False
        self._active_id = "generator"
        self._buttons: Dict[str, NavRailButton] = {}
        self._bottom_buttons: List[NavRailButton] = []
        self._palette = get_palette("dark")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 12, 8, 12)
        layout.setSpacing(6)

        # Collapse / Expand Toggle Row
        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        self.collapse_btn = QPushButton()
        self.collapse_btn.setObjectName("RailCollapseBtn")
        self.collapse_btn.setFixedSize(40, 36)
        self.collapse_btn.setToolTip("Collapse or expand navigation rail")
        self.collapse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.collapse_btn.clicked.connect(self.toggle_collapsed)
        top_row.addWidget(self.collapse_btn)

        self.rail_title = QLabel("WORKSPACE")
        self.rail_title.setObjectName("HeaderSubtitle")
        self.rail_title.setStyleSheet("font-size: 11px; font-weight: 700; letter-spacing: 0.8px;")
        top_row.addWidget(self.rail_title)
        top_row.addStretch()
        layout.addLayout(top_row)

        self.top_items_layout = QVBoxLayout()
        self.top_items_layout.setSpacing(4)
        layout.addLayout(self.top_items_layout)

        layout.addStretch()

        divider = QFrame()
        divider.setObjectName("RailDivider")
        layout.addWidget(divider)

        self.bottom_items_layout = QVBoxLayout()
        self.bottom_items_layout.setSpacing(4)
        layout.addLayout(self.bottom_items_layout)

        self._anim_min = QPropertyAnimation(self, b"minimumWidth", self)
        self._anim_max = QPropertyAnimation(self, b"maximumWidth", self)
        for anim in (self._anim_min, self._anim_max):
            anim.setDuration(180)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def add_nav_item(
        self,
        item_id: str,
        label: str,
        icon_name: str,
        bottom: bool = False,
    ) -> NavRailButton:
        btn = NavRailButton(item_id, label, icon_name, parent=self)
        btn.set_collapsed(self.is_collapsed)
        btn.clicked.connect(lambda: self.select_item(item_id))
        self._buttons[item_id] = btn
        if bottom:
            self._bottom_buttons.append(btn)
            self.bottom_items_layout.addWidget(btn)
        else:
            self.top_items_layout.addWidget(btn)
        btn.apply_theme(self._palette)
        return btn

    def select_item(self, item_id: str) -> None:
        if item_id not in self._buttons:
            return
        self._active_id = item_id
        for key, btn in self._buttons.items():
            btn.set_active(key == item_id)
            btn.apply_theme(self._palette)
        self.page_selected.emit(item_id)

    def set_collapsed(self, collapsed: bool, animate: bool = True) -> None:
        self.is_collapsed = collapsed
        target_w = self.COLLAPSED_WIDTH if collapsed else self.EXPANDED_WIDTH
        self.rail_title.setVisible(not collapsed)
        for btn in self._buttons.values():
            btn.set_collapsed(collapsed)

        if animate:
            cur_w = self.width() or self.EXPANDED_WIDTH
            for anim in (self._anim_min, self._anim_max):
                anim.stop()
                anim.setStartValue(cur_w)
                anim.setEndValue(target_w)
                anim.start()
        else:
            self.setFixedWidth(target_w)

        self.collapsed_changed.emit(collapsed)

    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self.is_collapsed, animate=True)

    def apply_theme(self, theme_mode: str) -> None:
        self._palette = get_palette(theme_mode)
        self.collapse_btn.setIcon(
            render_svg_icon("menu", color=self._palette["text_primary"], size=18)
        )
        for btn in self._buttons.values():
            btn.apply_theme(self._palette)


class TopHeaderBar(QFrame):
    """
    Fixed 56px Windows 11 Top Header Bar with app identity badge,
    active workspace breadcrumb, theme quick toggle + combo selector,
    sound completion toggle, and About/Documentation shortcut.
    """

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("TopHeaderBar")
        self.setFixedHeight(56)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(12)

        # App Mark Pill
        self.logo_badge = QLabel("A1")
        self.logo_badge.setFixedSize(32, 32)
        self.logo_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo_badge.setStyleSheet(
            "background-color: #0078D4; color: #FFFFFF; font-family: 'Cascadia Mono', monospace;"
            "font-weight: 700; font-size: 13px; border-radius: 8px;"
        )
        layout.addWidget(self.logo_badge)

        # Title + Active Breadcrumb
        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        self.title_label = QLabel("AlphaNumeric Pattern Series Generator")
        self.title_label.setObjectName("HeaderTitle")
        self.breadcrumb_label = QLabel("Workspace · Sequence Generator")
        self.breadcrumb_label.setObjectName("HeaderBreadcrumb")
        title_col.addWidget(self.title_label)
        title_col.addWidget(self.breadcrumb_label)
        layout.addLayout(title_col)

        layout.addStretch()

        # Live Telemetry Pill
        self.header_state_badge = StatusBadge("Ready")
        layout.addWidget(self.header_state_badge)

        # Quick Dark/Light Toggle Pill
        self.theme_toggle_btn = QPushButton("Dark Mode")
        self.theme_toggle_btn.setObjectName("HeaderChipBtn")
        self.theme_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_toggle_btn.setToolTip("Toggle between Dark Mode (Primary) and Light Mode")
        layout.addWidget(self.theme_toggle_btn)

        # Theme Combo (Light=0, Dark=1, System=2 for full test & preference support)
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Light", "light")
        self.theme_combo.addItem("Dark", "dark")
        self.theme_combo.addItem("Windows System", "system")
        self.theme_combo.setMinimumWidth(132)
        self.theme_combo.setToolTip("Select theme: Dark (Primary), Light, or match Windows System")
        layout.addWidget(self.theme_combo)

        # Sound Completion Toggle
        self.sound_btn = QPushButton()
        self.sound_btn.setObjectName("HeaderChipBtn")
        self.sound_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sound_btn.setToolTip("Toggle completion sound when saving generated series to the database")
        layout.addWidget(self.sound_btn)

        # About & Docs Trigger
        self.about_btn = QPushButton("ℹ About")
        self.about_btn.setObjectName("HeaderChipBtn")
        self.about_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.about_btn.setToolTip("View App Details, How to Use Guide, Developer Info & Complete Documentation")
        layout.addWidget(self.about_btn)

    def set_view_title(self, view_name: str) -> None:
        self.breadcrumb_label.setText(f"Workspace · {view_name}")

    def apply_theme(self, theme_mode: str, sound_enabled: bool) -> None:
        palette = get_palette(theme_mode)
        is_dark = palette["mode"] == "dark"
        self.theme_toggle_btn.setIcon(
            render_svg_icon("sun" if is_dark else "moon", color=palette["accent_primary"], size=15)
        )
        self.theme_toggle_btn.setText("Light Mode" if is_dark else "Dark Mode")
        self.sound_btn.setIcon(
            render_svg_icon(
                "sound_on" if sound_enabled else "sound_off",
                color=palette["accent_primary"] if sound_enabled else palette["text_secondary"],
                size=15,
            )
        )
