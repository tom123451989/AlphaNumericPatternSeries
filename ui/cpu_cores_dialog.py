"""
CPU Cores & Threads Configuration Dialog for AlphaNumeric Pattern Series Generator.

Allows users to configure how many CPU cores/threads to dedicate for parallel
sequence generation, with real-time hardware detection, quick presets, and
persistent SQLite setting storage.
"""

import os
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
)

from database.database_manager import DatabaseManager
from ui.styles import apply_windows_titlebar_theme, detect_active_theme_mode


class CpuCoresDialog(QDialog):
    """
    Dialog for configuring CPU core count for parallel sequence generation.
    """

    def __init__(self, db_manager: DatabaseManager, current_cores: int = 1, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.max_cores = os.cpu_count() or 1
        self.current_cores = max(1, min(current_cores, self.max_cores))
        self.selected_cores = self.current_cores

        self.setWindowTitle("CPU Core & Thread Configuration")
        self.resize(520, 380)
        self.setMinimumWidth(460)
        self._init_ui()

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_titlebar_theme(self, detect_active_theme_mode(self))

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        # 1. Header Card
        header_card = QFrame()
        header_card.setObjectName("CardFrame")
        header_layout = QVBoxLayout(header_card)
        header_layout.setContentsMargins(16, 14, 16, 14)
        header_layout.setSpacing(4)

        title_lbl = QLabel("CPU Cores & Hardware Allocation")
        title_lbl.setObjectName("HeaderTitle")
        subtitle_lbl = QLabel(
            "Dedicate CPU cores to parallelize sequence generation. "
            "Higher core counts accelerate generation for large series up to 10,000,000 entries."
        )
        subtitle_lbl.setObjectName("HeaderSubtitle")
        subtitle_lbl.setWordWrap(True)

        header_layout.addWidget(title_lbl)
        header_layout.addWidget(subtitle_lbl)
        layout.addWidget(header_card)

        # 2. Hardware Info Card
        hw_card = QFrame()
        hw_card.setObjectName("CardFrame")
        hw_layout = QVBoxLayout(hw_card)
        hw_layout.setContentsMargins(16, 14, 16, 14)
        hw_layout.setSpacing(12)

        hw_info_row = QHBoxLayout()
        hw_badge = QLabel("DETECTED HARDWARE")
        hw_badge.setObjectName("BadgeLabel")
        hw_info_row.addWidget(hw_badge)

        hw_cores_lbl = QLabel(f"<b>{self.max_cores} Logical Cores / Threads Available</b>")
        hw_info_row.addWidget(hw_cores_lbl)
        hw_info_row.addStretch()
        hw_layout.addLayout(hw_info_row)

        # Slider and SpinBox Controls
        controls_row = QHBoxLayout()
        controls_row.setSpacing(12)

        lbl = QLabel("Active Cores:")
        lbl.setStyleSheet("font-weight: 600; font-size: 13px;")
        controls_row.addWidget(lbl)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(1, self.max_cores)
        self.slider.setValue(self.selected_cores)
        self.slider.setTickInterval(1)
        self.slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        controls_row.addWidget(self.slider, stretch=1)

        self.spin_box = QSpinBox()
        self.spin_box.setRange(1, self.max_cores)
        self.spin_box.setValue(self.selected_cores)
        self.spin_box.setFixedWidth(75)
        controls_row.addWidget(self.spin_box)

        # Sync slider and spinbox
        self.slider.valueChanged.connect(self._on_slider_changed)
        self.spin_box.valueChanged.connect(self._on_spin_changed)
        hw_layout.addLayout(controls_row)

        # Explanation label
        self.info_lbl = QLabel()
        self.info_lbl.setWordWrap(True)
        self.info_lbl.setStyleSheet("color: #475569; font-size: 12px;")
        hw_layout.addWidget(self.info_lbl)
        self._update_info_text()

        # Quick Preset Buttons
        presets_row = QHBoxLayout()
        presets_row.setSpacing(8)

        p1_btn = QPushButton("1 Core (Single)")
        p1_btn.clicked.connect(lambda: self._set_cores(1))
        presets_row.addWidget(p1_btn)

        half_cores = max(1, self.max_cores // 2)
        if half_cores > 1 and half_cores < self.max_cores:
            pHalf_btn = QPushButton(f"Half Cores ({half_cores})")
            pHalf_btn.clicked.connect(lambda: self._set_cores(half_cores))
            presets_row.addWidget(pHalf_btn)

        pMax_btn = QPushButton(f"Max Cores ({self.max_cores}) ⚡")
        pMax_btn.setObjectName("PrimaryButton")
        pMax_btn.clicked.connect(lambda: self._set_cores(self.max_cores))
        presets_row.addWidget(pMax_btn)

        presets_row.addStretch()
        hw_layout.addLayout(presets_row)
        layout.addWidget(hw_card)

        # 3. Action Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setMinimumWidth(90)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        apply_btn = QPushButton("Apply & Save")
        apply_btn.setObjectName("PrimaryButton")
        apply_btn.setMinimumWidth(110)
        apply_btn.clicked.connect(self._apply)
        btn_row.addWidget(apply_btn)

        layout.addLayout(btn_row)

    def _on_slider_changed(self, val: int):
        self.spin_box.blockSignals(True)
        self.spin_box.setValue(val)
        self.spin_box.blockSignals(False)
        self.selected_cores = val
        self._update_info_text()

    def _on_spin_changed(self, val: int):
        self.slider.blockSignals(True)
        self.slider.setValue(val)
        self.slider.blockSignals(False)
        self.selected_cores = val
        self._update_info_text()

    def _set_cores(self, cores: int):
        cores = max(1, min(cores, self.max_cores))
        self.slider.setValue(cores)

    def _update_info_text(self):
        c = self.selected_cores
        if c == 1:
            desc = "• <b>1 Core:</b> Standard sequential generation on a single worker thread."
        elif c == self.max_cores:
            desc = (
                f"• <b>{c} Cores (Maximum):</b> Work is partitioned into parallel slices across all {c} "
                "logical cores, bypassing the Python GIL for maximum generation throughput."
            )
        else:
            desc = (
                f"• <b>{c} Cores:</b> Work is partitioned into parallel slices across {c} worker processes, "
                f"leaving {self.max_cores - c} core(s) available for other system tasks."
            )
        self.info_lbl.setText(desc)

    def _apply(self):
        # Save to database persistent settings
        self.db_manager.set_setting("cpu_cores", str(self.selected_cores))
        self.accept()
