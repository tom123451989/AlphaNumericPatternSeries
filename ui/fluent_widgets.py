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

from typing import Callable, Dict, List, Optional, Tuple
from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ui.icons import render_svg_icon
from ui.styles import ACCENT_PRESETS, DEFAULT_ACCENT, get_palette, resolve_accent_key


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

    def apply_theme(self, theme_mode: str, accent_key: str = DEFAULT_ACCENT) -> None:
        self._palette = get_palette(theme_mode, accent_key)
        self.collapse_btn.setIcon(
            render_svg_icon("menu", color=self._palette["text_primary"], size=18)
        )
        for btn in self._buttons.values():
            btn.apply_theme(self._palette)


class TopHeaderBar(QFrame):
    """
    Fixed 56px Windows 11 Top Header Bar with app identity badge,
    active workspace breadcrumb, Command Palette shortcut, Accent selector,
    Dark/Light toggle + combo selector, Sound toggle, Tray button, and About trigger.
    """

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("TopHeaderBar")
        self.setFixedHeight(56)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(10)

        # App Mark Icon (uses crisp v4.0 Fluent app_icon.png badge with A1 fallback)
        self.logo_badge = QLabel("A1")
        self.logo_badge.setFixedSize(34, 34)
        self.logo_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        try:
            from ui.about_dialog import resolve_asset_file

            ico_png = resolve_asset_file("app_icon.png")
            if ico_png:
                pm = QPixmap(ico_png)
                if not pm.isNull():
                    self.logo_badge.setPixmap(
                        pm.scaled(
                            34,
                            34,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    )
                    self.logo_badge.setText("")
        except Exception:
            pass
        if self.logo_badge.pixmap() is None or self.logo_badge.pixmap().isNull():
            self.logo_badge.setStyleSheet(
                "background-color: #155EEF; color: #FFFFFF; font-family: 'Cascadia Mono', monospace;"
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

        # Command Palette Button (Ctrl+K)
        self.cmd_palette_btn = QPushButton("Ctrl+K")
        self.cmd_palette_btn.setObjectName("HeaderChipBtn")
        self.cmd_palette_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cmd_palette_btn.setToolTip("Open Command Palette (Ctrl+K)")
        layout.addWidget(self.cmd_palette_btn)

        # Accent Selector Combo
        self.accent_combo = QComboBox()
        for key, meta in ACCENT_PRESETS.items():
            self.accent_combo.addItem(str(meta["label"]), key)
        self.accent_combo.setMinimumWidth(112)
        self.accent_combo.setToolTip("Select Accent Color (Azure Blue, Emerald, Violet, Amber, Rose, Slate)")
        layout.addWidget(self.accent_combo)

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
        self.theme_combo.setMinimumWidth(124)
        self.theme_combo.setToolTip("Select theme: Dark (Primary), Light, or match Windows System")
        layout.addWidget(self.theme_combo)

        # Sound Completion Toggle
        self.sound_btn = QPushButton()
        self.sound_btn.setObjectName("HeaderChipBtn")
        self.sound_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sound_btn.setToolTip("Toggle completion sound when saving generated series to the database")
        layout.addWidget(self.sound_btn)

        # Dedicated Minimize to Tray Button
        self.tray_btn = QPushButton("Tray")
        self.tray_btn.setObjectName("HeaderChipBtn")
        self.tray_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tray_btn.setToolTip("Minimize window to the Windows System Tray")
        layout.addWidget(self.tray_btn)

        # About & Docs Trigger
        self.about_btn = QPushButton("ℹ About")
        self.about_btn.setObjectName("HeaderChipBtn")
        self.about_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.about_btn.setToolTip("View App Details, How to Use Guide, Developer Info & Complete Documentation")
        layout.addWidget(self.about_btn)

    def set_view_title(self, view_name: str) -> None:
        self.breadcrumb_label.setText(f"Workspace · {view_name}")

    def apply_theme(self, theme_mode: str, sound_enabled: bool, accent_key: str = DEFAULT_ACCENT) -> None:
        palette = get_palette(theme_mode, accent_key)
        is_dark = palette["mode"] == "dark"
        if self.logo_badge.pixmap() is None or self.logo_badge.pixmap().isNull():
            self.logo_badge.setStyleSheet(
                f"background-color: {palette['accent_solid']}; color: #FFFFFF; "
                "font-family: 'Cascadia Mono', monospace; font-weight: 700; "
                "font-size: 13px; border-radius: 8px;"
            )
        else:
            self.logo_badge.setStyleSheet("background-color: transparent;")
        self.cmd_palette_btn.setIcon(
            render_svg_icon("command", color=palette["accent_primary"], size=14)
        )
        self.tray_btn.setIcon(
            render_svg_icon("tray", color=palette["text_secondary"], size=14)
        )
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


class ThroughputSparkline(QFrame):
    """
    Lightweight custom-painted sparkline chart displaying live worker throughput
    (entries/sec) over recent runs on the System & Compute view.
    """

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("SparklineCard")
        self.setMinimumHeight(110)
        self._samples: List[float] = []
        self._palette = get_palette("dark", DEFAULT_ACCENT)

    def push_sample(self, entries_per_sec: float) -> None:
        if entries_per_sec <= 0:
            return
        self._samples.append(float(entries_per_sec))
        if len(self._samples) > 36:
            self._samples = self._samples[-36:]
        self.update()

    def clear_samples(self) -> None:
        self._samples.clear()
        self.update()

    def samples(self) -> List[float]:
        return list(self._samples)

    def apply_theme(self, theme_mode: str, accent_key: str = DEFAULT_ACCENT) -> None:
        self._palette = get_palette(theme_mode, accent_key)
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()
        pad_x, pad_top, pad_bottom = 14, 24, 16
        plot_w = max(10, w - 2 * pad_x)
        plot_h = max(10, h - pad_top - pad_bottom)

        # Baseline grid
        painter.setPen(QPen(QColor(self._palette["border_subtle"]), 1, Qt.PenStyle.DashLine))
        for ratio in (0.25, 0.5, 0.75, 1.0):
            y = int(pad_top + plot_h * ratio)
            painter.drawLine(pad_x, y, w - pad_x, y)

        if not self._samples:
            painter.setPen(QColor(self._palette["text_muted"]))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Run a batch to record live throughput samples (entries/sec)",
            )
            painter.end()
            return

        max_val = max(self._samples)
        min_val = min(self._samples)
        span = max(1.0, max_val - min_val) if len(self._samples) > 1 else max(1.0, max_val)

        pts: List[QPoint] = []
        count = len(self._samples)
        for i, val in enumerate(self._samples):
            x = pad_x + (plot_w // 2 if count == 1 else int((i / (count - 1)) * plot_w))
            norm = 0.5 if (count == 1 or max_val == min_val) else (val - min_val) / span
            y = int(pad_top + plot_h - norm * (plot_h - 6) - 3)
            pts.append(QPoint(x, y))

        line_path = QPainterPath()
        line_path.moveTo(pts[0])
        for pt in pts[1:]:
            line_path.lineTo(pt)

        # Area fill under curve
        if len(pts) > 1:
            area_path = QPainterPath(line_path)
            area_path.lineTo(pts[-1].x(), pad_top + plot_h)
            area_path.lineTo(pts[0].x(), pad_top + plot_h)
            area_path.closeSubpath()

            accent_c = QColor(self._palette["accent_primary"])
            grad = QLinearGradient(0, pad_top, 0, pad_top + plot_h)
            c_top = QColor(accent_c)
            c_top.setAlpha(72)
            c_bot = QColor(accent_c)
            c_bot.setAlpha(5)
            grad.setColorAt(0.0, c_top)
            grad.setColorAt(1.0, c_bot)
            painter.fillPath(area_path, grad)

        painter.setPen(QPen(QColor(self._palette["accent_primary"]), 2.2))
        if len(pts) > 1:
            painter.drawPath(line_path)

        painter.setBrush(QColor(self._palette["accent_primary"]))
        painter.setPen(QPen(QColor(self._palette["bg_surface"]), 1.5))
        for pt in pts:
            painter.drawEllipse(pt, 3, 3)

        latest = self._samples[-1]
        painter.setPen(QColor(self._palette["text_secondary"]))
        painter.drawText(
            pad_x,
            4,
            plot_w,
            18,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"Latest: {latest:,.0f} /sec   |   Peak: {max_val:,.0f} /sec   ({count} samples)",
        )
        painter.end()


class ToastNotification(QFrame):
    """Non-blocking Windows 11 Fluent Toast banner shown bottom-right inside MainWindow."""

    closed = Signal(object)

    def __init__(
        self,
        title: str,
        message: str = "",
        level: str = "info",
        action_label: str = "",
        action_cb: Optional[Callable[[], None]] = None,
        duration_ms: int = 3800,
        theme_mode: str = "dark",
        accent_key: str = DEFAULT_ACCENT,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("ToastCard")
        self.setFixedWidth(340)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        palette = get_palette(theme_mode, accent_key)
        level_colors = {
            "success": palette["status_success"],
            "warning": palette["status_warning"],
            "error": palette["status_danger"],
            "info": palette["accent_primary"],
        }
        badge_color = level_colors.get(level, palette["accent_primary"])
        icon_name = "check" if level == "success" else ("spark" if level == "info" else "info")

        root = QHBoxLayout(self)
        root.setContentsMargins(12, 10, 10, 10)
        root.setSpacing(10)

        icon_lbl = QLabel()
        icon_lbl.setFixedSize(22, 22)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setPixmap(render_svg_icon(icon_name, color=badge_color, size=18).pixmap(18, 18))
        root.addWidget(icon_lbl, 0, Qt.AlignmentFlag.AlignTop)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        title_lbl = QLabel(title)
        title_lbl.setStyleSheet(f"font-weight: 700; font-size: 13px; color: {palette['text_primary']};")
        title_lbl.setWordWrap(True)
        text_col.addWidget(title_lbl)

        if message:
            msg_lbl = QLabel(message)
            msg_lbl.setStyleSheet(f"font-size: 12px; color: {palette['text_secondary']};")
            msg_lbl.setWordWrap(True)
            text_col.addWidget(msg_lbl)
        root.addLayout(text_col, 1)

        if action_label and action_cb is not None:
            action_btn = QPushButton(action_label)
            action_btn.setObjectName("ToastActionBtn")
            action_btn.setCursor(Qt.CursorShape.PointingHandCursor)

            def _on_action():
                try:
                    action_cb()
                finally:
                    self.dismiss()

            action_btn.clicked.connect(_on_action)
            root.addWidget(action_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        close_btn = QPushButton("×")
        close_btn.setObjectName("ToastCloseBtn")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.dismiss)
        root.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignTop)

        self.adjustSize()

        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(1.0)
        self.setGraphicsEffect(self._opacity)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)
        if duration_ms > 0:
            self._timer.start(duration_ms)

        self._dismissed = False

    def dismiss(self) -> None:
        if self._dismissed:
            return
        self._dismissed = True
        self._timer.stop()
        self.closed.emit(self)
        self.hide()
        self.deleteLater()


class ToastManager:
    """Manages stacked Fluent Toast notifications anchored bottom-right inside a parent widget."""

    def __init__(self, host_widget: QWidget):
        self.host = host_widget
        self.toasts: List[ToastNotification] = []
        self.theme_mode = "dark"
        self.accent_key = DEFAULT_ACCENT

    def set_theme(self, theme_mode: str, accent_key: str = DEFAULT_ACCENT) -> None:
        self.theme_mode = theme_mode
        self.accent_key = accent_key

    def show_toast(
        self,
        title: str,
        message: str = "",
        level: str = "info",
        action_label: str = "",
        action_cb: Optional[Callable[[], None]] = None,
        duration_ms: int = 3800,
    ) -> ToastNotification:
        while len(self.toasts) >= 3:
            oldest = self.toasts.pop(0)
            oldest.dismiss()

        toast = ToastNotification(
            title=title,
            message=message,
            level=level,
            action_label=action_label,
            action_cb=action_cb,
            duration_ms=duration_ms,
            theme_mode=self.theme_mode,
            accent_key=self.accent_key,
            parent=self.host,
        )
        toast.closed.connect(self._on_toast_closed)
        self.toasts.append(toast)
        toast.show()
        toast.raise_()
        self.reposition()
        return toast

    def _on_toast_closed(self, toast: ToastNotification) -> None:
        if toast in self.toasts:
            self.toasts.remove(toast)
        self.reposition()

    def reposition(self) -> None:
        if not self.host:
            return
        margin_right = 20
        margin_bottom = 38
        gap = 8
        host_w = self.host.width()
        host_h = self.host.height()
        y_cursor = host_h - margin_bottom
        for toast in reversed(self.toasts):
            toast.adjustSize()
            th = toast.height()
            tw = toast.width()
            x = max(12, host_w - tw - margin_right)
            y = max(60, y_cursor - th)
            toast.move(x, y)
            y_cursor = y - gap


class CommandPaletteOverlay(QDialog):
    """
    Windows 11 style Ctrl+K quick Command Palette overlay for instant navigation
    and workflow actions.
    """

    def __init__(
        self,
        commands: List[Tuple[str, str, Callable[[], None]]],
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Command Palette")
        self.setModal(True)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setMinimumWidth(500)
        self.setMaximumHeight(420)
        self._commands = commands

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setObjectName("CommandPalette")
        outer.addWidget(card)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        header = QLabel("Command Palette  (Enter to run · Esc to close)")
        header.setObjectName("HeaderSubtitle")
        layout.addWidget(header)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("CommandSearchInput")
        self.search_input.setPlaceholderText("Type a command or workspace (e.g. Generate, Database, Export, Accent)...")
        self.search_input.textChanged.connect(self._filter_commands)
        self.search_input.returnPressed.connect(self._execute_selected)
        layout.addWidget(self.search_input)

        self.list_widget = QListWidget()
        self.list_widget.setObjectName("CommandList")
        self.list_widget.setMinimumHeight(240)
        self.list_widget.itemActivated.connect(lambda _: self._execute_selected())
        layout.addWidget(self.list_widget)

        self._filter_commands("")
        self.search_input.setFocus()

    def _filter_commands(self, text: str) -> None:
        query = (text or "").strip().lower()
        self.list_widget.clear()
        for label, shortcut, cb in self._commands:
            if not query or query in label.lower() or query in shortcut.lower():
                display = f"{label}    [{shortcut}]" if shortcut else label
                item = QListWidgetItem(display)
                item.setData(Qt.ItemDataRole.UserRole, cb)
                self.list_widget.addItem(item)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def _execute_selected(self) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            self.reject()
            return
        cb = item.data(Qt.ItemDataRole.UserRole)
        self.accept()
        if callable(cb):
            cb()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Down:
            cur = self.list_widget.currentRow()
            if cur + 1 < self.list_widget.count():
                self.list_widget.setCurrentRow(cur + 1)
            return
        if event.key() == Qt.Key.Key_Up:
            cur = self.list_widget.currentRow()
            if cur > 0:
                self.list_widget.setCurrentRow(cur - 1)
            return
        super().keyPressEvent(event)


class BigIntSpinBox(QWidget):
    """
    Arbitrary-precision positive integer input widget replacing 32-bit QSpinBox
    so users can enter Billions, Trillions, Quadrillions, Quintillions, or any integer
    (plus shorthand like '1T', '500T', '1Q', '1e15') with zero overflow.
    """

    valueChanged = Signal(object)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._min_val: int = 1
        self._max_val: Optional[int] = None
        self._single_step: int = 100
        self._value: int = 1

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.line_edit = QLineEdit("1")
        self.line_edit.setObjectName("CodeInput")
        self.line_edit.setMinimumHeight(36)
        self.line_edit.setPlaceholderText("Count, e.g. 1000, 1T, 1.0e+121")
        self.line_edit.setToolTip(
            "Enter any positive integer, shorthand (1T, 100T, 1Q), or scientific notation (e.g. 1.0e+121)"
        )
        self.line_edit.textChanged.connect(self._on_raw_text_changed)
        self.line_edit.editingFinished.connect(self._commit_from_text)
        layout.addWidget(self.line_edit, stretch=1)

        self.dec_btn = QPushButton("−")
        self.dec_btn.setObjectName("PresetChipBtn")
        self.dec_btn.setFixedSize(30, 36)
        self.dec_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dec_btn.clicked.connect(lambda: self._step(-1))
        layout.addWidget(self.dec_btn)

        self.inc_btn = QPushButton("+")
        self.inc_btn.setObjectName("PresetChipBtn")
        self.inc_btn.setFixedSize(30, 36)
        self.inc_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.inc_btn.clicked.connect(lambda: self._step(1))
        layout.addWidget(self.inc_btn)

    def setRange(self, min_val: int, max_val: Optional[int] = None) -> None:
        self._min_val = int(min_val)
        self._max_val = int(max_val) if max_val is not None else None
        if self._value < self._min_val:
            self.setValue(self._min_val)
        elif self._max_val is not None and self._value > self._max_val:
            self.setValue(self._max_val)

    def setSingleStep(self, step: int) -> None:
        self._single_step = max(1, int(step))

    def _clamp(self, val: int) -> int:
        if val < self._min_val:
            val = self._min_val
        if self._max_val is not None and val > self._max_val:
            val = self._max_val
        return val

    def _on_raw_text_changed(self, raw: str) -> None:
        from core.sequence_generator import parse_large_count

        txt = (raw or "").strip()
        if not txt:
            return
        try:
            parsed = self._clamp(parse_large_count(txt))
        except Exception:
            return
        if parsed != self._value:
            self._value = parsed
            self.valueChanged.emit(parsed)

    def _commit_from_text(self) -> int:
        from core.sequence_generator import format_exact_scientific, parse_large_count

        raw = self.line_edit.text().strip()
        try:
            parsed = self._clamp(parse_large_count(raw))
        except Exception:
            parsed = self._value
            self.setValue(parsed)
            return parsed

        changed = parsed != self._value
        self._value = parsed
        # Preserve clean user notation (e.g. "1.0e+121", "1T") for large counts
        if parsed >= 10**15 and raw:
            pass
        else:
            formatted = format_exact_scientific(parsed) if parsed >= 10**18 else str(parsed)
            if self.line_edit.text() != formatted:
                self.line_edit.blockSignals(True)
                self.line_edit.setText(formatted)
                self.line_edit.blockSignals(False)
        if changed:
            self.valueChanged.emit(parsed)
        return parsed

    def value(self) -> int:
        from core.sequence_generator import parse_large_count

        raw = self.line_edit.text().strip()
        if raw:
            try:
                parsed = self._clamp(parse_large_count(raw))
                if parsed != self._value:
                    self._value = parsed
                return parsed
            except Exception:
                pass
        return self._value

    def setValue(self, val: int) -> None:
        from core.sequence_generator import format_exact_scientific

        new_val = self._clamp(int(val))
        changed = new_val != self._value
        self._value = new_val
        formatted = format_exact_scientific(new_val) if new_val >= 10**18 else str(new_val)
        if self.line_edit.text() != formatted:
            self.line_edit.blockSignals(True)
            self.line_edit.setText(formatted)
            self.line_edit.blockSignals(False)
        if changed:
            self.valueChanged.emit(new_val)

    def setDisplayText(self, val: int, display_text: Optional[str] = None) -> None:
        """Set exact integer value while optionally preserving clean user notation (e.g. '1.0e+121', '1T')."""
        from core.sequence_generator import format_exact_scientific, parse_large_count

        new_val = self._clamp(int(val))
        changed = new_val != self._value
        self._value = new_val

        chosen = (display_text or "").strip()
        keep_raw = False
        if chosen:
            try:
                if self._clamp(parse_large_count(chosen)) == new_val:
                    keep_raw = True
            except Exception:
                keep_raw = False

        formatted = chosen if keep_raw else (
            format_exact_scientific(new_val) if new_val >= 10**18 else str(new_val)
        )
        if self.line_edit.text() != formatted:
            self.line_edit.blockSignals(True)
            self.line_edit.setText(formatted)
            self.line_edit.blockSignals(False)
        if changed:
            self.valueChanged.emit(new_val)

    def text(self) -> str:
        return self.line_edit.text()

    def _step(self, direction: int) -> None:
        cur = self.value()
        delta = self._single_step * direction
        self.setValue(cur + delta)

    def hasFocus(self) -> bool:
        return super().hasFocus() or self.line_edit.hasFocus()

    def setFocus(self) -> None:
        self.line_edit.setFocus()
        self.line_edit.selectAll()


class HardwareTelemetryPill(QFrame):
    """
    Compact Windows 11 rounded capsule pill displaying live hardware utilization
    and temperatures (CPU, RAM, GPU, HDD) updated asynchronously off the GUI thread.
    """

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("HardwareTelemetryPill")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 4, 14, 4)
        layout.setSpacing(6)

        self.dot_lbl = QLabel("●")
        self.dot_lbl.setObjectName("TelemetryDot")
        self.dot_lbl.setFixedWidth(12)
        layout.addWidget(self.dot_lbl)

        self.text_lbl = QLabel("CPU --% --°C  •  RAM --% --°C  •  GPU --% --°C  •  HDD --% --°C")
        self.text_lbl.setObjectName("TelemetryPillText")
        layout.addWidget(self.text_lbl)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def update_snapshot(self, snapshot) -> None:
        self.text_lbl.setText(snapshot.format_pill_text())
        self.setToolTip(snapshot.format_tooltip())
        self.adjustSize()

    def apply_theme(self, theme_mode: str, accent_key: str = DEFAULT_ACCENT) -> None:
        p = get_palette(theme_mode, accent_key)
        self.dot_lbl.setStyleSheet(
            f"background-color: transparent; color: {p['status_success']}; font-size: 9px;"
        )
        self.text_lbl.setStyleSheet(
            f"background-color: transparent; color: {p['text_secondary']}; "
            "font-size: 12px; font-weight: 600;"
        )


class RangeExportDialog(QDialog):
    """
    Compact dialog for exporting a bounded slice [From Entry # .. To Entry #]
    from a massive (Billion, Trillion, 1.0e+121+) series in seconds,
    with support for saved Export Profiles.
    """

    def __init__(
        self,
        total_entries: int,
        formats: Tuple[str, ...] = ("txt", "csv", "jsonl", "sql", "html"),
        db_manager=None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        from core.sequence_generator import format_scale_label

        self.db_manager = db_manager
        self.total_entries = max(1, int(total_entries))
        self.setWindowTitle("Export Range Slice")
        self.setMinimumWidth(520)
        self.selected_start: int = 1
        self.selected_end: int = min(self.total_entries, 100_000)
        self.selected_format: str = formats[0]
        self.compress_gzip: bool = False
        self.split_max_rows: int = 0
        self.write_sha256: bool = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        info_lbl = QLabel(
            f"Select any range between <b>1</b> and <b>{format_scale_label(self.total_entries)}</b> entries "
            "to stream directly to disk."
        )
        info_lbl.setWordWrap(True)
        layout.addWidget(info_lbl)

        if self.db_manager is not None and hasattr(self.db_manager, "get_export_profiles"):
            prof_row = QHBoxLayout()
            prof_row.setSpacing(6)
            prof_lbl = QLabel("Export Profile:")
            prof_lbl.setObjectName("SectionHeader")
            prof_row.addWidget(prof_lbl)
            self.profile_combo = QComboBox()
            self.profile_combo.addItem("(Custom / Current)", None)
            for p in self.db_manager.get_export_profiles():
                self.profile_combo.addItem(p["name"], p)
            self.profile_combo.currentIndexChanged.connect(self._apply_selected_profile)
            prof_row.addWidget(self.profile_combo, stretch=1)
            save_prof_btn = QPushButton("Save Profile...")
            save_prof_btn.setObjectName("PresetChipBtn")
            save_prof_btn.clicked.connect(self._save_current_profile)
            prof_row.addWidget(save_prof_btn)
            layout.addLayout(prof_row)

        range_row = QHBoxLayout()
        range_row.setSpacing(10)

        from_col = QVBoxLayout()
        from_lbl = QLabel("From Entry #")
        from_lbl.setObjectName("SectionHeader")
        self.from_spin = BigIntSpinBox()
        self.from_spin.setRange(1, self.total_entries)
        self.from_spin.setValue(1)
        from_col.addWidget(from_lbl)
        from_col.addWidget(self.from_spin)
        range_row.addLayout(from_col, stretch=1)

        to_col = QVBoxLayout()
        to_lbl = QLabel("To Entry #")
        to_lbl.setObjectName("SectionHeader")
        self.to_spin = BigIntSpinBox()
        self.to_spin.setRange(1, self.total_entries)
        self.to_spin.setValue(self.selected_end)
        to_col.addWidget(to_lbl)
        to_col.addWidget(self.to_spin)
        range_row.addLayout(to_col, stretch=1)

        layout.addLayout(range_row)

        presets_row = QHBoxLayout()
        presets_row.setSpacing(6)
        for p_lbl, s_fn, e_fn in (
            ("First 10K", lambda: 1, lambda: min(self.total_entries, 10_000)),
            ("First 100K", lambda: 1, lambda: min(self.total_entries, 100_000)),
            ("Latest 10K", lambda: max(1, self.total_entries - 9_999), lambda: self.total_entries),
            ("Latest 100K", lambda: max(1, self.total_entries - 99_999), lambda: self.total_entries),
        ):
            chip = QPushButton(p_lbl)
            chip.setObjectName("PresetChipBtn")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)

            def _apply(_chk=False, sf=s_fn, ef=e_fn):
                self.from_spin.setValue(sf())
                self.to_spin.setValue(ef())

            chip.clicked.connect(_apply)
            presets_row.addWidget(chip)
        presets_row.addStretch()
        layout.addLayout(presets_row)

        fmt_row = QHBoxLayout()
        fmt_row.setSpacing(8)
        fmt_lbl = QLabel("Output Format:")
        fmt_lbl.setObjectName("SectionHeader")
        fmt_row.addWidget(fmt_lbl)
        self.fmt_combo = QComboBox()
        for f_code in formats:
            self.fmt_combo.addItem(f_code.upper(), f_code)
        fmt_row.addWidget(self.fmt_combo)
        self.compress_chk = QCheckBox("Compress (.gz)")
        self.compress_chk.setToolTip("Stream output directly into a compressed .gz file")
        fmt_row.addWidget(self.compress_chk)
        self.sha256_chk = QCheckBox("Write .sha256")
        self.sha256_chk.setToolTip("Write a SHA-256 integrity manifest alongside exported files")
        fmt_row.addWidget(self.sha256_chk)
        fmt_row.addStretch()
        layout.addLayout(fmt_row)

        split_row = QHBoxLayout()
        split_row.setSpacing(8)
        split_lbl = QLabel("Split Max Rows / Part (0 = single):")
        split_lbl.setObjectName("HeaderSubtitle")
        split_row.addWidget(split_lbl)
        self.split_spin = QSpinBox()
        self.split_spin.setRange(0, 50_000_000)
        self.split_spin.setSingleStep(10_000)
        self.split_spin.setValue(0)
        self.split_spin.setFixedWidth(120)
        split_row.addWidget(self.split_spin)
        split_row.addStretch()
        layout.addLayout(split_row)

        self.summary_lbl = QLabel("")
        self.summary_lbl.setObjectName("HeaderSubtitle")
        layout.addWidget(self.summary_lbl)

        self.from_spin.valueChanged.connect(lambda _v: self._refresh_summary())
        self.to_spin.valueChanged.connect(lambda _v: self._refresh_summary())
        self._refresh_summary()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)
        export_btn = QPushButton("Export Range...")
        export_btn.setObjectName("PrimaryButton")
        export_btn.clicked.connect(self._on_accept)
        btn_row.addWidget(export_btn)
        layout.addLayout(btn_row)

    def _refresh_summary(self) -> None:
        from core.sequence_generator import format_scale_label

        k1 = self.from_spin.value()
        k2 = self.to_spin.value()
        if k1 > k2:
            self.summary_lbl.setText("⚠ 'From Entry #' must be <= 'To Entry #'.")
        else:
            cnt = k2 - k1 + 1
            self.summary_lbl.setText(f"Rows to export: {format_scale_label(cnt)}")

    def _on_accept(self) -> None:
        k1 = self.from_spin._commit_from_text()
        k2 = self.to_spin._commit_from_text()
        if k1 > k2:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.warning(self, "Invalid Range", "'From Entry #' cannot exceed 'To Entry #'.")
            return
        self.selected_start = k1
        self.selected_end = k2
        self.selected_format = str(self.fmt_combo.currentData() or "txt")
        self.compress_gzip = bool(self.compress_chk.isChecked())
        self.split_max_rows = int(self.split_spin.value())
        self.write_sha256 = bool(self.sha256_chk.isChecked())
        self.accept()

    def _apply_selected_profile(self, index: int) -> None:
        prof = self.profile_combo.itemData(index)
        if not prof:
            return
        idx_fmt = self.fmt_combo.findData(prof.get("fmt"))
        if idx_fmt >= 0:
            self.fmt_combo.setCurrentIndex(idx_fmt)
        self.compress_chk.setChecked(bool(prof.get("compress_gzip")))
        self.split_spin.setValue(int(prof.get("split_max_rows") or 0))
        self.sha256_chk.setChecked(bool(prof.get("write_sha256")))

    def _save_current_profile(self) -> None:
        from PySide6.QtWidgets import QInputDialog

        if self.db_manager is None:
            return
        name, ok = QInputDialog.getText(self, "Save Export Profile", "Profile name:")
        if not ok or not name.strip():
            return
        self.db_manager.save_export_profile(
            name=name.strip(),
            fmt=str(self.fmt_combo.currentData() or "txt"),
            compress_gzip=bool(self.compress_chk.isChecked()),
            split_max_rows=int(self.split_spin.value()),
            write_sha256=bool(self.sha256_chk.isChecked()),
        )
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        self.profile_combo.addItem("(Custom / Current)", None)
        sel_idx = 0
        for p in self.db_manager.get_export_profiles():
            self.profile_combo.addItem(p["name"], p)
            if p["name"] == name.strip():
                sel_idx = self.profile_combo.count() - 1
        self.profile_combo.setCurrentIndex(sel_idx)
        self.profile_combo.blockSignals(False)


class OffsetCalculatorDialog(QDialog):
    """
    Instant O(1) Offset / N-th Code Lookup Calculator for arbitrary-precision positions
    (e.g., compute exact sequence & expression at entry #1T or #1.0e+121 without generating a batch).
    """

    def __init__(
        self,
        start_value: str,
        template: Optional[str] = None,
        mode: str = "alpha_bijective",
        stride: int = 1,
        mantra: str = "",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("O(1) Offset & Entry #N Calculator")
        self.setMinimumWidth(540)
        self._template = template
        self._mode = mode or "alpha_bijective"
        self._stride = max(1, int(stride or 1))
        self._mantra = mantra or ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        top_row.setSpacing(10)

        s_col = QVBoxLayout()
        s_lbl = QLabel("Starting Value")
        s_lbl.setObjectName("SectionHeader")
        self.start_edit = QLineEdit(start_value or "A1JAVRIP")
        self.start_edit.setObjectName("CodeInput")
        s_col.addWidget(s_lbl)
        s_col.addWidget(self.start_edit)
        top_row.addLayout(s_col, stretch=1)

        i_col = QVBoxLayout()
        i_lbl = QLabel("Target Entry # (Supports 1T, 1Q, 1.0e+121)")
        i_lbl.setObjectName("SectionHeader")
        self.index_spin = BigIntSpinBox()
        self.index_spin.setRange(1, None)
        self.index_spin.setValue(1_000_000_000_000)
        i_col.addWidget(i_lbl)
        i_col.addWidget(self.index_spin)
        top_row.addLayout(i_col, stretch=1)
        layout.addLayout(top_row)

        out_card = QFrame()
        out_card.setObjectName("PreviewCard")
        out_layout = QVBoxLayout(out_card)
        out_layout.setContentsMargins(14, 12, 14, 12)
        out_layout.setSpacing(6)

        self.seq_result_lbl = QLabel("")
        self.seq_result_lbl.setObjectName("PreviewLabel")
        self.seq_result_lbl.setWordWrap(True)
        self.seq_result_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        out_layout.addWidget(self.seq_result_lbl)

        self.expr_result_lbl = QLabel("")
        self.expr_result_lbl.setObjectName("HeaderSubtitle")
        self.expr_result_lbl.setWordWrap(True)
        self.expr_result_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        out_layout.addWidget(self.expr_result_lbl)
        layout.addWidget(out_card)

        self.start_edit.textChanged.connect(lambda _t: self.recompute())
        self.index_spin.valueChanged.connect(lambda _v: self.recompute())
        self.recompute()

        btn_row = QHBoxLayout()
        copy_seq_btn = QPushButton("Copy Sequence")
        copy_seq_btn.clicked.connect(self._copy_sequence)
        btn_row.addWidget(copy_seq_btn)

        copy_expr_btn = QPushButton("Copy Expression")
        copy_expr_btn.clicked.connect(self._copy_expression)
        btn_row.addWidget(copy_expr_btn)

        btn_row.addStretch()
        close_btn = QPushButton("Close")
        close_btn.setObjectName("PrimaryButton")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        self._last_seq = ""
        self._last_expr = ""
        self.recompute()

    def recompute(self) -> None:
        from core.sequence_generator import format_scale_label, lookup_code_at_offset

        try:
            idx = self.index_spin.value()
            seq, src, expr = lookup_code_at_offset(
                self.start_edit.text().strip(),
                idx,
                template=self._template,
                mode=self._mode,
                stride=self._stride,
                mantra=self._mantra,
            )
            self._last_seq = seq
            self._last_expr = expr
            self.seq_result_lbl.setText(f"Entry #{format_scale_label(idx)}  →  Sequence: {seq}")
            self.expr_result_lbl.setText(f"Source: {src}  |  Expression: {expr}")
        except Exception as exc:
            self._last_seq = ""
            self._last_expr = ""
            self.seq_result_lbl.setText(f"Invalid input: {exc}")
            self.expr_result_lbl.setText("")

    def _copy_sequence(self) -> None:
        from PySide6.QtGui import QGuiApplication

        if self._last_seq:
            QGuiApplication.clipboard().setText(self._last_seq)

    def _copy_expression(self) -> None:
        from PySide6.QtGui import QGuiApplication

        if self._last_expr:
            QGuiApplication.clipboard().setText(self._last_expr)


class ReverseLookupDialog(QDialog):
    """
    Instant O(L) Reverse Rank & Distance Solver between any Starting Code and Target Code
    across bijective base-26, padded numeric, and base-36 modes.
    """

    def __init__(
        self,
        start_value: str,
        mode: str = "alpha_bijective",
        stride: int = 1,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        from core.sequence_generator import PROGRESSION_MODES

        self.setWindowTitle("Reverse Distance / Code Rank Solver (Find Δ)")
        self.setMinimumWidth(560)
        self._last_distance_str = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        inputs_row = QHBoxLayout()
        inputs_row.setSpacing(10)

        s_col = QVBoxLayout()
        s_lbl = QLabel("Starting Code")
        s_lbl.setObjectName("SectionHeader")
        self.start_edit = QLineEdit(start_value or "A1JAVRIP")
        self.start_edit.setObjectName("CodeInput")
        s_col.addWidget(s_lbl)
        s_col.addWidget(self.start_edit)
        inputs_row.addLayout(s_col, stretch=1)

        t_col = QVBoxLayout()
        t_lbl = QLabel("Target Code")
        t_lbl.setObjectName("SectionHeader")
        self.target_edit = QLineEdit(start_value or "A1JAVRIP")
        self.target_edit.setObjectName("CodeInput")
        t_col.addWidget(t_lbl)
        t_col.addWidget(self.target_edit)
        inputs_row.addLayout(t_col, stretch=1)
        layout.addLayout(inputs_row)

        opts_row = QHBoxLayout()
        opts_row.setSpacing(10)
        m_lbl = QLabel("Mode:")
        m_lbl.setObjectName("SectionHeader")
        opts_row.addWidget(m_lbl)
        self.mode_combo = QComboBox()
        for m_key, m_label in PROGRESSION_MODES:
            self.mode_combo.addItem(m_label, m_key)
        idx_m = self.mode_combo.findData(mode or "alpha_bijective")
        if idx_m >= 0:
            self.mode_combo.setCurrentIndex(idx_m)
        opts_row.addWidget(self.mode_combo, stretch=1)

        st_lbl = QLabel("Stride:")
        st_lbl.setObjectName("SectionHeader")
        opts_row.addWidget(st_lbl)
        self.stride_spin = QSpinBox()
        self.stride_spin.setRange(1, 1_000_000)
        self.stride_spin.setValue(max(1, int(stride or 1)))
        self.stride_spin.setFixedWidth(96)
        opts_row.addWidget(self.stride_spin)
        layout.addLayout(opts_row)

        out_card = QFrame()
        out_card.setObjectName("PreviewCard")
        out_layout = QVBoxLayout(out_card)
        out_layout.setContentsMargins(14, 12, 14, 12)
        out_layout.setSpacing(6)
        self.delta_lbl = QLabel("")
        self.delta_lbl.setObjectName("PreviewLabel")
        self.delta_lbl.setWordWrap(True)
        self.delta_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        out_layout.addWidget(self.delta_lbl)
        self.detail_lbl = QLabel("")
        self.detail_lbl.setObjectName("HeaderSubtitle")
        self.detail_lbl.setWordWrap(True)
        out_layout.addWidget(self.detail_lbl)
        layout.addWidget(out_card)

        self.start_edit.textChanged.connect(lambda _t: self.recompute())
        self.target_edit.textChanged.connect(lambda _t: self.recompute())
        self.mode_combo.currentIndexChanged.connect(lambda _i: self.recompute())
        self.stride_spin.valueChanged.connect(lambda _v: self.recompute())
        self.recompute()

        btn_row = QHBoxLayout()
        copy_btn = QPushButton("Copy Entry Distance")
        copy_btn.clicked.connect(self._copy_distance)
        btn_row.addWidget(copy_btn)
        btn_row.addStretch()
        close_btn = QPushButton("Close")
        close_btn.setObjectName("PrimaryButton")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def recompute(self) -> None:
        from core.sequence_generator import compute_code_distance, format_scale_label

        try:
            res = compute_code_distance(
                self.start_edit.text().strip(),
                self.target_edit.text().strip(),
                mode=str(self.mode_combo.currentData() or "alpha_bijective"),
                stride=self.stride_spin.value(),
            )
            entry_idx = res["entry_index"]
            raw_delta = res["raw_delta"]
            self._last_distance_str = str(entry_idx)
            aligned = "Exact stride match" if res["exact_on_stride"] else f"Remainder +{res['remainder']} steps"
            self.delta_lbl.setText(f"Exact Offset: Entry #{format_scale_label(entry_idx)} ({entry_idx:,})")
            self.detail_lbl.setText(
                f"Raw steps: {raw_delta:,}  |  Prefix: '{res['prefix']}'  |  {aligned}"
            )
        except Exception as exc:
            self._last_distance_str = ""
            self.delta_lbl.setText(f"Cannot resolve distance: {exc}")
            self.detail_lbl.setText("")

    def _copy_distance(self) -> None:
        from PySide6.QtGui import QGuiApplication

        if self._last_distance_str:
            QGuiApplication.clipboard().setText(self._last_distance_str)


class TelemetryHistoryChart(QWidget):
    """
    Lightweight dual-series CPU% & RAM% rolling area chart for the Compute Hub.
    """

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._cpu_samples: List[int] = []
        self._ram_samples: List[int] = []
        self._palette = get_palette("dark", DEFAULT_ACCENT)
        self.setMinimumHeight(88)
        self.setMaximumHeight(112)

    def apply_theme(self, theme_mode: str, accent_key: str = DEFAULT_ACCENT) -> None:
        self._palette = get_palette(theme_mode, accent_key)
        self.update()

    def push_sample(self, cpu_pct: Optional[int], ram_pct: Optional[int]) -> None:
        self._cpu_samples.append(max(0, min(100, int(cpu_pct or 0))))
        self._ram_samples.append(max(0, min(100, int(ram_pct or 0))))
        if len(self._cpu_samples) > 48:
            self._cpu_samples = self._cpu_samples[-48:]
            self._ram_samples = self._ram_samples[-48:]
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()

        bg = QColor(self._palette["bg_surface_elevated"])
        border = QColor(self._palette["border_subtle"])
        painter.setBrush(bg)
        painter.setPen(QPen(border, 1))
        painter.drawRoundedRect(1, 1, max(10, w - 2), max(10, h - 2), 8, 8)

        painter.setPen(QColor(self._palette["text_secondary"]))
        latest_c = f"{self._cpu_samples[-1]}%" if self._cpu_samples else "--%"
        latest_r = f"{self._ram_samples[-1]}%" if self._ram_samples else "--%"
        painter.drawText(12, 20, f"Live System Load History (CPU {latest_c} · RAM {latest_r})")

        pad_x, top_y, bot_y = 12, 30, h - 10
        chart_w = max(10, w - pad_x * 2)
        chart_h = max(10, bot_y - top_y)

        for series, col_hex in ((self._ram_samples, self._palette["status_success"]), (self._cpu_samples, self._palette["accent_primary"])):
            if len(series) < 2:
                continue
            path = QPainterPath()
            n = len(series)
            for idx, val in enumerate(series):
                x = pad_x + (idx / (n - 1)) * chart_w
                y = bot_y - (val / 100.0) * chart_h
                if idx == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            painter.setPen(QPen(QColor(col_hex), 2))
            painter.drawPath(path)


class CustomTemplatesDialog(QDialog):
    """
    Dialog to save, apply, and manage reusable named custom expression templates
    supporting {CODE}, {INDEX}, {STEP}, and {MANTRA} placeholders.
    """

    def __init__(
        self,
        db_manager,
        current_template: str,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.db_manager = db_manager
        self.selected_template: Optional[str] = None
        self.setWindowTitle("Custom Expression Template Library")
        self.setMinimumWidth(560)
        self.setMinimumHeight(400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        hint = QLabel("Tokens: <code>{CODE}</code> (required), <code>{INDEX}</code>, <code>{STEP}</code>, <code>{MANTRA}</code>")
        hint.setObjectName("HeaderSubtitle")
        layout.addWidget(hint)

        save_row = QHBoxLayout()
        save_row.setSpacing(8)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Template Name (e.g. Archive Tag Formula)")
        save_row.addWidget(self.name_edit, stretch=1)

        self.tmpl_edit = QLineEdit(current_template or "")
        self.tmpl_edit.setObjectName("CodeInput")
        self.tmpl_edit.setPlaceholderText("Formula with {CODE}...")
        save_row.addWidget(self.tmpl_edit, stretch=2)

        save_btn = QPushButton("Save Template")
        save_btn.setObjectName("SuccessButton")
        save_btn.clicked.connect(self._save_item)
        save_row.addWidget(save_btn)
        layout.addLayout(save_row)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(lambda _it: self._apply_selected())
        layout.addWidget(self.list_widget, stretch=1)

        btn_row = QHBoxLayout()
        del_btn = QPushButton("Delete Selected")
        del_btn.setObjectName("DangerButton")
        del_btn.clicked.connect(self._delete_selected)
        btn_row.addWidget(del_btn)
        btn_row.addStretch()
        apply_btn = QPushButton("Apply Selected")
        apply_btn.setObjectName("PrimaryButton")
        apply_btn.clicked.connect(self._apply_selected)
        btn_row.addWidget(apply_btn)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.reject)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        self._reload_list()

    def _reload_list(self) -> None:
        self.list_widget.clear()
        for row in self.db_manager.get_custom_templates():
            it = QListWidgetItem(f"{row['name']}   —   {row['template']}")
            it.setData(Qt.ItemDataRole.UserRole, row)
            self.list_widget.addItem(it)

    def _save_item(self) -> None:
        from PySide6.QtWidgets import QMessageBox

        try:
            self.db_manager.save_custom_template(self.name_edit.text(), self.tmpl_edit.text())
            self.name_edit.clear()
            self._reload_list()
        except Exception as exc:
            QMessageBox.warning(self, "Invalid Template", str(exc))

    def _delete_selected(self) -> None:
        cur = self.list_widget.currentItem()
        if not cur:
            return
        row = cur.data(Qt.ItemDataRole.UserRole) or {}
        if row.get("name"):
            self.db_manager.delete_custom_template(row["name"])
            self._reload_list()

    def _apply_selected(self) -> None:
        cur = self.list_widget.currentItem()
        if not cur:
            return
        row = cur.data(Qt.ItemDataRole.UserRole) or {}
        if row.get("template"):
            self.selected_template = row["template"]
            self.accept()
