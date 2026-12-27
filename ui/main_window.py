"""
Main Window for AlphaNumeric Pattern Series Generator.

Windows 11 Precision Studio desktop shell featuring:
- Dark mode primary palette with one-click Light mode toggle & Windows System sync
- Smoothly collapsible left Navigation Rail (Generator, Database, Notes, Compute, About)
- Fixed 56px Top Header Bar with breadcrumb telemetry, theme switcher, sound toggle & About
- Modular 1px-bordered, 8px-rounded content cards on a strict 8px spacing grid
- Asynchronous QThread background workers so heavy generation, DB I/O, and exports never freeze UI
"""

import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QModelIndex, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QFont, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QStatusBar,
    QSystemTrayIcon,
    QTabBar,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from core.expression_formatter import (
    DEFAULT_EXPRESSION_TEMPLATE,
    EXPRESSION_PRESETS,
    format_expression,
    validate_expression_template,
)
from core.sequence_generator import (
    MAX_ENTRIES_LIMIT,
    PROGRESSION_MODES,
    format_scale_label,
    lookup_code_at_offset,
    parse_large_count,
    split_code_for_mode,
    split_start_code,
)
from core.system_power import build_shutdown_command, execute_system_shutdown, format_countdown
from core.version import APP_DEVELOPER, APP_NAME, APP_VERSION, RELEASES_API_URL, get_platform_arch_label
from database.database_manager import DatabaseManager
from ui.about_dialog import AboutDialog, DocumentationDialog, ReleaseUpdateWidget, resolve_asset_file
from ui.batch_detail_window import BatchDetailWindow
from ui.cloud_sync_dialog import CloudSyncDialog
from ui.cpu_cores_dialog import CpuCoresDialog
from ui.database_window import DatabaseWindow
from ui.db_chunks_dialog import DbChunksDialog, _fmt_size
from ui.fluent_widgets import (
    BigIntSpinBox,
    CommandPaletteOverlay,
    CustomTemplatesDialog,
    HardwareTelemetryPill,
    ModularCard,
    NavigationRail,
    OffsetCalculatorDialog,
    RangeExportDialog,
    ReverseLookupDialog,
    TelemetryHistoryChart,
    TelemetryTile,
    ThroughputSparkline,
    ToastManager,
    TopHeaderBar,
)
from ui.icons import render_svg_icon
from ui.import_dialog import ImportDatabaseDialog
from ui.notes_window import NotesWindow
from ui.styles import (
    ACCENT_PRESETS,
    DEFAULT_ACCENT,
    apply_windows_titlebar_theme,
    get_palette,
    get_stylesheet,
    resolve_accent_key,
)
from ui.table_models import BatchSummaryTableModel, SequenceCellDelegate, SpreadsheetTableModel
from ui.workers import (
    BenchmarkWorker,
    ChainAuditWorker,
    CloudBackupWorker,
    DatabaseSaveWorker,
    DatabaseStatsWorker,
    GenerationWorker,
    HardwareMonitorWorker,
    ReleaseCheckWorker,
    SeriesExportWorker,
    StartupHydrationWorker,
)


class MainWindow(QMainWindow):
    """
    Modern Windows 11 desktop application shell with collapsible navigation rail,
    modular content cards, and background-isolated worker execution.
    """

    def __init__(self, db_manager: Optional[DatabaseManager] = None, async_hydration: bool = False):
        super().__init__()
        self.db_manager = db_manager or DatabaseManager()
        self._async_hydration = async_hydration

        self.setWindowTitle("AlphaNumeric Pattern Series Generator")
        self.resize(1380, 920)
        self.setMinimumSize(1020, 760)

        # State tracking (Dark mode primary by default per DESIGN.md)
        saved_theme = self.db_manager.get_setting("theme_mode", default="dark")
        self.current_theme: str = saved_theme if saved_theme in ("dark", "light", "system") else "dark"
        saved_accent = self.db_manager.get_setting("accent_color", default=DEFAULT_ACCENT)
        self.current_accent: str = resolve_accent_key(saved_accent)
        self.compact_density: bool = (
            self.db_manager.get_setting("table_density", default="comfortable") == "compact"
        )
        self._pending_source_start: Optional[str] = None
        self.current_batch_saved_id: Optional[int] = None
        self.generation_worker: Optional[GenerationWorker] = None
        self.save_worker: Optional[DatabaseSaveWorker] = None
        self.export_worker: Optional[SeriesExportWorker] = None
        self.db_stats_worker: Optional[DatabaseStatsWorker] = None
        self.release_worker: Optional[ReleaseCheckWorker] = None
        self.cloud_backup_worker: Optional[CloudBackupWorker] = None
        self.hydration_worker: Optional[StartupHydrationWorker] = None
        self.hw_worker: Optional[HardwareMonitorWorker] = None
        self.bench_worker: Optional[BenchmarkWorker] = None
        self.audit_worker: Optional[ChainAuditWorker] = None
        self.tray_icon: Optional[QSystemTrayIcon] = None
        self.notes_window: Optional[NotesWindow] = None
        self._gen_started_at: float = 0.0
        self._last_cloud_mirror_time: float = 0.0
        self._tab_states: List[Dict[str, Any]] = []
        self._active_tab_idx: int = 0
        self.current_progression_mode: str = self.db_manager.get_setting(
            "progression_mode", default="alpha_bijective"
        ) or "alpha_bijective"
        try:
            self.current_stride: int = max(1, int(self.db_manager.get_setting("progression_stride", default="1")))
        except ValueError:
            self.current_stride = 1

        # Embedded database browser state
        self._db_page_size: int = 25
        self._db_current_page: int = 0
        self._db_total_batches: int = 0
        self._db_total_pages: int = 1
        self._db_selected_path: Optional[str] = None
        self._db_search_timer = QTimer(self)
        self._db_search_timer.setSingleShot(True)
        self._db_search_timer.setInterval(250)
        self._db_search_timer.timeout.connect(self._on_embedded_db_filter_changed)

        # Multi-core hardware allocation
        self.max_system_cores: int = os.cpu_count() or 1
        saved_cores_str = self.db_manager.get_setting("cpu_cores", default=str(self.max_system_cores))
        try:
            self.cpu_cores: int = max(1, min(int(saved_cores_str), self.max_system_cores))
        except ValueError:
            self.cpu_cores = self.max_system_cores

        # Auto continuous loop engine
        self.is_auto_running: bool = False
        self.auto_cycles_completed: int = 0
        saved_max_cycles = self.db_manager.get_setting("auto_max_cycles", default="0")
        try:
            self.auto_max_cycles: int = max(0, int(saved_max_cycles))
        except ValueError:
            self.auto_max_cycles = 0

        # Active expression template
        saved_tmpl = self.db_manager.get_setting(
            "expression_template", default=DEFAULT_EXPRESSION_TEMPLATE
        )
        self.current_expression_template: str = saved_tmpl or DEFAULT_EXPRESSION_TEMPLATE

        # Completion sound preference & anti-spam cooldown for Auto Mode
        self.sound_enabled: bool = (
            self.db_manager.get_setting("save_sound_enabled", default="1") != "0"
        )
        self._last_sound_time: float = 0.0

        # Timed Save & Safe OS Shutdown state
        saved_shutdown_hrs = self.db_manager.get_setting("shutdown_hours", default="1.0")
        try:
            self.shutdown_hours: float = max(0.01, min(168.0, float(saved_shutdown_hrs)))
        except ValueError:
            self.shutdown_hours = 1.0
        self._shutdown_timer_active: bool = False
        self._shutdown_seconds_left: int = 0
        self._shutdown_sequence_active: bool = False
        self._shutdown_executor = execute_system_shutdown
        self._shutdown_tick_timer = QTimer(self)
        self._shutdown_tick_timer.setInterval(1000)
        self._shutdown_tick_timer.timeout.connect(self._on_shutdown_tick)
        self._shutdown_grace_timer = QTimer(self)
        self._shutdown_grace_timer.setSingleShot(True)
        self._shutdown_grace_timer.timeout.connect(self._finalize_system_shutdown)

        self.table_model = SpreadsheetTableModel(self)
        if self.current_expression_template != DEFAULT_EXPRESSION_TEMPLATE:
            self.table_model.set_template(self.current_expression_template)
        self._embedded_db_model = BatchSummaryTableModel(self)

        self._init_ui()
        self.toast_manager = ToastManager(self)
        self._init_tray_icon()
        self._restore_workspace_session()
        self._sync_theme_controls(self.current_theme, self.current_accent)
        self._set_theme(self.current_theme, persist=False)
        self._update_preview()
        self._refresh_mantra_history()
        self._start_hardware_monitor()

        if self._async_hydration:
            self._start_async_hydration()
        else:
            self._load_existing_database_state()
            self._load_embedded_notes()
            self._check_startup_checkpoint(self.db_manager.get_auto_checkpoint())

        # Keyboard shortcuts
        QShortcut(QKeySequence("Ctrl+C"), self, self._on_copy_shortcut)
        QShortcut(QKeySequence("Ctrl+G"), self, self.generate_series)
        QShortcut(QKeySequence("Ctrl+S"), self, self.save_to_database)
        QShortcut(QKeySequence("Ctrl+J"), self, self.open_offset_calculator)
        QShortcut(QKeySequence("Ctrl+D"), self, self.open_reverse_lookup)
        QShortcut(QKeySequence("Return"), self, self._on_return_pressed)
        QShortcut(QKeySequence("Ctrl+B"), self, self.nav_rail.toggle_collapsed)
        QShortcut(QKeySequence("Ctrl+K"), self, self.open_command_palette)

    # ------------------------------------------------------------------
    # Shell Construction
    # ------------------------------------------------------------------

    def _init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Fixed 56px Top Header Bar
        self.header_bar = TopHeaderBar(self)
        self.theme_combo = self.header_bar.theme_combo
        self.accent_combo = self.header_bar.accent_combo
        self.theme_toggle_btn = self.header_bar.theme_toggle_btn
        self.cmd_palette_btn = self.header_bar.cmd_palette_btn
        self.tray_btn = self.header_bar.tray_btn
        self.sound_btn = self.header_bar.sound_btn
        self.about_btn = self.header_bar.about_btn

        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        self.accent_combo.currentIndexChanged.connect(self._on_accent_changed)
        self.theme_toggle_btn.clicked.connect(self.toggle_dark_light_theme)
        self.cmd_palette_btn.clicked.connect(self.open_command_palette)
        self.tray_btn.clicked.connect(self.minimize_to_tray)
        self.sound_btn.clicked.connect(self.toggle_sound)
        self.about_btn.clicked.connect(self.open_about_dialog)
        self._update_sound_btn_text()

        root_layout.addWidget(self.header_bar)

        # 1b. Live Hardware Telemetry Capsule Strip (CPU, RAM, GPU, Disk)
        self.hw_telemetry_strip = QFrame(self)
        self.hw_telemetry_strip.setObjectName("HardwareTelemetryStrip")
        self.hw_telemetry_strip.setFixedHeight(36)
        hw_strip_layout = QHBoxLayout(self.hw_telemetry_strip)
        hw_strip_layout.setContentsMargins(16, 4, 16, 4)
        hw_strip_layout.setSpacing(8)
        hw_strip_layout.addStretch()
        self.hw_telemetry_pill = HardwareTelemetryPill(self.hw_telemetry_strip)
        hw_strip_layout.addWidget(self.hw_telemetry_pill)
        hw_strip_layout.addStretch()
        show_hw = self.db_manager.get_setting("show_hw_telemetry", default="1") != "0"
        self.hw_telemetry_strip.setVisible(show_hw)
        root_layout.addWidget(self.hw_telemetry_strip)

        # 2. Body Area: Collapsible Left Navigation Rail + Multi-Page Workspace
        body_row = QHBoxLayout()
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(0)

        self.nav_rail = NavigationRail(self)
        self.nav_rail.add_nav_item("generator", "Generator", "generator")
        self.nav_rail.add_nav_item("database", "Database", "database")
        self.nav_rail.add_nav_item("notes", "Notes", "notes")
        self.nav_rail.add_nav_item("performance", "Compute", "cpu")
        self.nav_rail.add_nav_item("about", "About & Docs", "info", bottom=True)
        self.nav_rail.page_selected.connect(self._on_nav_page_selected)
        body_row.addWidget(self.nav_rail)

        self.workspace_stack = QStackedWidget()
        self.workspace_stack.addWidget(self._build_generator_page())     # 0
        self.workspace_stack.addWidget(self._build_database_page())      # 1
        self.workspace_stack.addWidget(self._build_notes_page())         # 2
        self.workspace_stack.addWidget(self._build_performance_page())   # 3
        self.workspace_stack.addWidget(self._build_about_page())         # 4
        body_row.addWidget(self.workspace_stack, stretch=1)

        root_layout.addLayout(body_row, stretch=1)

        self.nav_rail.select_item("generator")

        # 3. Telemetry Status Bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

        self.status_count = QLabel("Entries: 0")
        self.status_start = QLabel("Start: None")
        self.status_last = QLabel("Last: None")
        self.status_saved = QLabel("Save Status: Not saved")
        self.status_db_path = QLabel(f"DB: {self.db_manager.db_path}")

        self.status_bar.addWidget(self.status_count, 1)
        self.status_bar.addWidget(self.status_start, 1)
        self.status_bar.addWidget(self.status_last, 1)
        self.status_bar.addWidget(self.status_saved, 1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setFixedWidth(180)
        self.status_bar.addPermanentWidget(self.progress_bar)

        self.cancel_worker_btn = QPushButton("Cancel")
        self.cancel_worker_btn.setObjectName("DangerButton")
        self.cancel_worker_btn.setFixedHeight(22)
        self.cancel_worker_btn.setVisible(False)
        self.cancel_worker_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_worker_btn.clicked.connect(self.cancel_active_task)
        self.status_bar.addPermanentWidget(self.cancel_worker_btn)

        self.status_bar.addPermanentWidget(self.status_db_path)

    # ------------------------------------------------------------------
    # Page Builders (Modular Cards on 8px Grid)
    # ------------------------------------------------------------------

    def _build_generator_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        page = QWidget()
        page.setObjectName("WorkspaceScrollContent")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 10, 20, 12)
        layout.setSpacing(10)

        # Multi-Tab Workspace Strip (independent inputs sharing SQLite DB)
        tabs_row = QHBoxLayout()
        tabs_row.setSpacing(8)
        self.workspace_tab_bar = QTabBar()
        self.workspace_tab_bar.setTabsClosable(True)
        self.workspace_tab_bar.setExpanding(False)
        self.workspace_tab_bar.addTab("Workspace 1")
        self.workspace_tab_bar.currentChanged.connect(self._on_workspace_tab_changed)
        self.workspace_tab_bar.tabCloseRequested.connect(self._close_workspace_tab)
        self.workspace_tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.workspace_tab_bar.customContextMenuRequested.connect(self._on_workspace_tab_context_menu)
        tabs_row.addWidget(self.workspace_tab_bar)

        self.add_tab_btn = QPushButton("+ New Tab")
        self.add_tab_btn.setObjectName("PresetChipBtn")
        self.add_tab_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_tab_btn.setToolTip("Open an independent parallel Workspace tab")
        self.add_tab_btn.clicked.connect(lambda: self.add_workspace_tab())
        tabs_row.addWidget(self.add_tab_btn)
        tabs_row.addStretch()
        layout.addLayout(tabs_row)

        # Crash-Safe Auto-Chain Recovery Banner (visible only when an interrupted checkpoint exists)
        self.checkpoint_banner = QFrame()
        self.checkpoint_banner.setObjectName("PreviewCard")
        self.checkpoint_banner.setVisible(False)
        ckpt_row = QHBoxLayout(self.checkpoint_banner)
        ckpt_row.setContentsMargins(14, 8, 14, 8)
        ckpt_row.setSpacing(10)
        self.checkpoint_lbl = QLabel("")
        self.checkpoint_lbl.setWordWrap(True)
        ckpt_row.addWidget(self.checkpoint_lbl, stretch=1)
        self.resume_ckpt_btn = QPushButton("Resume Chain")
        self.resume_ckpt_btn.setObjectName("SuccessButton")
        self.resume_ckpt_btn.clicked.connect(self._resume_from_checkpoint)
        ckpt_row.addWidget(self.resume_ckpt_btn)
        self.dismiss_ckpt_btn = QPushButton("Dismiss")
        self.dismiss_ckpt_btn.clicked.connect(self._dismiss_checkpoint)
        ckpt_row.addWidget(self.dismiss_ckpt_btn)
        layout.addWidget(self.checkpoint_banner)

        # Top Bento Row: Parameters Card (left) + Live Formula & Telemetry Card (right)
        top_bento = QHBoxLayout()
        top_bento.setSpacing(16)

        # --- Left Card: Sequence Inputs & Execution ---
        input_card = ModularCard("Sequence Parameters", "Configure", padding=14, spacing=8)
        input_card.setMinimumHeight(340)

        # Mantra / Document Text Row
        mantra_row = QHBoxLayout()
        mantra_row.setSpacing(8)

        mantra_col = QVBoxLayout()
        mantra_col.setSpacing(4)
        mantra_lbl = QLabel("Mantra or Doc Text")
        mantra_lbl.setObjectName("SectionHeader")
        self.mantra_input = QLineEdit()
        self.mantra_input.setMinimumHeight(34)
        self.mantra_input.setPlaceholderText("Enter alphanumeric mantra or document text (auto-saved)...")
        saved_mantra = self.db_manager.get_setting("mantra_text", default="")
        self.mantra_input.setText(saved_mantra)
        self.mantra_input.textChanged.connect(self._on_mantra_text_changed)
        mantra_col.addWidget(mantra_lbl)
        mantra_col.addWidget(self.mantra_input)
        mantra_row.addLayout(mantra_col, stretch=3)

        mantra_action_col = QVBoxLayout()
        mantra_action_col.setSpacing(4)
        mantra_action_lbl = QLabel("Persistence & Quick Pick")
        mantra_action_lbl.setObjectName("SectionHeader")

        mantra_btns_row = QHBoxLayout()
        mantra_btns_row.setSpacing(6)
        self.save_mantra_btn = QPushButton("Save Mantra")
        self.save_mantra_btn.setMinimumHeight(34)
        self.save_mantra_btn.clicked.connect(self._manual_save_mantra)
        mantra_btns_row.addWidget(self.save_mantra_btn)

        self.mantra_preset_combo = QComboBox()
        self.mantra_preset_combo.setMinimumHeight(34)
        self.mantra_preset_combo.setMinimumWidth(125)
        self.mantra_preset_combo.setToolTip("Reuse previously saved Mantra / Doc Text from database")
        self.mantra_preset_combo.currentIndexChanged.connect(self._on_mantra_preset_selected)
        mantra_btns_row.addWidget(self.mantra_preset_combo)

        self.mantra_status_lbl = QLabel("Auto-saved to DB")
        self.mantra_status_lbl.setObjectName("HeaderSubtitle")
        self.mantra_status_lbl.setVisible(False)
        mantra_action_col.addWidget(mantra_action_lbl)
        mantra_action_col.addLayout(mantra_btns_row)
        mantra_row.addLayout(mantra_action_col, stretch=2)

        input_card.body_layout.addLayout(mantra_row)

        # Starting Value + Entry Count Row
        params_row = QHBoxLayout()
        params_row.setSpacing(12)

        start_col = QVBoxLayout()
        start_col.setSpacing(4)
        start_lbl = QLabel("Starting Value")
        start_lbl.setObjectName("SectionHeader")
        self.start_input = QLineEdit()
        self.start_input.setMinimumHeight(34)
        self.start_input.setObjectName("CodeInput")
        self.start_input.setText("A1JAVRIP")
        self.start_input.setPlaceholderText("Enter starting code (e.g. A1JAVRIP, A1A, ABC123XYZ)")
        self.start_input.setToolTip("Examples: A1JAVRIP, A1A, A1Z, ABC123XYZ, SER0001")
        self.start_input.textChanged.connect(self._on_start_value_changed)
        start_col.addWidget(start_lbl)
        start_col.addWidget(self.start_input)
        start_col.addStretch()
        params_row.addLayout(start_col, stretch=3)

        count_col = QVBoxLayout()
        count_col.setSpacing(4)
        count_hdr = QHBoxLayout()
        count_hdr.setSpacing(8)
        count_lbl = QLabel("Number of Entries (Unlimited)")
        count_lbl.setObjectName("SectionHeader")
        self.count_scale_lbl = QLabel("1,000")
        self.count_scale_lbl.setObjectName("HeaderSubtitle")
        count_hdr.addWidget(count_lbl)
        count_hdr.addStretch()
        count_hdr.addWidget(self.count_scale_lbl)

        self.count_input = BigIntSpinBox()
        self.count_input.setMinimumHeight(34)
        self.count_input.setRange(1, None)
        initial_count = 1000
        saved_count_raw = self.db_manager.get_setting("last_entries_count", default="")
        saved_count_disp = self.db_manager.get_setting("last_entries_display", default="")
        if saved_count_raw:
            try:
                parsed_saved = parse_large_count(saved_count_raw)
                if parsed_saved >= 1:
                    initial_count = parsed_saved
            except Exception:
                pass
        self.count_input.setDisplayText(initial_count, saved_count_disp)
        self.count_scale_lbl.setText(format_scale_label(initial_count))
        self.count_input.setSingleStep(100)
        self.count_input.valueChanged.connect(self._on_count_input_changed)
        self.count_input.line_edit.editingFinished.connect(self._persist_count_input)

        count_bottom = QHBoxLayout()
        count_bottom.setSpacing(4)
        for label_txt, val in (
            ("1K", 1_000),
            ("100K", 100_000),
            ("1M", 1_000_000),
            ("1B", 1_000_000_000),
            ("1T", 1_000_000_000_000),
            ("100T", 100_000_000_000_000),
            ("1Q", 1_000_000_000_000_000),
        ):
            chip = QPushButton(label_txt)
            chip.setObjectName("PresetChipBtn")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setToolTip(f"Set count to {val:,} ({format_scale_label(val)})")
            chip.clicked.connect(lambda _chk=False, v=val: self.count_input.setValue(v))
            count_bottom.addWidget(chip)
        count_bottom.addStretch()

        count_col.addLayout(count_hdr)
        count_col.addWidget(self.count_input)
        count_col.addLayout(count_bottom)
        params_row.addLayout(count_col, stretch=2)

        input_card.body_layout.addLayout(params_row)

        # Expression Pattern Selector + Template Library Row
        tmpl_row = QHBoxLayout()
        tmpl_row.setSpacing(8)
        tmpl_lbl = QLabel("Expression Pattern:")
        tmpl_lbl.setObjectName("SectionHeader")
        tmpl_row.addWidget(tmpl_lbl)

        self.template_combo = QComboBox()
        matched_preset = False
        for preset_name, preset_fmt in EXPRESSION_PRESETS:
            self.template_combo.addItem(preset_name, preset_fmt)
            if self.current_expression_template == preset_fmt:
                matched_preset = True
        self.template_combo.addItem("Custom Template...", "__custom__")
        if matched_preset:
            idx = next(
                i for i, (_, p) in enumerate(EXPRESSION_PRESETS) if p == self.current_expression_template
            )
            self.template_combo.setCurrentIndex(idx)
        else:
            self.template_combo.setCurrentIndex(self.template_combo.count() - 1)
        self.template_combo.currentIndexChanged.connect(self._on_template_preset_changed)
        tmpl_row.addWidget(self.template_combo, stretch=1)

        self.template_input = QLineEdit()
        self.template_input.setObjectName("CodeInput")
        self.template_input.setText(self.current_expression_template)
        self.template_input.setPlaceholderText("Custom template containing {CODE} placeholder...")
        self.template_input.setReadOnly(matched_preset)
        self.template_input.textChanged.connect(self._on_custom_template_edited)
        tmpl_row.addWidget(self.template_input, stretch=2)

        self.template_lib_btn = QPushButton("Library...")
        self.template_lib_btn.setMinimumHeight(34)
        self.template_lib_btn.setToolTip("Save or apply reusable custom expression templates ({CODE}, {INDEX}, {STEP}, {MANTRA})")
        self.template_lib_btn.clicked.connect(self.open_templates_library)
        tmpl_row.addWidget(self.template_lib_btn)

        input_card.body_layout.addLayout(tmpl_row)

        # Progression Mode & Step Stride Row (v5.0 Multi-Mode O(1) Engine)
        mode_row = QHBoxLayout()
        mode_row.setSpacing(8)
        mode_lbl = QLabel("Progression:")
        mode_lbl.setObjectName("SectionHeader")
        mode_row.addWidget(mode_lbl)

        self.mode_combo = QComboBox()
        for m_key, m_label in PROGRESSION_MODES:
            self.mode_combo.addItem(m_label, m_key)
        idx_m = self.mode_combo.findData(self.current_progression_mode)
        if idx_m >= 0:
            self.mode_combo.setCurrentIndex(idx_m)
        self.mode_combo.currentIndexChanged.connect(self._on_progression_mode_changed)
        mode_row.addWidget(self.mode_combo, stretch=1)

        stride_lbl = QLabel("Stride:")
        stride_lbl.setObjectName("SectionHeader")
        mode_row.addWidget(stride_lbl)
        self.stride_spin = QSpinBox()
        self.stride_spin.setRange(1, 1_000_000)
        self.stride_spin.setValue(self.current_stride)
        self.stride_spin.setFixedWidth(92)
        self.stride_spin.setToolTip("Step multiplier per generated entry (default: 1)")
        self.stride_spin.valueChanged.connect(self._on_stride_changed)
        mode_row.addWidget(self.stride_spin)
        input_card.body_layout.addLayout(mode_row)

        # Focused Primary Action Strip (2 clean rows so zero labels ever truncate)
        primary_actions = QHBoxLayout()
        primary_actions.setSpacing(8)

        self.generate_btn = QPushButton("Generate Series")
        self.generate_btn.setObjectName("PrimaryButton")
        self.generate_btn.setMinimumHeight(36)
        self.generate_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.generate_btn.clicked.connect(self.generate_series)
        primary_actions.addWidget(self.generate_btn)

        self.save_btn = QPushButton("Save Generated Entries to Database")
        self.save_btn.setObjectName("SuccessButton")
        self.save_btn.setMinimumHeight(36)
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self.save_to_database)
        primary_actions.addWidget(self.save_btn)
        primary_actions.addStretch()
        input_card.body_layout.addLayout(primary_actions)

        secondary_actions = QHBoxLayout()
        secondary_actions.setSpacing(8)

        self.autofill_start_btn = QPushButton("Use Latest Sequence as Start")
        self.autofill_start_btn.setMinimumHeight(34)
        self.autofill_start_btn.setToolTip(
            "Auto-fill Starting Value with the latest sequence entry from the current series or database"
        )
        self.autofill_start_btn.clicked.connect(self.autofill_start_with_latest_sequence)
        secondary_actions.addWidget(self.autofill_start_btn)

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setMinimumHeight(34)
        self.clear_btn.clicked.connect(self.clear_all)
        secondary_actions.addWidget(self.clear_btn)

        self.auto_btn = QPushButton("▶ Auto")
        self.auto_btn.setMinimumHeight(34)
        self.auto_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.auto_btn.setToolTip(
            "Automatically chain in a continuous loop:\n"
            "1. Use Latest Sequence as Start\n"
            "2. Generate Series\n"
            "3. Save Generated Entries to Database\n\n"
            "Click to start. Click again anytime to stop."
        )
        self.auto_btn.clicked.connect(self.toggle_auto)
        secondary_actions.addWidget(self.auto_btn)

        secondary_actions.addStretch()
        input_card.body_layout.addLayout(secondary_actions)

        # Dedicated Timed Auto-Save & Safe Shutdown Row (zero button truncation)
        power_row = QHBoxLayout()
        power_row.setSpacing(8)
        power_lbl = QLabel("Shutdown After:")
        power_lbl.setObjectName("SectionHeader")
        power_row.addWidget(power_lbl)

        self.shutdown_hours_spin = QDoubleSpinBox()
        self.shutdown_hours_spin.setRange(0.01, 168.0)
        self.shutdown_hours_spin.setDecimals(2)
        self.shutdown_hours_spin.setSingleStep(0.5)
        self.shutdown_hours_spin.setSuffix(" h")
        self.shutdown_hours_spin.setValue(self.shutdown_hours)
        self.shutdown_hours_spin.setFixedWidth(96)
        self.shutdown_hours_spin.setToolTip(
            "Hours before automatically saving any unsaved series and safely shutting down the computer"
        )
        self.shutdown_hours_spin.valueChanged.connect(self._on_shutdown_hours_changed)
        power_row.addWidget(self.shutdown_hours_spin)

        self.shutdown_timer_btn = QPushButton("Auto-Shutdown")
        self.shutdown_timer_btn.setMinimumHeight(34)
        self.shutdown_timer_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.shutdown_timer_btn.setToolTip(
            "Arm countdown: After X hours, safely stops workers, saves any unsaved entries to SQLite, and shuts down the PC"
        )
        self.shutdown_timer_btn.clicked.connect(self.toggle_timed_shutdown)
        power_row.addWidget(self.shutdown_timer_btn)

        power_hint = QLabel("Auto-saves unsaved entries first")
        power_hint.setObjectName("HeaderSubtitle")
        power_row.addWidget(power_hint)
        power_row.addStretch()
        input_card.body_layout.addLayout(power_row)

        top_bento.addWidget(input_card, stretch=3)

        # --- Right Card: Live Formula Anchor & Quick Tools ---
        formula_card = ModularCard("Live Formula & Telemetry", "", padding=14, spacing=10)
        formula_card.setMinimumHeight(340)

        preview_frame = QFrame()
        preview_frame.setObjectName("PreviewCard")
        preview_layout = QVBoxLayout(preview_frame)
        preview_layout.setContentsMargins(16, 12, 16, 12)
        preview_layout.setSpacing(6)

        preview_hdr = QHBoxLayout()
        preview_hdr.setSpacing(8)
        preview_title = QLabel("OUTPUT PATTERN PREVIEW")
        preview_title.setObjectName("HeaderSubtitle")
        preview_title.setStyleSheet("font-size: 11px; font-weight: 700; letter-spacing: 0.6px;")
        preview_hdr.addWidget(preview_title)
        preview_hdr.addStretch()

        self.preview_badge = QLabel("Live Formula")
        self.preview_badge.setObjectName("BadgeLabel")
        preview_hdr.addWidget(self.preview_badge)

        self.preview_copy_btn = QPushButton("Copy")
        self.preview_copy_btn.setObjectName("MiniCopyBtn")
        self.preview_copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preview_copy_btn.setToolTip("Copy live preview formula to clipboard")
        self.preview_copy_btn.clicked.connect(self._copy_preview_formula)
        preview_hdr.addWidget(self.preview_copy_btn)
        preview_layout.addLayout(preview_hdr)

        self.preview_text = QLabel()
        self.preview_text.setObjectName("PreviewLabel")
        self.preview_text.setWordWrap(True)
        self.preview_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        preview_layout.addWidget(self.preview_text)
        formula_card.body_layout.addWidget(preview_frame)

        # 2x2 Telemetry Strip
        tiles_row1 = QHBoxLayout()
        tiles_row1.setSpacing(8)
        self.tile_entries = TelemetryTile("Generated", "0")
        self.tile_latest = TelemetryTile("Latest Code", "None")
        self.tile_latest.value_lbl.setWordWrap(True)
        tiles_row1.addWidget(self.tile_entries)
        tiles_row1.addWidget(self.tile_latest)
        formula_card.body_layout.addLayout(tiles_row1)

        # Workspace Quick Utility Strip (2 clean rows, never clipped)
        tools_row = QHBoxLayout()
        tools_row.setSpacing(8)

        self.view_db_btn = QPushButton("View Saved Database")
        self.view_db_btn.setMinimumHeight(34)
        self.view_db_btn.clicked.connect(self.open_database_viewer)
        tools_row.addWidget(self.view_db_btn)

        self.backup_btn = QPushButton("Backup Database")
        self.backup_btn.setMinimumHeight(34)
        self.backup_btn.setToolTip("Back up the database to a user-specified folder or drive")
        self.backup_btn.clicked.connect(self.backup_database)
        tools_row.addWidget(self.backup_btn)

        self.cloud_sync_btn = QPushButton("Cloud Sync...")
        self.cloud_sync_btn.setMinimumHeight(34)
        self.cloud_sync_btn.setToolTip("Back up or import database via OneDrive, Google Drive, Dropbox, or Share URL")
        self.cloud_sync_btn.clicked.connect(self.open_cloud_sync_dialog)
        tools_row.addWidget(self.cloud_sync_btn)
        tools_row.addStretch()

        formula_card.body_layout.addLayout(tools_row)

        tools_row2 = QHBoxLayout()
        tools_row2.setSpacing(8)

        self.import_btn = QPushButton("Import Database")
        self.import_btn.setMinimumHeight(34)
        self.import_btn.setToolTip("Import or restore database batches from a backup file")
        self.import_btn.clicked.connect(self.import_database)
        tools_row2.addWidget(self.import_btn)

        self.notes_btn = QPushButton("Notes")
        self.notes_btn.setMinimumHeight(34)
        self.notes_btn.setToolTip("Open notepad window for persistent notes and documentation")
        self.notes_btn.clicked.connect(self.open_notes_window)
        tools_row2.addWidget(self.notes_btn)

        self.cpu_cores_btn = QPushButton()
        self.cpu_cores_btn.setMinimumHeight(34)
        self._update_cpu_cores_btn_text()
        self.cpu_cores_btn.setToolTip("Configure CPU cores and threads used for parallel generation")
        self.cpu_cores_btn.clicked.connect(self.open_cpu_cores_dialog)
        tools_row2.addWidget(self.cpu_cores_btn)
        tools_row2.addStretch()

        formula_card.body_layout.addLayout(tools_row2)

        tools_row3 = QHBoxLayout()
        tools_row3.setSpacing(8)

        self.offset_calc_btn = QPushButton("Peek #N...")
        self.offset_calc_btn.setMinimumHeight(34)
        self.offset_calc_btn.setToolTip("Compute exact sequence code & formula at any index #N in O(1) time (Ctrl+J)")
        self.offset_calc_btn.clicked.connect(self.open_offset_calculator)
        tools_row3.addWidget(self.offset_calc_btn)

        self.reverse_calc_btn = QPushButton("Find Δ...")
        self.reverse_calc_btn.setMinimumHeight(34)
        self.reverse_calc_btn.setToolTip("O(L) reverse offset solver: compute exact distance between Start Code and Target Code (Ctrl+D)")
        self.reverse_calc_btn.clicked.connect(self.open_reverse_lookup)
        tools_row3.addWidget(self.reverse_calc_btn)
        tools_row3.addStretch()

        formula_card.body_layout.addLayout(tools_row3)

        top_bento.addWidget(formula_card, stretch=2)
        layout.addLayout(top_bento)

        # --- Bottom Full-Width Card: Generated Series Spreadsheet ---
        results_card = ModularCard(
            "Generated Series Spreadsheet (Latest at Top — Descending)",
            "Ready",
            padding=14,
            spacing=10,
        )
        results_card.setMinimumHeight(360)
        self.results_badge = results_card.badge_label

        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        self.table_filter_input = QLineEdit()
        self.table_filter_input.setPlaceholderText("Filter displayed rows by sequence, text, or regex (e.g. ^A1JAV.*Z$)...")
        self.table_filter_input.setClearButtonEnabled(True)
        self.table_filter_input.textChanged.connect(self.table_model.set_display_filter)
        filter_row.addWidget(self.table_filter_input, stretch=2)

        self.jump_rank_input = QLineEdit()
        self.jump_rank_input.setPlaceholderText("Jump #K (e.g. 12, 10K)")
        self.jump_rank_input.setFixedWidth(138)
        self.jump_rank_input.returnPressed.connect(self._jump_to_rank)
        filter_row.addWidget(self.jump_rank_input)

        self.jump_rank_btn = QPushButton("Jump")
        self.jump_rank_btn.setObjectName("PresetChipBtn")
        self.jump_rank_btn.clicked.connect(self._jump_to_rank)
        filter_row.addWidget(self.jump_rank_btn)

        self.density_toggle_btn = QPushButton("Compact Rows" if not self.compact_density else "Comfort Rows")
        self.density_toggle_btn.setObjectName("PresetChipBtn")
        self.density_toggle_btn.setToolTip("Toggle spreadsheet row density (Compact 24px / Comfortable 32px)")
        self.density_toggle_btn.clicked.connect(self._toggle_table_density)
        filter_row.addWidget(self.density_toggle_btn)

        results_card.body_layout.addLayout(filter_row)

        self.table_view = QTableView()
        self.table_view.setMinimumHeight(200)
        self.table_view.setModel(self.table_model)
        self.sequence_delegate = SequenceCellDelegate(self.table_view)
        self.table_view.setItemDelegateForColumn(0, self.sequence_delegate)
        self.table_view.setShowGrid(True)
        self.table_view.setAlternatingRowColors(False)
        self.table_view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table_view.setSelectionMode(QTableView.SelectionMode.ExtendedSelection)
        self.table_view.verticalHeader().setMinimumSectionSize(22)
        self.table_view.verticalHeader().setDefaultSectionSize(24 if self.compact_density else 32)
        self.table_view.verticalHeader().setVisible(True)

        header = self.table_view.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table_view.setColumnWidth(0, 176)
        self.table_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table_view.customContextMenuRequested.connect(self._on_main_table_context_menu)

        results_card.body_layout.addWidget(self.table_view, stretch=1)

        # Card Footer Export Bar (uncluttered, zero title truncation)
        export_bar = QHBoxLayout()
        export_bar.setSpacing(8)

        self.copy_format_combo = QComboBox()
        self.copy_format_combo.addItem("Copy: TSV", "tsv")
        self.copy_format_combo.addItem("Copy: Codes", "codes")
        self.copy_format_combo.addItem("Copy: JSONL", "jsonl")
        self.copy_format_combo.setMinimumHeight(34)
        self.copy_format_combo.setToolTip("Select clipboard format for Copy Displayed Rows")
        export_bar.addWidget(self.copy_format_combo)

        self.copy_btn = QPushButton("Copy Displayed Rows")
        self.copy_btn.setMinimumHeight(34)
        self.copy_btn.clicked.connect(self.copy_rows)
        export_bar.addWidget(self.copy_btn)

        self.export_txt_btn = QPushButton("Export Full TXT")
        self.export_txt_btn.setMinimumHeight(34)
        self.export_txt_btn.clicked.connect(self.export_txt)
        export_bar.addWidget(self.export_txt_btn)

        self.export_csv_btn = QPushButton("Export Full CSV")
        self.export_csv_btn.setMinimumHeight(34)
        self.export_csv_btn.clicked.connect(self.export_csv)
        export_bar.addWidget(self.export_csv_btn)

        self.export_jsonl_btn = QPushButton("Export Full JSONL")
        self.export_jsonl_btn.setMinimumHeight(34)
        self.export_jsonl_btn.clicked.connect(self.export_jsonl)
        export_bar.addWidget(self.export_jsonl_btn)

        self.export_range_btn = QPushButton("Export Range...")
        self.export_range_btn.setMinimumHeight(34)
        self.export_range_btn.setToolTip("Export a specific entry slice (From # to To #) to TXT, CSV, or JSONL")
        self.export_range_btn.clicked.connect(self.export_range)
        export_bar.addWidget(self.export_range_btn)

        export_bar.addStretch()
        results_card.body_layout.addLayout(export_bar)
        layout.addWidget(results_card, stretch=1)

        scroll.setWidget(page)
        return scroll

    def _build_database_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(16)

        stats_card = ModularCard("Database Storage & Sharding Overview", "SQLite", padding=16, spacing=12)
        tiles_row = QHBoxLayout()
        tiles_row.setSpacing(12)
        self.db_tile_active_size = TelemetryTile("Active DB Size", "-")
        self.db_tile_active_batches = TelemetryTile("Active Batches", "-")
        self.db_tile_chunks = TelemetryTile("Archived Chunks", "-")
        self.db_tile_total_entries = TelemetryTile("Total Stored Entries", "-")
        tiles_row.addWidget(self.db_tile_active_size)
        tiles_row.addWidget(self.db_tile_active_batches)
        tiles_row.addWidget(self.db_tile_chunks)
        tiles_row.addWidget(self.db_tile_total_entries)
        stats_card.body_layout.addLayout(tiles_row)

        quota_row = QHBoxLayout()
        quota_row.setSpacing(12)
        self.db_quota_lbl = QLabel("Auto-Split Threshold Quota:")
        self.db_quota_lbl.setObjectName("HeaderSubtitle")
        quota_row.addWidget(self.db_quota_lbl)
        self.db_quota_bar = QProgressBar()
        self.db_quota_bar.setRange(0, 100)
        self.db_quota_bar.setValue(0)
        self.db_quota_bar.setFormat("Active DB size threshold")
        quota_row.addWidget(self.db_quota_bar, stretch=1)
        stats_card.body_layout.addLayout(quota_row)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(8)

        open_explorer_btn = QPushButton("Pop Out Full Explorer")
        open_explorer_btn.setObjectName("PrimaryButton")
        open_explorer_btn.setMinimumHeight(34)
        open_explorer_btn.clicked.connect(self.open_database_viewer)
        actions_row.addWidget(open_explorer_btn)

        split_btn = QPushButton("Configure Split DB / Chunks...")
        split_btn.setMinimumHeight(34)
        split_btn.clicked.connect(self._open_chunks_dialog_from_page)
        actions_row.addWidget(split_btn)

        bkp_btn = QPushButton("Backup Database...")
        bkp_btn.setMinimumHeight(34)
        bkp_btn.clicked.connect(self.backup_database)
        actions_row.addWidget(bkp_btn)

        imp_btn = QPushButton("Import / Restore...")
        imp_btn.setMinimumHeight(34)
        imp_btn.clicked.connect(self.import_database)
        actions_row.addWidget(imp_btn)

        cloud_btn = QPushButton("Cloud Backup / Import...")
        cloud_btn.setMinimumHeight(34)
        cloud_btn.setToolTip("Sync database backups with OneDrive, Google Drive, Dropbox, or share URL")
        cloud_btn.clicked.connect(self.open_cloud_sync_dialog)
        actions_row.addWidget(cloud_btn)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setMinimumHeight(34)
        refresh_btn.clicked.connect(self._refresh_embedded_database_page)
        actions_row.addWidget(refresh_btn)

        audit_btn = QPushButton("Audit Chain...")
        audit_btn.setMinimumHeight(34)
        audit_btn.setToolTip("Audit batch linkage & sequence parity across Active DB and all archived chunks")
        audit_btn.clicked.connect(self.audit_database_chain)
        actions_row.addWidget(audit_btn)

        actions_row.addStretch()
        stats_card.body_layout.addLayout(actions_row)
        layout.addWidget(stats_card)

        recent_card = ModularCard(
            "Saved Database Explorer (Search, Filter, Paginate & Inspect)",
            "Paginated",
            padding=16,
            spacing=12,
        )
        self.db_page_badge = recent_card.badge_label

        # Inline Search, Chunk Switcher, and Sort Controls
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)

        self.embedded_db_shard_combo = QComboBox()
        self.embedded_db_shard_combo.addItem("Active Database", None)
        self.embedded_db_shard_combo.setMinimumWidth(180)
        self.embedded_db_shard_combo.currentIndexChanged.connect(self._on_embedded_db_shard_changed)
        filter_row.addWidget(self.embedded_db_shard_combo, stretch=1)

        self.embedded_db_search = QLineEdit()
        self.embedded_db_search.setPlaceholderText("Search batch ID, code, mantra, or sequence...")
        self.embedded_db_search.textChanged.connect(lambda _txt: self._db_search_timer.start())
        self.embedded_db_search.returnPressed.connect(self._on_embedded_db_filter_changed)
        filter_row.addWidget(self.embedded_db_search, stretch=2)

        self.embedded_db_sort = QComboBox()
        self.embedded_db_sort.addItem("Newest First", "date_desc")
        self.embedded_db_sort.addItem("Oldest First", "date_asc")
        self.embedded_db_sort.addItem("Most Entries", "entries_desc")
        self.embedded_db_sort.addItem("Fewest Entries", "entries_asc")
        self.embedded_db_sort.addItem("Code A–Z", "code_asc")
        self.embedded_db_sort.currentIndexChanged.connect(self._on_embedded_db_filter_changed)
        filter_row.addWidget(self.embedded_db_sort, stretch=1)

        recent_card.body_layout.addLayout(filter_row)

        self.embedded_db_table = QTableView()
        self.embedded_db_table.setModel(self._embedded_db_model)
        self.embedded_db_table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.embedded_db_table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.embedded_db_table.verticalHeader().setDefaultSectionSize(32)
        self.embedded_db_table.verticalHeader().setVisible(False)
        db_hdr = self.embedded_db_table.horizontalHeader()
        db_hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        db_hdr.setStretchLastSection(True)
        self.embedded_db_table.setColumnWidth(0, 76)
        self.embedded_db_table.setColumnWidth(1, 152)
        self.embedded_db_table.setColumnWidth(2, 128)
        self.embedded_db_table.setColumnWidth(3, 180)
        self.embedded_db_table.setColumnWidth(4, 112)
        self.embedded_db_table.setColumnWidth(5, 132)
        self.embedded_db_table.doubleClicked.connect(self._on_embedded_batch_double_clicked)
        recent_card.body_layout.addWidget(self.embedded_db_table, stretch=1)

        # Inline Pagination & Row Actions Bar
        db_footer = QHBoxLayout()
        db_footer.setSpacing(8)

        self.db_prev_btn = QPushButton("‹ Prev")
        self.db_prev_btn.setMinimumHeight(32)
        self.db_prev_btn.clicked.connect(self._on_embedded_db_prev)
        db_footer.addWidget(self.db_prev_btn)

        self.db_page_lbl = QLabel("Page 1 of 1")
        self.db_page_lbl.setObjectName("HeaderSubtitle")
        db_footer.addWidget(self.db_page_lbl)

        self.db_next_btn = QPushButton("Next ›")
        self.db_next_btn.setMinimumHeight(32)
        self.db_next_btn.clicked.connect(self._on_embedded_db_next)
        db_footer.addWidget(self.db_next_btn)

        db_footer.addStretch()

        self.db_inspect_btn = QPushButton("Inspect Selected")
        self.db_inspect_btn.setMinimumHeight(32)
        self.db_inspect_btn.clicked.connect(self._inspect_embedded_selected)
        db_footer.addWidget(self.db_inspect_btn)

        self.db_load_btn = QPushButton("Load into Generator")
        self.db_load_btn.setObjectName("PrimaryButton")
        self.db_load_btn.setMinimumHeight(32)
        self.db_load_btn.clicked.connect(self._load_embedded_selected)
        db_footer.addWidget(self.db_load_btn)

        self.db_delete_btn = QPushButton("Delete Batch")
        self.db_delete_btn.setObjectName("DangerButton")
        self.db_delete_btn.setMinimumHeight(32)
        self.db_delete_btn.clicked.connect(self._delete_embedded_selected)
        db_footer.addWidget(self.db_delete_btn)

        recent_card.body_layout.addLayout(db_footer)
        layout.addWidget(recent_card, stretch=1)

        return page

    def _build_notes_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(16)

        notes_card = ModularCard("Workspace Notepad", "SQLite Synced", padding=16, spacing=12)
        self.notes_page_badge = notes_card.badge_label

        popout_btn = QPushButton("Pop Out Floating Window")
        popout_btn.setMinimumHeight(32)
        popout_btn.clicked.connect(self.open_notes_window)
        notes_card.header_row.addWidget(popout_btn)

        self.embedded_notes_editor = QPlainTextEdit()
        self.embedded_notes_editor.setPlaceholderText(
            "Capture project formulas, sequence checkpoints, and notes here...\n"
            "Click 'Save Notes to Database' anytime to store permanently in SQLite."
        )
        self.embedded_notes_editor.setFont(QFont("Segoe UI Variable Text", 11))
        self.embedded_notes_editor.textChanged.connect(self._on_embedded_notes_changed)
        notes_card.body_layout.addWidget(self.embedded_notes_editor, stretch=1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.embedded_notes_stats = QLabel("0 characters | 0 words")
        self.embedded_notes_stats.setObjectName("HeaderSubtitle")
        footer.addWidget(self.embedded_notes_stats)
        footer.addStretch()

        export_notes_btn = QPushButton("Export Notes (.txt)")
        export_notes_btn.setMinimumHeight(36)
        export_notes_btn.clicked.connect(self._export_embedded_notes)
        footer.addWidget(export_notes_btn)

        save_notes_btn = QPushButton("Save Notes to Database")
        save_notes_btn.setObjectName("SuccessButton")
        save_notes_btn.setMinimumHeight(36)
        save_notes_btn.clicked.connect(self._save_embedded_notes)
        footer.addWidget(save_notes_btn)

        notes_card.body_layout.addLayout(footer)
        layout.addWidget(notes_card, stretch=1)
        return page

    def _build_performance_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(16)

        cpu_card = ModularCard("Parallel Execution & Auto Loop Controls", "Background QThread", padding=16, spacing=16)

        tiles = QHBoxLayout()
        tiles.setSpacing(12)
        self.perf_tile_max = TelemetryTile("Logical CPU Cores", str(self.max_system_cores))
        self.perf_tile_active = TelemetryTile("Allocated Cores", str(self.cpu_cores))
        self.perf_tile_auto = TelemetryTile("Auto Loop Cycles", "0")
        self.perf_tile_throughput = TelemetryTile("Last Throughput", "-")
        self.perf_tile_shutdown = TelemetryTile("Power Timer", "Off")
        tiles.addWidget(self.perf_tile_max)
        tiles.addWidget(self.perf_tile_active)
        tiles.addWidget(self.perf_tile_auto)
        tiles.addWidget(self.perf_tile_throughput)
        tiles.addWidget(self.perf_tile_shutdown)
        cpu_card.body_layout.addLayout(tiles)

        self.perf_sparkline = ThroughputSparkline()
        cpu_card.body_layout.addWidget(self.perf_sparkline)

        self.hw_history_chart = TelemetryHistoryChart()
        cpu_card.body_layout.addWidget(self.hw_history_chart)

        bench_row = QHBoxLayout()
        bench_row.setSpacing(10)
        self.run_bench_btn = QPushButton("Run Multi-Core Benchmark")
        self.run_bench_btn.setMinimumHeight(34)
        self.run_bench_btn.clicked.connect(self.run_cpu_benchmark)
        bench_row.addWidget(self.run_bench_btn)
        self.bench_result_lbl = QLabel("Compare 1-core vs multi-core throughput (entries/sec)")
        self.bench_result_lbl.setObjectName("HeaderSubtitle")
        bench_row.addWidget(self.bench_result_lbl, stretch=1)
        cpu_card.body_layout.addLayout(bench_row)

        slider_row = QHBoxLayout()
        slider_row.setSpacing(12)
        lbl = QLabel("Dedicated Parallel Cores:")
        lbl.setObjectName("SectionHeader")
        slider_row.addWidget(lbl)

        self.perf_slider = QSlider(Qt.Orientation.Horizontal)
        self.perf_slider.setRange(1, self.max_system_cores)
        self.perf_slider.setValue(self.cpu_cores)
        self.perf_slider.setTickInterval(1)
        self.perf_slider.valueChanged.connect(self._on_perf_cores_slider_changed)
        slider_row.addWidget(self.perf_slider, stretch=1)

        self.perf_cores_spin = QSpinBox()
        self.perf_cores_spin.setRange(1, self.max_system_cores)
        self.perf_cores_spin.setValue(self.cpu_cores)
        self.perf_cores_spin.setFixedWidth(96)
        self.perf_cores_spin.valueChanged.connect(self._on_perf_cores_slider_changed)
        slider_row.addWidget(self.perf_cores_spin)
        cpu_card.body_layout.addLayout(slider_row)

        auto_row = QHBoxLayout()
        auto_row.setSpacing(12)
        auto_limit_lbl = QLabel("Auto Mode Cycle Limit (0 = Unlimited):")
        auto_limit_lbl.setObjectName("SectionHeader")
        auto_row.addWidget(auto_limit_lbl)

        self.auto_max_cycles_spin = QSpinBox()
        self.auto_max_cycles_spin.setRange(0, 10_000)
        self.auto_max_cycles_spin.setValue(self.auto_max_cycles)
        self.auto_max_cycles_spin.setFixedWidth(120)
        self.auto_max_cycles_spin.valueChanged.connect(self._on_auto_max_cycles_changed)
        auto_row.addWidget(self.auto_max_cycles_spin)
        auto_row.addStretch()
        cpu_card.body_layout.addLayout(auto_row)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)
        for p_lbl, p_val in (
            ("1 Core (Eco)", 1),
            ("50% Balanced", max(1, self.max_system_cores // 2)),
            (f"Max Performance ({self.max_system_cores})", self.max_system_cores),
        ):
            btn = QPushButton(p_lbl)
            btn.setMinimumHeight(34)
            btn.clicked.connect(lambda _c=False, v=p_val: self._apply_core_allocation(v))
            preset_row.addWidget(btn)
        preset_row.addStretch()
        cpu_card.body_layout.addLayout(preset_row)

        shutdown_row = QHBoxLayout()
        shutdown_row.setSpacing(8)
        sd_lbl = QLabel("Safe Shutdown After X Hours:")
        sd_lbl.setObjectName("SectionHeader")
        shutdown_row.addWidget(sd_lbl)
        for h_lbl, h_val in (("0.5h", 0.5), ("1h", 1.0), ("2h", 2.0), ("4h", 4.0), ("8h", 8.0), ("12h", 12.0)):
            chip = QPushButton(h_lbl)
            chip.setObjectName("PresetChipBtn")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda _chk=False, hv=h_val: self.shutdown_hours_spin.setValue(hv))
            shutdown_row.addWidget(chip)
        self.perf_shutdown_btn = QPushButton("Arm Timed Save && Shutdown")
        self.perf_shutdown_btn.setMinimumHeight(34)
        self.perf_shutdown_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.perf_shutdown_btn.clicked.connect(self.toggle_timed_shutdown)
        shutdown_row.addWidget(self.perf_shutdown_btn)
        shutdown_row.addStretch()
        cpu_card.body_layout.addLayout(shutdown_row)

        arch_note = QLabel(
            "All sequence generation, virtual trillion+/unlimited indexing, SQLite batch writes, database splitting, "
            "and TXT/CSV/JSONL exports execute inside isolated background QThread workers so the GUI never stalls."
        )
        arch_note.setObjectName("HeaderSubtitle")
        arch_note.setWordWrap(True)
        cpu_card.body_layout.addWidget(arch_note)

        layout.addWidget(cpu_card)
        layout.addStretch()
        return page

    def _build_about_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(16)

        about_card = ModularCard(
            APP_NAME,
            f"v{APP_VERSION} · {get_platform_arch_label()} · Developed by {APP_DEVELOPER}",
            padding=16,
            spacing=12,
        )
        desc = QLabel(
            "High-speed mathematical series generator creating Knuth up-arrow or custom formatted expressions "
            "(unlimited capacity — Billions, Trillions, Quadrillions & beyond) with sharded SQLite storage, "
            "bounded automated continuous looping, persistent Mantra association, and crisp Windows 11 Fluent ergonomics."
        )
        desc.setWordWrap(True)
        desc.setObjectName("HeaderSubtitle")
        about_card.body_layout.addWidget(desc)

        guide = QLabel(
            "Quick Guide:\n"
            "• Generator View: Choose Mantra/Doc Text, Starting Code (e.g. A1JAVRIP), Entry Count, and Expression Pattern.\n"
            "• Database View: Search, filter, switch shards, inspect, or delete batches directly in-app.\n"
            "• Auto Mode & Compute: Configure CPU cores, bounded Auto cycles, and monitor background throughput."
        )
        guide.setWordWrap(True)
        about_card.body_layout.addWidget(guide)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        open_about_btn = QPushButton("Open About Dialog")
        open_about_btn.setMinimumHeight(36)
        open_about_btn.clicked.connect(self.open_about_dialog)
        btn_row.addWidget(open_about_btn)

        open_docs_btn = QPushButton("Open Complete User Documentation")
        open_docs_btn.setObjectName("PrimaryButton")
        open_docs_btn.setMinimumHeight(36)
        open_docs_btn.clicked.connect(self._open_full_docs_direct)
        btn_row.addWidget(open_docs_btn)

        btn_row.addStretch()
        about_card.body_layout.addLayout(btn_row)
        layout.addWidget(about_card)

        self.about_updater_widget = ReleaseUpdateWidget(parent=self)
        self.check_updates_btn = self.about_updater_widget.check_btn
        self.update_status_lbl = self.about_updater_widget.status_lbl
        layout.addWidget(self.about_updater_widget)

        layout.addStretch()
        return page

    # ------------------------------------------------------------------
    # Navigation & Theme Synchronization
    # ------------------------------------------------------------------

    def _on_nav_page_selected(self, page_id: str) -> None:
        mapping = {
            "generator": (0, "Sequence Generator"),
            "database": (1, "Database & Storage"),
            "notes": (2, "Workspace Notes"),
            "performance": (3, "Compute & Threading"),
            "about": (4, "About & Documentation"),
        }
        idx, label = mapping.get(page_id, (0, "Sequence Generator"))
        self.workspace_stack.setCurrentIndex(idx)
        self.header_bar.set_view_title(label)

        if page_id == "database":
            self._refresh_embedded_database_page()
        elif page_id == "notes":
            self._load_embedded_notes()
        elif page_id == "performance":
            self.perf_tile_active.set_value(str(self.cpu_cores))
            self.perf_tile_auto.set_value(str(self.auto_cycles_completed))

    def _sync_theme_controls(self, theme_mode: str, accent_key: Optional[str] = None) -> None:
        index_map = {"light": 0, "dark": 1, "system": 2}
        target_idx = index_map.get(theme_mode, 1)
        self.theme_combo.blockSignals(True)
        self.theme_combo.setCurrentIndex(target_idx)
        self.theme_combo.blockSignals(False)

        if accent_key is not None and hasattr(self, "accent_combo"):
            resolved_acc = resolve_accent_key(accent_key)
            self.accent_combo.blockSignals(True)
            for idx in range(self.accent_combo.count()):
                if self.accent_combo.itemData(idx) == resolved_acc:
                    self.accent_combo.setCurrentIndex(idx)
                    break
            self.accent_combo.blockSignals(False)

    def _set_theme(self, theme_mode: str, persist: bool = True):
        self.current_theme = theme_mode
        if persist:
            self.db_manager.set_setting("theme_mode", theme_mode)
        qss = get_stylesheet(theme_mode, self.current_accent)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(qss)
        apply_windows_titlebar_theme(self, theme_mode)
        self.nav_rail.apply_theme(theme_mode, self.current_accent)
        self.header_bar.apply_theme(theme_mode, self.sound_enabled, self.current_accent)
        if hasattr(self, "toast_manager"):
            self.toast_manager.set_theme(theme_mode, self.current_accent)
        if hasattr(self, "sequence_delegate"):
            self.sequence_delegate.apply_theme(theme_mode, self.current_accent)
            self.table_view.viewport().update()
        if hasattr(self, "perf_sparkline"):
            self.perf_sparkline.apply_theme(theme_mode, self.current_accent)
        if hasattr(self, "hw_history_chart"):
            self.hw_history_chart.apply_theme(theme_mode, self.current_accent)
        if hasattr(self, "hw_telemetry_pill"):
            self.hw_telemetry_pill.apply_theme(theme_mode, self.current_accent)
        self._apply_button_icons(theme_mode)

    def _set_accent(self, accent_key: str, persist: bool = True) -> None:
        resolved = resolve_accent_key(accent_key)
        self.current_accent = resolved
        if persist:
            self.db_manager.set_setting("accent_color", resolved)
        self._sync_theme_controls(self.current_theme, resolved)
        self._set_theme(self.current_theme, persist=False)

    def _on_accent_changed(self, index: int) -> None:
        acc_key = self.accent_combo.itemData(index) or DEFAULT_ACCENT
        self._set_accent(acc_key, persist=True)

    def _apply_button_icons(self, theme_mode: str) -> None:
        p = get_palette(theme_mode, self.current_accent)
        self.generate_btn.setIcon(render_svg_icon("spark", color="#FFFFFF", size=16))
        self.save_btn.setIcon(render_svg_icon("save", color="#FFFFFF", size=16))
        self.copy_btn.setIcon(render_svg_icon("copy", color=p["text_primary"], size=15))
        if hasattr(self, "preview_copy_btn"):
            self.preview_copy_btn.setIcon(render_svg_icon("copy", color=p["accent_primary"], size=13))
        self.export_txt_btn.setIcon(render_svg_icon("export", color=p["text_primary"], size=15))
        self.export_csv_btn.setIcon(render_svg_icon("export", color=p["text_primary"], size=15))
        self.export_jsonl_btn.setIcon(render_svg_icon("export", color=p["text_primary"], size=15))
        self.backup_btn.setIcon(render_svg_icon("save", color=p["text_primary"], size=15))
        self.import_btn.setIcon(render_svg_icon("upload", color=p["text_primary"], size=15))
        if hasattr(self, "shutdown_timer_btn"):
            sd_icon_color = "#FFFFFF" if self._shutdown_timer_active else p["text_primary"]
            self.shutdown_timer_btn.setIcon(render_svg_icon("power", color=sd_icon_color, size=15))
        if hasattr(self, "perf_shutdown_btn"):
            sd_icon_color = "#FFFFFF" if self._shutdown_timer_active else p["text_primary"]
            self.perf_shutdown_btn.setIcon(render_svg_icon("power", color=sd_icon_color, size=15))

    def show_toast(
        self,
        title: str,
        message: str = "",
        level: str = "info",
        action_label: str = "",
        action_cb=None,
        duration_ms: int = 3800,
    ):
        if hasattr(self, "toast_manager"):
            return self.toast_manager.show_toast(
                title=title,
                message=message,
                level=level,
                action_label=action_label,
                action_cb=action_cb,
                duration_ms=duration_ms,
            )
        return None

    def _copy_preview_formula(self) -> None:
        preview_txt = self.preview_text.text().strip()
        if not preview_txt:
            return
        QGuiApplication.clipboard().setText(preview_txt)
        self.show_toast("Formula Copied", preview_txt, level="success", duration_ms=2600)

    def open_command_palette(self) -> None:
        commands = [
            ("Generate Pattern Series", "Return", self.generate_series),
            ("Save Generated Batch to Database", "DB", self.save_to_database),
            ("Go to Workspace · Sequence Generator", "Nav", lambda: self.nav_rail.select_item("generator")),
            ("Go to Workspace · Saved Database", "Nav", lambda: self.nav_rail.select_item("database")),
            ("Go to Workspace · Workspace Notes", "Nav", lambda: self.nav_rail.select_item("notes")),
            ("Go to Workspace · Compute & Threading", "Nav", lambda: self.nav_rail.select_item("performance")),
            ("Go to Workspace · About & Documentation", "Nav", lambda: self.nav_rail.select_item("about")),
            ("Toggle Dark / Light Theme", "Theme", self.toggle_dark_light_theme),
            ("Accent Color: Azure Blue", "Accent", lambda: self._set_accent("azure")),
            ("Accent Color: Emerald", "Accent", lambda: self._set_accent("emerald")),
            ("Accent Color: Violet", "Accent", lambda: self._set_accent("violet")),
            ("Accent Color: Amber", "Accent", lambda: self._set_accent("amber")),
            ("Toggle Navigation Rail Collapse", "Ctrl+B", self.nav_rail.toggle_collapsed),
            ("Toggle Auto Continuous Mode", "Auto", self.toggle_auto),
            ("Toggle Timed Save & Shutdown", "Power", self.toggle_timed_shutdown),
            ("Toggle Live Hardware Telemetry Pill", "Sensors", self.toggle_hw_telemetry),
            ("Open O(1) Offset #N Calculator", "Ctrl+J", self.open_offset_calculator),
            ("Open Reverse Code Distance Solver (Find Δ)", "Ctrl+D", self.open_reverse_lookup),
            ("Open Custom Expression Template Library", "Templates", self.open_templates_library),
            ("Audit Database Chain Continuity...", "Audit", self.audit_database_chain),
            ("Add Parallel Workspace Tab", "Tab", lambda: self.add_workspace_tab()),
            ("Export Custom Range Slice...", "Slice", self.export_range),
            ("Check for Updates (GitHub Releases)", "Update", self.check_for_updates),
            ("Copy Displayed Rows", "Ctrl+C", self.copy_rows),
            ("Export Full TXT", "Export", self.export_txt),
            ("Export Full CSV", "Export", self.export_csv),
            ("Export Full JSONL", "Export", self.export_jsonl),
            ("Open Cloud Backup & Sync", "Cloud", self.open_cloud_sync_dialog),
            ("Minimize Window to System Tray", "Tray", self.minimize_to_tray),
        ]
        palette_dlg = CommandPaletteOverlay(commands, parent=self)
        palette_dlg.exec()

    def _on_theme_changed(self, index: int):
        theme_mode = self.theme_combo.itemData(index) or "dark"
        self._set_theme(theme_mode)

    def toggle_dark_light_theme(self):
        """
        Toggle directly between Dark Mode (primary) and Light Mode from the header bar pill.
        """
        resolved_mode = get_palette(self.current_theme)["mode"]
        next_idx = 0 if resolved_mode == "dark" else 1
        self.theme_combo.setCurrentIndex(next_idx)

    # ------------------------------------------------------------------
    # Audio & Mantra Persistence
    # ------------------------------------------------------------------

    def _update_sound_btn_text(self):
        if self.sound_enabled:
            self.sound_btn.setText("Sound: On")
        else:
            self.sound_btn.setText("Sound: Off")

    def toggle_sound(self):
        """
        Toggle database save completion chime on/off and persist in SQLite settings.
        """
        self.sound_enabled = not self.sound_enabled
        self.db_manager.set_setting("save_sound_enabled", "1" if self.sound_enabled else "0")
        self._update_sound_btn_text()
        self.header_bar.apply_theme(self.current_theme, self.sound_enabled, self.current_accent)
        if self.sound_enabled:
            self.play_save_completion_sound(force=True)

    def play_save_completion_sound(self, force: bool = False) -> bool:
        """
        Play a non-blocking completion chime when saving to the database finishes.
        In Auto Mode, applies a 3-second cooldown to avoid overlapping chimes.
        """
        if not self.sound_enabled:
            return False

        now = time.monotonic()
        if not force and self.is_auto_running and (now - self._last_sound_time < 3.0):
            return False

        self._last_sound_time = now
        try:
            wav_path = resolve_asset_file("save_complete.wav")
            if sys.platform == "win32":
                import winsound

                if os.path.isfile(wav_path):
                    winsound.PlaySound(
                        wav_path,
                        winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
                    )
                else:
                    winsound.MessageBeep(winsound.MB_OK)
                return True

            if os.path.isfile(wav_path):
                if sys.platform == "darwin" and shutil.which("afplay"):
                    subprocess.Popen(
                        ["afplay", wav_path],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    return True
                for player in ("paplay", "aplay", "pw-play"):
                    if shutil.which(player):
                        subprocess.Popen(
                            [player, wav_path],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                        return True
            QApplication.beep()
            return True
        except Exception:
            return False

    def _on_mantra_text_changed(self, text: str):
        self.db_manager.set_setting("mantra_text", text)
        self.mantra_status_lbl.setText("Auto-saved to DB")
        self.table_model.set_format_context(
            template=None if self.current_expression_template == DEFAULT_EXPRESSION_TEMPLATE else self.current_expression_template,
            mantra=text.strip(),
            stride=self.current_stride,
            mode=self.current_progression_mode,
        )
        self._update_preview()

    def _manual_save_mantra(self):
        text = self.mantra_input.text()
        self.db_manager.set_setting("mantra_text", text)
        self.db_manager.save_mantra_preset(text)
        self._refresh_mantra_history()
        self.mantra_status_lbl.setText("Persistently saved!")
        self.show_toast(
            "Mantra / Doc Text Saved",
            f"Saved \"{text or '(empty)'}\" for future sessions and batches.",
            level="success",
        )

    def _refresh_mantra_history(self) -> None:
        if not hasattr(self, "mantra_preset_combo"):
            return
        try:
            items = self.db_manager.get_saved_mantras(limit=40)
        except Exception:
            items = []
        self.mantra_preset_combo.blockSignals(True)
        self.mantra_preset_combo.clear()
        self.mantra_preset_combo.addItem("History...", "")
        for txt in items:
            disp = (txt[:28] + "…") if len(txt) > 31 else txt
            self.mantra_preset_combo.addItem(disp, txt)
        self.mantra_preset_combo.setCurrentIndex(0)
        self.mantra_preset_combo.blockSignals(False)

    def _on_mantra_preset_selected(self, index: int) -> None:
        chosen = self.mantra_preset_combo.itemData(index)
        if not chosen:
            return
        self.mantra_input.setText(str(chosen))
        self.mantra_preset_combo.blockSignals(True)
        self.mantra_preset_combo.setCurrentIndex(0)
        self.mantra_preset_combo.blockSignals(False)

    def _start_hardware_monitor(self) -> None:
        if self.hw_worker and self.hw_worker.isRunning():
            return
        self.hw_worker = HardwareMonitorWorker(interval_ms=2000, parent=self)
        self.hw_worker.sample_ready.connect(self._on_hw_snapshot)
        self.hw_worker.start()

    def _on_hw_snapshot(self, snapshot) -> None:
        if hasattr(self, "hw_telemetry_pill"):
            self.hw_telemetry_pill.update_snapshot(snapshot)
        if hasattr(self, "hw_history_chart"):
            self.hw_history_chart.push_sample(getattr(snapshot, "cpu_pct", None), getattr(snapshot, "ram_pct", None))

    def toggle_hw_telemetry(self) -> None:
        if not hasattr(self, "hw_telemetry_strip"):
            return
        new_vis = self.hw_telemetry_strip.isHidden()
        self.hw_telemetry_strip.setVisible(new_vis)
        self.db_manager.set_setting("show_hw_telemetry", "1" if new_vis else "0")
        if new_vis:
            self._start_hardware_monitor()
        elif self.hw_worker and self.hw_worker.isRunning():
            self.hw_worker.stop()
            self.hw_worker.wait(800)

    def open_offset_calculator(self) -> None:
        tmpl = (
            None
            if self.current_expression_template == DEFAULT_EXPRESSION_TEMPLATE
            else self.current_expression_template
        )
        dlg = OffsetCalculatorDialog(
            start_value=self.start_input.text().strip() or "A1JAVRIP",
            template=tmpl,
            mode=self.current_progression_mode,
            stride=self.current_stride,
            mantra=self.mantra_input.text().strip(),
            parent=self,
        )
        dlg.exec()

    def open_reverse_lookup(self) -> None:
        dlg = ReverseLookupDialog(
            start_value=self.start_input.text().strip() or "A1JAVRIP",
            mode=self.current_progression_mode,
            stride=self.current_stride,
            parent=self,
        )
        dlg.exec()

    def open_templates_library(self) -> None:
        dlg = CustomTemplatesDialog(self.db_manager, self.current_expression_template, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_template:
            custom_idx = self.template_combo.count() - 1
            self.template_combo.blockSignals(True)
            self.template_combo.setCurrentIndex(custom_idx)
            self.template_combo.blockSignals(False)
            self.template_input.setReadOnly(False)
            self.template_input.setText(dlg.selected_template)
            self._apply_expression_template(dlg.selected_template)

    def _on_progression_mode_changed(self, index: int) -> None:
        mode = str(self.mode_combo.itemData(index) or "alpha_bijective")
        self.current_progression_mode = mode
        self.db_manager.set_setting("progression_mode", mode)
        if hasattr(self, "start_input"):
            if mode == "masked_template":
                self.start_input.setPlaceholderText("Mask e.g. NODE-{A:2}-{N:4} or LOT-{H:3}-{X:2}")
            elif mode == "custom_alphabet":
                self.start_input.setPlaceholderText("e.g. DEV-08 or CODE|CUSTOM_ALPHABET")
            elif mode == "numeric_padded":
                self.start_input.setPlaceholderText("e.g. SER0001")
            elif mode == "alphanum_base36":
                self.start_input.setPlaceholderText("e.g. A1Z9")
            else:
                self.start_input.setPlaceholderText("e.g. A1JAVRIP")
        self.table_model.set_format_context(
            template=None if self.current_expression_template == DEFAULT_EXPRESSION_TEMPLATE else self.current_expression_template,
            mantra=self.mantra_input.text().strip(),
            stride=self.current_stride,
            mode=mode,
        )
        self._update_preview()

    def _on_stride_changed(self, value: int) -> None:
        self.current_stride = max(1, int(value))
        self.db_manager.set_setting("progression_stride", str(self.current_stride))
        self.table_model.set_format_context(
            template=None if self.current_expression_template == DEFAULT_EXPRESSION_TEMPLATE else self.current_expression_template,
            mantra=self.mantra_input.text().strip(),
            stride=self.current_stride,
            mode=self.current_progression_mode,
        )
        self._update_preview()

    # ------------------------------------------------------------------
    # Multi-Tab Workspace & Crash-Safe Checkpoint Recovery (v5.0)
    # ------------------------------------------------------------------

    def _default_tab_state(self, title: str = "Workspace 1") -> Dict[str, Any]:
        return {
            "title": title,
            "start": self.start_input.text().strip() or "A1JAVRIP",
            "count": self.count_input.value(),
            "count_disp": self.count_input.text(),
            "mode": self.current_progression_mode,
            "stride": self.current_stride,
            "mantra": self.mantra_input.text(),
            "template": self.current_expression_template,
            "codes": list(self.table_model.codes) if not hasattr(self.table_model.codes, "total_entries") else self.table_model.codes,
            "saved_id": self.current_batch_saved_id,
        }

    def _ensure_tab_states(self) -> None:
        if not self._tab_states and hasattr(self, "workspace_tab_bar"):
            self._tab_states = [self._default_tab_state(self.workspace_tab_bar.tabText(0) or "Workspace 1")]
            self._active_tab_idx = 0

    def _set_workspace_tabs_locked(self, locked: bool) -> None:
        """Disable tab switching/creation while a tab-bound generation or DB save worker runs."""
        if hasattr(self, "workspace_tab_bar"):
            self.workspace_tab_bar.setEnabled(not locked)
        if hasattr(self, "add_tab_btn"):
            self.add_tab_btn.setEnabled(not locked)

    def _capture_active_tab_state(self) -> None:
        self._ensure_tab_states()
        if 0 <= self._active_tab_idx < len(self._tab_states):
            st = self._tab_states[self._active_tab_idx]
            st["start"] = self.start_input.text()
            st["count"] = self.count_input.value()
            st["count_disp"] = self.count_input.text()
            st["mode"] = self.current_progression_mode
            st["stride"] = self.current_stride
            st["mantra"] = self.mantra_input.text()
            st["template"] = self.current_expression_template
            st["codes"] = self.table_model.codes
            st["saved_id"] = self.current_batch_saved_id
            st["filter_text"] = self.table_filter_input.text() if hasattr(self, "table_filter_input") else ""

    def _restore_tab_state(self, st: Dict[str, Any]) -> None:
        self.start_input.blockSignals(True)
        self.start_input.setText(st.get("start", "A1JAVRIP"))
        self.start_input.blockSignals(False)

        self.count_input.blockSignals(True)
        self.count_input.setDisplayText(int(st.get("count", 1000)), st.get("count_disp", ""))
        self.count_input.blockSignals(False)
        self.count_scale_lbl.setText(format_scale_label(self.count_input.value()))

        self.current_progression_mode = st.get("mode", "alpha_bijective")
        if hasattr(self, "mode_combo"):
            idx_m = self.mode_combo.findData(self.current_progression_mode)
            if idx_m >= 0:
                self.mode_combo.blockSignals(True)
                self.mode_combo.setCurrentIndex(idx_m)
                self.mode_combo.blockSignals(False)

        self.current_stride = max(1, int(st.get("stride", 1)))
        if hasattr(self, "stride_spin"):
            self.stride_spin.blockSignals(True)
            self.stride_spin.setValue(self.current_stride)
            self.stride_spin.blockSignals(False)

        self.mantra_input.blockSignals(True)
        self.mantra_input.setText(st.get("mantra", ""))
        self.mantra_input.blockSignals(False)

        self.current_expression_template = st.get("template", DEFAULT_EXPRESSION_TEMPLATE)
        if hasattr(self, "template_combo") and hasattr(self, "template_input"):
            preset_idx = self.template_combo.findData(self.current_expression_template)
            self.template_combo.blockSignals(True)
            if preset_idx >= 0:
                self.template_combo.setCurrentIndex(preset_idx)
                self.template_input.setReadOnly(True)
            else:
                custom_idx = self.template_combo.findData("__custom__")
                if custom_idx >= 0:
                    self.template_combo.setCurrentIndex(custom_idx)
                self.template_input.setReadOnly(False)
            self.template_combo.blockSignals(False)
            self.template_input.blockSignals(True)
            self.template_input.setText(self.current_expression_template)
            self.template_input.blockSignals(False)

        self.current_batch_saved_id = st.get("saved_id")
        codes = st.get("codes") or []
        self.table_model.set_format_context(
            template=None if self.current_expression_template == DEFAULT_EXPRESSION_TEMPLATE else self.current_expression_template,
            mantra=self.mantra_input.text().strip(),
            stride=self.current_stride,
            mode=self.current_progression_mode,
        )
        self.table_model.set_codes(codes)
        filter_text = st.get("filter_text", "")
        if hasattr(self, "table_filter_input"):
            self.table_filter_input.blockSignals(True)
            self.table_filter_input.setText(filter_text)
            self.table_filter_input.blockSignals(False)
            self.table_model.set_display_filter(filter_text)
        self._update_preview()

        total_count = self.table_model.totalRowCount()
        displayed_count = self.table_model.rowCount()
        scale_disp = format_scale_label(total_count)
        last_seq = self.table_model.get_last_sequence() or ""
        start_code = self.table_model.get_starting_code() or ""
        self.tile_entries.set_value(scale_disp if total_count > 0 else "0")
        self.tile_latest.set_value(
            (last_seq[:14] + "…" + last_seq[-10:]) if len(last_seq) > 28 else (last_seq or "None")
        )
        self.tile_latest.value_lbl.setToolTip(last_seq or "")
        self.status_start.setText(f"Start: {start_code or 'None'}")
        self.status_last.setText(f"Last: {last_seq or 'None'}")
        if total_count == 0:
            self.status_count.setText("Entries: 0")
            self.results_badge.setText("0 entries")
            self.header_bar.header_state_badge.setText("Ready")
            self.status_saved.setText("Save Status: Not saved")
        else:
            if total_count > displayed_count:
                self.status_count.setText(f"Total: {scale_disp} (Spreadsheet: latest {displayed_count} descending)")
                self.results_badge.setText(f"Showing latest {displayed_count} of {scale_disp} (Descending)")
            else:
                self.status_count.setText(f"Entries: {total_count:,} (Descending)")
                self.results_badge.setText(f"{total_count:,} entries (Descending)")
            if self.current_batch_saved_id is not None:
                self.status_saved.setText(f"Save Status: Saved (Batch #{self.current_batch_saved_id})")
                self.header_bar.header_state_badge.setText(f"Saved #{self.current_batch_saved_id}")
            else:
                self.status_saved.setText("Save Status: Not saved")
                self.header_bar.header_state_badge.setText(f"{scale_disp} Entries")

    def add_workspace_tab(self, start_value: str = "A1JAVRIP", title: Optional[str] = None) -> int:
        self._ensure_tab_states()
        self._capture_active_tab_state()
        num = self.workspace_tab_bar.count() + 1
        label = title or f"Workspace {num}"
        new_state = {
            "title": label,
            "start": start_value,
            "count": 1000,
            "count_disp": "1,000",
            "mode": "alpha_bijective",
            "stride": 1,
            "mantra": self.mantra_input.text(),
            "template": self.current_expression_template,
            "codes": [],
            "saved_id": None,
        }
        self._tab_states.append(new_state)
        idx = self.workspace_tab_bar.addTab(label)
        self.workspace_tab_bar.setCurrentIndex(idx)
        return idx

    def _on_workspace_tab_changed(self, index: int) -> None:
        self._ensure_tab_states()
        if index < 0 or index >= len(self._tab_states) or index == self._active_tab_idx:
            return
        self._capture_active_tab_state()
        self._active_tab_idx = index
        self._restore_tab_state(self._tab_states[index])

    def _close_workspace_tab(self, index: int) -> None:
        self._ensure_tab_states()
        if self.workspace_tab_bar.count() <= 1:
            self.show_toast("Primary Workspace", "At least one workspace tab must stay open.", level="info", duration_ms=2200)
            return
        if index == self._active_tab_idx:
            next_idx = 0 if index > 0 else 1
            self._restore_tab_state(self._tab_states[next_idx])
        self._tab_states.pop(index)
        self.workspace_tab_bar.blockSignals(True)
        self.workspace_tab_bar.removeTab(index)
        new_cur = max(0, min(self.workspace_tab_bar.currentIndex(), len(self._tab_states) - 1))
        self._active_tab_idx = new_cur
        self.workspace_tab_bar.setCurrentIndex(new_cur)
        self.workspace_tab_bar.blockSignals(False)
        self._persist_workspace_session()

    def _on_workspace_tab_context_menu(self, pos) -> None:
        tab_idx = self.workspace_tab_bar.tabAt(pos)
        if tab_idx < 0:
            return
        menu = QMenu(self)
        act_rename = menu.addAction("Rename Tab...")
        act_dup = menu.addAction("Duplicate Tab")
        act_close_others = menu.addAction("Close Other Tabs")
        act_close_others.setEnabled(self.workspace_tab_bar.count() > 1)
        chosen = menu.exec(self.workspace_tab_bar.mapToGlobal(pos))
        if chosen == act_rename:
            old_title = self.workspace_tab_bar.tabText(tab_idx)
            new_title, ok = QInputDialog.getText(self, "Rename Workspace Tab", "Tab title:", text=old_title)
            if ok and new_title.strip():
                cleaned = new_title.strip()[:48]
                self.workspace_tab_bar.setTabText(tab_idx, cleaned)
                if 0 <= tab_idx < len(self._tab_states):
                    self._tab_states[tab_idx]["title"] = cleaned
                self._persist_workspace_session()
        elif chosen == act_dup:
            self._capture_active_tab_state()
            src = dict(self._tab_states[tab_idx])
            new_idx = self.add_workspace_tab(start_value=src.get("start", "A1JAVRIP"), title=f"{src.get('title', 'Tab')} Copy")
            self._tab_states[new_idx].update({k: v for k, v in src.items() if k not in ("title", "codes", "saved_id")})
            self._restore_tab_state(self._tab_states[new_idx])
            self._persist_workspace_session()
        elif chosen == act_close_others:
            self._capture_active_tab_state()
            keeper = self._tab_states[tab_idx]
            self._tab_states = [keeper]
            self.workspace_tab_bar.blockSignals(True)
            while self.workspace_tab_bar.count() > 1:
                self.workspace_tab_bar.removeTab(1 if tab_idx == 0 else 0)
            self.workspace_tab_bar.setTabText(0, keeper.get("title", "Workspace 1"))
            self._active_tab_idx = 0
            self.workspace_tab_bar.setCurrentIndex(0)
            self.workspace_tab_bar.blockSignals(False)
            self._restore_tab_state(keeper)
            self._persist_workspace_session()

    def _persist_workspace_session(self) -> None:
        try:
            self._capture_active_tab_state()
            self.db_manager.save_workspace_session(self._tab_states, self._active_tab_idx)
        except Exception:
            pass

    def _restore_workspace_session(self) -> None:
        try:
            tabs, active_idx = self.db_manager.load_workspace_session()
            if not tabs or not hasattr(self, "workspace_tab_bar"):
                return
            self._tab_states = []
            self.workspace_tab_bar.blockSignals(True)
            while self.workspace_tab_bar.count() > 0:
                self.workspace_tab_bar.removeTab(0)
            for t in tabs:
                title = str(t.get("title") or f"Workspace {len(self._tab_states) + 1}")
                st = {
                    "title": title,
                    "start": t.get("start", "A1JAVRIP"),
                    "count": t.get("count", 1000),
                    "count_disp": t.get("count_disp", ""),
                    "mode": t.get("mode", "alpha_bijective"),
                    "stride": max(1, int(t.get("stride", 1))),
                    "mantra": t.get("mantra", ""),
                    "template": t.get("template") or DEFAULT_EXPRESSION_TEMPLATE,
                    "codes": [],
                    "saved_id": t.get("saved_id"),
                    "filter_text": t.get("filter_text", ""),
                }
                self._tab_states.append(st)
                self.workspace_tab_bar.addTab(title)
            self._active_tab_idx = max(0, min(active_idx, len(self._tab_states) - 1))
            self.workspace_tab_bar.setCurrentIndex(self._active_tab_idx)
            self.workspace_tab_bar.blockSignals(False)
            self._restore_tab_state(self._tab_states[self._active_tab_idx])
        except Exception:
            pass

    def _toggle_table_density(self) -> None:
        self.compact_density = not self.compact_density
        row_h = 24 if self.compact_density else 32
        self.table_view.verticalHeader().setDefaultSectionSize(row_h)
        self.density_toggle_btn.setText("Comfort Rows" if self.compact_density else "Compact Rows")
        self.db_manager.set_setting("table_density", "compact" if self.compact_density else "comfortable")

    def _jump_to_rank(self) -> None:
        total = self.table_model.totalRowCount()
        if total <= 0:
            self.show_toast("Empty Table", "Generate a series first to jump to a rank.", level="warning")
            return
        raw = self.jump_rank_input.text().strip()
        if not raw:
            return
        try:
            k = parse_large_count(raw)
        except Exception as exc:
            self.show_toast("Invalid Rank", str(exc), level="warning")
            return
        if k < 1 or k > total:
            self.show_toast("Out of Range", f"Rank must be between 1 and {format_scale_label(total)}.", level="warning")
            return
        start_row = total - self.table_model.MAX_DISPLAY_ROWS + 1
        if k >= max(1, start_row) and not self.table_filter_input.text().strip():
            vis_row = total - k
            idx = self.table_model.index(vis_row, 0)
            self.table_view.selectRow(vis_row)
            self.table_view.scrollTo(idx)
            seq, _ = self.table_model.get_row(vis_row)
            self.show_toast(f"Jumped to #{k:,}", seq, level="info", duration_ms=2200)
            return
        src = self.table_model.get_canonical_start_code() or self.start_input.text().strip()
        tmpl = None if self.current_expression_template == DEFAULT_EXPRESSION_TEMPLATE else self.current_expression_template
        seq, _, expr = lookup_code_at_offset(
            src,
            k,
            template=tmpl,
            mode=self.current_progression_mode,
            stride=self.current_stride,
            mantra=self.mantra_input.text().strip(),
        )
        QGuiApplication.clipboard().setText(f"{seq}\t{expr}")
        self.show_toast(
            f"Rank #{format_scale_label(k)} Peek",
            f"{seq} (copied to clipboard)",
            level="info",
            duration_ms=3200,
        )

    def _check_startup_checkpoint(self, ckpt: Optional[Dict[str, Any]]) -> None:
        if not hasattr(self, "checkpoint_banner"):
            return
        self._pending_checkpoint = ckpt
        if ckpt and ckpt.get("starting_code"):
            self.checkpoint_lbl.setText(
                f"Interrupted Autonomous Chain detected: Start <b>{ckpt['starting_code']}</b> · "
                f"Cycles: {ckpt.get('cycles_completed', 0):,} · Last Saved: {ckpt.get('updated_at', '')}"
            )
            self.checkpoint_banner.setVisible(True)
        else:
            self.checkpoint_banner.setVisible(False)

    def _resume_from_checkpoint(self) -> None:
        ckpt = getattr(self, "_pending_checkpoint", None)
        if not ckpt:
            return
        self.checkpoint_banner.setVisible(False)
        self.start_input.setText(ckpt.get("starting_code", "A1JAVRIP"))
        self.count_input.setValue(max(1, int(ckpt.get("count", 100))))
        mode = ckpt.get("progression_mode") or "alpha_bijective"
        idx_m = self.mode_combo.findData(mode) if hasattr(self, "mode_combo") else -1
        if idx_m >= 0:
            self.mode_combo.setCurrentIndex(idx_m)
        if hasattr(self, "stride_spin"):
            self.stride_spin.setValue(max(1, int(ckpt.get("stride", 1))))
        if ckpt.get("mantra_text"):
            self.mantra_input.setText(ckpt["mantra_text"])
        self._update_preview()
        self.start_auto()

    def _dismiss_checkpoint(self) -> None:
        self.checkpoint_banner.setVisible(False)
        self._pending_checkpoint = None
        self.db_manager.clear_auto_checkpoint()

    def run_cpu_benchmark(self) -> None:
        if self.bench_worker and self.bench_worker.isRunning():
            return
        self.run_bench_btn.setEnabled(False)
        self.bench_result_lbl.setText(f"Benchmarking 1 core vs {self.cpu_cores} core(s)...")
        self.bench_worker = BenchmarkWorker(self.cpu_cores, parent=self)
        self.bench_worker.finished.connect(self._on_benchmark_finished)
        self.bench_worker.error.connect(self._on_benchmark_error)
        self.bench_worker.start()

    def _on_benchmark_finished(self, res: Dict[str, Any]) -> None:
        self.run_bench_btn.setEnabled(True)
        s_rate = int(res.get("single_rate", 0))
        m_rate = int(res.get("multi_rate", 0))
        cores = int(res.get("cores", 1))
        speedup = (m_rate / s_rate) if s_rate > 0 else 1.0
        self.bench_result_lbl.setText(
            f"1-Core: {s_rate:,}/s  ·  {cores}-Core: {m_rate:,}/s ({speedup:.2f}× speedup)"
        )
        self.show_toast("Benchmark Complete", self.bench_result_lbl.text(), level="success")

    def _on_benchmark_error(self, err_msg: str) -> None:
        self.run_bench_btn.setEnabled(True)
        self.bench_result_lbl.setText(f"Benchmark failed: {err_msg}")

    def audit_database_chain(self) -> None:
        if self.audit_worker and self.audit_worker.isRunning():
            return
        self.audit_worker = ChainAuditWorker(self.db_manager, include_shards=True, parent=self)
        self.audit_worker.finished.connect(self._on_main_audit_finished)
        self.audit_worker.error.connect(
            lambda err: QMessageBox.critical(self, "Chain Audit Failed", str(err))
        )
        self.audit_worker.start()

    def _on_main_audit_finished(self, res: Dict[str, Any]) -> None:
        total_b = res.get("total_batches", 0)
        total_e = res.get("total_entries", 0)
        if res.get("is_clean"):
            self.show_toast(
                "Chain Audit Clean",
                f"Verified {total_b:,} batch(es) ({format_scale_label(total_e)} entries) — zero breaks.",
                level="success",
            )
        else:
            m_errs = len(res.get("math_errors", []))
            breaks = len(res.get("chain_breaks", []))
            QMessageBox.warning(
                self,
                "Chain Audit Anomalies",
                f"Audited {total_b:,} batch(es):\n• Math mismatches: {m_errs}\n• Chain breaks: {breaks}",
            )

    def _on_main_table_context_menu(self, pos) -> None:
        idx = self.table_view.indexAt(pos)
        if not idx.isValid() or idx.row() < 0 or idx.row() >= self.table_model.rowCount():
            return
        seq, expr = self.table_model.get_row(idx.row())
        menu = QMenu(self)
        act_seq = menu.addAction(f"Copy Sequence ({seq[:24]})")
        act_expr = menu.addAction("Copy Formatted Expression")
        act_row = menu.addAction("Copy Full Row (TSV)")
        menu.addSeparator()
        act_use = menu.addAction("Use as Starting Value")
        chosen = menu.exec(self.table_view.viewport().mapToGlobal(pos))
        if chosen == act_seq:
            QGuiApplication.clipboard().setText(seq)
            self.show_toast("Sequence Copied", seq, level="success", duration_ms=2200)
        elif chosen == act_expr:
            QGuiApplication.clipboard().setText(expr)
            self.show_toast("Expression Copied", expr[:80], level="success", duration_ms=2200)
        elif chosen == act_row:
            QGuiApplication.clipboard().setText(f"{seq}\t{expr}")
            self.show_toast("Row Copied", seq, level="success", duration_ms=2200)
        elif chosen == act_use:
            self.start_input.setText(seq)
            self._update_preview()
            self.show_toast("Starting Value Updated", f"Next start set to {seq}", level="info", duration_ms=2500)

    def _on_count_input_changed(self, value: int) -> None:
        val = max(1, int(value))
        self.count_scale_lbl.setText(format_scale_label(val))
        self._persist_count_input(val)

    def _persist_count_input(self, value: Optional[int] = None) -> None:
        try:
            val = max(1, int(self.count_input.value() if value is None else value))
            disp = self.count_input.text().strip() or str(val)
            self.db_manager.set_setting("last_entries_count", str(val))
            self.db_manager.set_setting("last_entries_display", disp)
        except Exception:
            pass

    def _on_start_value_changed(self, text: str):
        self._update_preview()

    def _on_template_preset_changed(self, index: int) -> None:
        preset_data = self.template_combo.itemData(index)
        if preset_data == "__custom__":
            self.template_input.setReadOnly(False)
            self.template_input.setFocus()
        else:
            self.template_input.blockSignals(True)
            self.template_input.setText(str(preset_data))
            self.template_input.setReadOnly(True)
            self.template_input.blockSignals(False)
            self._apply_expression_template(str(preset_data))

    def _on_custom_template_edited(self, text: str) -> None:
        if self.template_combo.currentData() == "__custom__":
            self._apply_expression_template(text)

    def _apply_expression_template(self, raw_template: str) -> None:
        try:
            valid = validate_expression_template(raw_template)
        except ValueError as exc:
            self.preview_text.setText(f"Invalid template: {exc}")
            return

        self.current_expression_template = valid
        self.db_manager.set_setting("expression_template", valid)
        model_tmpl = None if valid == DEFAULT_EXPRESSION_TEMPLATE else valid
        self.table_model.set_format_context(
            template=model_tmpl,
            mantra=self.mantra_input.text().strip(),
            stride=self.current_stride,
            mode=self.current_progression_mode,
        )
        self._update_preview()

    def _update_preview(self):
        val = self.start_input.text().strip()
        if not val:
            self.preview_text.setText("Enter a starting value above to see output pattern.")
            return

        try:
            prefix, suffix = split_code_for_mode(val, self.current_progression_mode)
            normalized_code = suffix if self.current_progression_mode == "masked_template" else f"{prefix}{suffix}"
            tmpl = (
                None
                if self.current_expression_template == DEFAULT_EXPRESSION_TEMPLATE
                else self.current_expression_template
            )
            expr = format_expression(
                normalized_code,
                template=tmpl,
                entry_index=1,
                stride=self.current_stride,
                mantra=self.mantra_input.text().strip(),
            )
            self.preview_text.setText(expr)
        except Exception as exc:
            self.preview_text.setText(f"Invalid code pattern: {exc}")

    def _on_return_pressed(self):
        if self.start_input.hasFocus() or self.count_input.hasFocus() or self.mantra_input.hasFocus():
            self.generate_series()

    def _on_copy_shortcut(self):
        if self.table_view.hasFocus():
            self.copy_rows()

    # ------------------------------------------------------------------
    # Sequence Generation & Database Saving (Background Workers)
    # ------------------------------------------------------------------

    def generate_series(self):
        """
        Validate inputs and launch background sequence generation.
        """
        start_val = self.start_input.text().strip()
        count = self.count_input.value()

        try:
            split_code_for_mode(start_val, self.current_progression_mode)
        except ValueError as exc:
            QMessageBox.critical(self, "Invalid Starting Value", str(exc))
            self.start_input.setFocus()
            return

        if count < 1:
            QMessageBox.critical(
                self,
                "Invalid Entry Count",
                "Number of entries must be at least 1.",
            )
            self.count_input.setFocus()
            return

        self._persist_count_input(count)
        self.table_model.set_format_context(
            template=None if self.current_expression_template == DEFAULT_EXPRESSION_TEMPLATE else self.current_expression_template,
            mantra=self.mantra_input.text().strip(),
            stride=self.current_stride,
            mode=self.current_progression_mode,
        )

        self.generate_btn.setEnabled(False)
        self.save_btn.setEnabled(False)
        self._set_workspace_tabs_locked(True)
        self.results_badge.setText("Generating...")
        self.header_bar.header_state_badge.setText("Generating...")
        self.progress_bar.setVisible(True)
        self.cancel_worker_btn.setVisible(True)
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self._gen_started_at = time.perf_counter()
        self._pending_source_start = start_val

        self.generation_worker = GenerationWorker(
            start_val,
            count,
            num_cores=self.cpu_cores,
            mode=self.current_progression_mode,
            stride=self.current_stride,
            parent=self,
        )
        self.generation_worker.progress.connect(self._on_generation_progress)
        self.generation_worker.finished.connect(self._on_generation_finished)
        self.generation_worker.error.connect(self._on_generation_error)
        self.generation_worker.start()

    def cancel_active_task(self) -> None:
        """Cancel active background sequence generation or file export without blocking GUI."""
        cancelled = False
        if self.generation_worker and self.generation_worker.isRunning():
            self.generation_worker.cancel()
            self.generation_worker.wait(1000)
            self.generate_btn.setEnabled(True)
            self.save_btn.setEnabled(True)
            self._set_workspace_tabs_locked(False)
            cancelled = True
        if self.export_worker and self.export_worker.isRunning():
            self.export_worker.cancel()
            self.export_worker.wait(1000)
            self.export_txt_btn.setEnabled(True)
            self.export_csv_btn.setEnabled(True)
            self.export_jsonl_btn.setEnabled(True)
            if hasattr(self, "export_range_btn"):
                self.export_range_btn.setEnabled(True)
            cancelled = True
        if self.is_auto_running:
            self.stop_auto()
        if cancelled:
            self.progress_bar.setVisible(False)
            self.cancel_worker_btn.setVisible(False)
            self.results_badge.setText("Cancelled")
            self.header_bar.header_state_badge.setText("Cancelled")
            self.status_bar.showMessage("Background operation cancelled cleanly.", 3000)

    @staticmethod
    def _scaled_permille(current: int, total: int) -> int:
        if total <= 0:
            return 0
        return min(1000, max(0, (int(current) * 1000) // int(total)))

    def _on_generation_progress(self, current: int, total: int):
        self.progress_bar.setValue(self._scaled_permille(current, total))
        self.results_badge.setText(f"Generating ({format_scale_label(current)}/{format_scale_label(total)})...")

    def _on_generation_finished(self, codes: List[str]):
        self.generate_btn.setEnabled(True)
        self.save_btn.setEnabled(True)
        self._set_workspace_tabs_locked(False)
        self.progress_bar.setVisible(False)
        self.cancel_worker_btn.setVisible(False)

        elapsed = max(0.001, time.perf_counter() - self._gen_started_at) if self._gen_started_at else 0.001
        self.table_model.set_codes(codes, source_start=getattr(self, "_pending_source_start", None))
        total_count = self.table_model.totalRowCount()
        displayed_count = self.table_model.rowCount()
        elapsed_ms = max(1, int(elapsed * 1000))
        rate = (total_count * 1000) // elapsed_ms
        self.perf_tile_throughput.set_value(f"{format_scale_label(rate)}/s")
        if hasattr(self, "perf_sparkline"):
            capped_rate = float(min(rate, 10**18))
            self.perf_sparkline.push_sample(capped_rate)

        last_seq = self.table_model.get_last_sequence() or ""
        start_code = self.table_model.get_starting_code() or ""

        self.current_batch_saved_id = None
        scale_disp = format_scale_label(total_count)
        if total_count > displayed_count:
            self.status_count.setText(f"Total: {scale_disp} (Spreadsheet: latest {displayed_count} descending)")
            self.results_badge.setText(f"Showing latest {displayed_count} of {scale_disp} (Descending)")
        else:
            self.status_count.setText(f"Entries: {total_count:,} (Descending)")
            self.results_badge.setText(f"{total_count:,} entries (Descending)")

        self.header_bar.header_state_badge.setText(f"{scale_disp} Entries")
        self.tile_entries.set_value(scale_disp)
        self.tile_latest.set_value(
            (last_seq[:14] + "…" + last_seq[-10:]) if len(last_seq) > 28 else (last_seq or "None")
        )
        self.tile_latest.value_lbl.setToolTip(last_seq or "")

        self.status_start.setText(f"Start: {start_code}")
        self.status_last.setText(f"Last: {last_seq}")
        self.status_saved.setText("Save Status: Not saved")

        if displayed_count > 0:
            self.table_view.scrollTo(self.table_model.index(0, 0))

        if self._shutdown_sequence_active:
            QTimer.singleShot(50, self._continue_timed_shutdown_after_workers)
            return

        if self.is_auto_running:
            self.results_badge.setText(f"Auto Cycle #{self.auto_cycles_completed + 1}: Saving to DB...")
            QTimer.singleShot(60, self.save_to_database)

    def _on_generation_error(self, err_msg: str):
        if self.is_auto_running:
            self.stop_auto()
        if self._shutdown_sequence_active:
            self.cancel_timed_shutdown(silent=True)
        self.generate_btn.setEnabled(True)
        self.save_btn.setEnabled(True)
        self._set_workspace_tabs_locked(False)
        self.progress_bar.setVisible(False)
        self.cancel_worker_btn.setVisible(False)
        self.results_badge.setText("Error")
        self.header_bar.header_state_badge.setText("Error")
        QMessageBox.critical(self, "Generation Failed", f"Could not generate series:\n{err_msg}")

    def save_to_database(self, silent_unattended: bool = False):
        """
        Verify a generated series exists and persist the batch in a background QThread.
        When `silent_unattended` is True (used during timed shutdown), avoids blocking on modal confirmations.
        """
        total_count = self.table_model.totalRowCount()
        if total_count == 0:
            if not silent_unattended:
                QMessageBox.warning(
                    self, "No Series Generated", "Please generate a series before saving to the database."
                )
            return

        starting_code = self.table_model.get_canonical_start_code()
        first_sequence = self.table_model.get_first_sequence()
        last_sequence = self.table_model.get_last_sequence()
        mantra_text = self.mantra_input.text().strip()

        if self.current_batch_saved_id is not None:
            if silent_unattended:
                return
            confirm = QMessageBox.question(
                self,
                "Batch Already Saved",
                f"This current series was already saved as Batch #{self.current_batch_saved_id}.\n\n"
                "Do you want to save it again as an additional new batch?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if confirm != QMessageBox.StandardButton.Yes:
                return

        existing_id = self.db_manager.find_matching_batch(
            starting_code,
            total_count,
            first_sequence,
            last_sequence,
            mantra_text,
            progression_mode=self.current_progression_mode,
            stride=self.current_stride,
        )
        if existing_id is not None and self.current_batch_saved_id is None:
            if silent_unattended:
                self.current_batch_saved_id = existing_id
                self.status_saved.setText(f"Save Status: Saved (Batch #{existing_id})")
                return
            confirm = QMessageBox.question(
                self,
                "Duplicate Series Detected",
                f"An identical batch already exists in the database (Batch #{existing_id}).\n\n"
                "Do you still wish to save this series as a new batch?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if confirm != QMessageBox.StandardButton.Yes:
                return

        self.save_btn.setEnabled(False)
        self.generate_btn.setEnabled(False)
        self._set_workspace_tabs_locked(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.results_badge.setText("Saving to database...")
        self.header_bar.header_state_badge.setText("Saving...")

        entries_generator = self.table_model.iter_entries()
        self.save_worker = DatabaseSaveWorker(
            db_manager=self.db_manager,
            starting_code=starting_code,
            requested_entries=total_count,
            first_sequence=first_sequence,
            last_sequence=last_sequence,
            entries_data=entries_generator,
            mantra_text=mantra_text,
            progression_mode=self.current_progression_mode,
            stride=self.current_stride,
            parent=self,
        )
        self.save_worker.progress.connect(self._on_save_progress)
        self.save_worker.finished.connect(self._on_save_finished)
        self.save_worker.error.connect(self._on_save_error)
        self.save_worker.start()

    def _on_save_progress(self, saved: int, total: int):
        self.progress_bar.setValue(self._scaled_permille(saved, total))
        self.results_badge.setText(f"Saving ({format_scale_label(saved)}/{format_scale_label(total)})...")

    def _on_save_finished(self, batch_id: int):
        self.save_btn.setEnabled(True)
        self.generate_btn.setEnabled(True)
        self._set_workspace_tabs_locked(False)
        self.progress_bar.setVisible(False)

        total_count = self.table_model.totalRowCount()
        self.current_batch_saved_id = batch_id
        self.status_saved.setText(f"Save Status: Saved (Batch #{batch_id})")
        self.results_badge.setText(f"Saved #{batch_id}")
        self.header_bar.header_state_badge.setText(f"Saved #{batch_id}")
        self.play_save_completion_sound()
        self._maybe_auto_mirror_to_cloud()
        self._refresh_mantra_history()

        if self._shutdown_sequence_active:
            self._schedule_shutdown_grace_period()
            return

        if self.is_auto_running:
            self.auto_cycles_completed += 1
            self.perf_tile_auto.set_value(str(self.auto_cycles_completed))
            try:
                self.db_manager.save_auto_checkpoint(
                    starting_code=self.table_model.get_last_sequence() or "",
                    count=total_count,
                    progression_mode=self.current_progression_mode,
                    stride=self.current_stride,
                    mantra_text=self.mantra_input.text().strip(),
                    cycles_completed=self.auto_cycles_completed,
                    total_generated=total_count * self.auto_cycles_completed,
                )
            except Exception:
                pass
            if self.auto_max_cycles > 0 and self.auto_cycles_completed >= self.auto_max_cycles:
                completed = self.auto_cycles_completed
                self.stop_auto()
                self.results_badge.setText(f"Auto Completed ({completed} cycles)")
                self.status_bar.showMessage(
                    f"Auto Mode finished target of {completed} cycle(s).", 5000
                )
                return
            self.results_badge.setText(f"Auto Cycle #{self.auto_cycles_completed} Saved (#{batch_id})")
            self.status_bar.showMessage(
                f"Auto Mode: Completed Cycle #{self.auto_cycles_completed} (Saved Batch #{batch_id}). Continuing loop...",
                3000,
            )
            QTimer.singleShot(100, self._auto_loop_step)
            return

        mantra_txt = self.mantra_input.text().strip() or "(None)"
        self.show_toast(
            f"Saved Batch #{batch_id}",
            f"{format_scale_label(total_count)} entries persisted · Mantra: {mantra_txt}",
            level="success",
            action_label="View DB",
            action_cb=lambda: self.nav_rail.select_item("database"),
        )

    def _on_save_error(self, err_msg: str):
        if self.is_auto_running:
            self.stop_auto()
        if self._shutdown_sequence_active:
            self.cancel_timed_shutdown(silent=True)
        self.save_btn.setEnabled(True)
        self.generate_btn.setEnabled(True)
        self._set_workspace_tabs_locked(False)
        self.progress_bar.setVisible(False)
        self.results_badge.setText("Save failed")
        self.header_bar.header_state_badge.setText("Save failed")
        QMessageBox.critical(
            self, "Save Failed", f"Database transaction failed and was rolled back:\n{err_msg}"
        )

    def autofill_start_with_latest_sequence(self, silent: bool = False) -> bool:
        """
        Auto-fill Starting Value with the latest sequence entry from current series or DB.
        """
        latest_code: Optional[str] = None
        if self.table_model.totalRowCount() > 0:
            latest_code = self.table_model.get_last_sequence()

        if not latest_code:
            latest_batch = self.db_manager.get_latest_batch()
            if latest_batch:
                latest_code = latest_batch.get("last_sequence")

        if latest_code:
            self.start_input.setText(latest_code)
            self.start_input.setFocus()
            self._update_preview()
            self.status_bar.showMessage(
                f"Starting Value updated to latest sequence: {latest_code}", 4000
            )
            self.results_badge.setText(f"Start: {latest_code}")
            return True

        if not silent:
            QMessageBox.information(
                self,
                "No Sequence Available",
                "No sequence entries are currently available to auto-fill.\n\n"
                "Please generate a series or save a batch to the database first.",
            )
        return False

    # ------------------------------------------------------------------
    # CPU Cores, Auto Mode & Embedded Compute Page Sync
    # ------------------------------------------------------------------

    def _update_cpu_cores_btn_text(self):
        if self.cpu_cores == self.max_system_cores:
            self.cpu_cores_btn.setText(f"CPU Cores: Max ({self.cpu_cores})")
        else:
            self.cpu_cores_btn.setText(f"CPU Cores: {self.cpu_cores}/{self.max_system_cores}")

    def _apply_core_allocation(self, cores: int):
        cores = max(1, min(int(cores), self.max_system_cores))
        self.cpu_cores = cores
        self.db_manager.set_setting("cpu_cores", str(cores))
        self._update_cpu_cores_btn_text()
        self.perf_tile_active.set_value(str(cores))
        self.perf_slider.blockSignals(True)
        self.perf_slider.setValue(cores)
        self.perf_slider.blockSignals(False)
        self.perf_cores_spin.blockSignals(True)
        self.perf_cores_spin.setValue(cores)
        self.perf_cores_spin.blockSignals(False)

    def _on_perf_cores_slider_changed(self, value: int):
        self._apply_core_allocation(value)

    def _on_auto_max_cycles_changed(self, value: int):
        self.auto_max_cycles = max(0, int(value))
        self.db_manager.set_setting("auto_max_cycles", str(self.auto_max_cycles))

    def open_cpu_cores_dialog(self):
        dialog = CpuCoresDialog(self.db_manager, current_cores=self.cpu_cores, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._apply_core_allocation(dialog.selected_cores)
            self.status_bar.showMessage(
                f"CPU configuration updated: Dedicated {self.cpu_cores} core(s) for sequence generation.",
                4000,
            )

    def toggle_auto(self):
        if self.is_auto_running:
            self.stop_auto()
        else:
            self.start_auto()

    def start_auto(self):
        start_val = self.start_input.text().strip()
        if not start_val:
            has_latest = self.autofill_start_with_latest_sequence(silent=True)
            if not has_latest or not self.start_input.text().strip():
                QMessageBox.warning(
                    self,
                    "Starting Value Required",
                    "Please enter a valid Starting Value (e.g. A1A, A1JAVRIP) to start Auto Mode.",
                )
                self.start_input.setFocus()
                return

        self.is_auto_running = True
        self.auto_cycles_completed = 0
        self.auto_btn.setText("⏹ Stop Auto")
        self.auto_btn.setObjectName("DangerButton")
        self.auto_btn.style().unpolish(self.auto_btn)
        self.auto_btn.style().polish(self.auto_btn)
        self.results_badge.setText("Auto Mode: Active")
        self.header_bar.header_state_badge.setText("Auto Loop Active")
        self.status_bar.showMessage(
            "Auto Mode started: Executing continuous 3-step loop (Use Latest -> Generate -> Save)...",
            4000,
        )
        self._auto_loop_step()

    def stop_auto(self):
        self.is_auto_running = False
        try:
            self.db_manager.clear_auto_checkpoint()
        except Exception:
            pass
        self.auto_btn.setText("▶ Auto")
        self.auto_btn.setObjectName("")
        self.auto_btn.style().unpolish(self.auto_btn)
        self.auto_btn.style().polish(self.auto_btn)
        self.results_badge.setText(f"Auto stopped ({self.auto_cycles_completed} cycles)")
        self.header_bar.header_state_badge.setText("Ready")
        self.status_bar.showMessage(
            f"Auto Mode stopped. Completed {self.auto_cycles_completed} continuous generation cycle(s).",
            5000,
        )

    def _auto_loop_step(self):
        if not self.is_auto_running:
            return

        if self.table_model.totalRowCount() > 0 or self.current_batch_saved_id is not None:
            self.autofill_start_with_latest_sequence(silent=True)

        start_val = self.start_input.text().strip()
        if not start_val:
            self.stop_auto()
            QMessageBox.warning(
                self, "Auto Mode Stopped", "Starting Value is empty. Auto Mode stopped."
            )
            return

        self.generate_series()

    # ------------------------------------------------------------------
    # Timed Auto-Save & Safe System Shutdown
    # ------------------------------------------------------------------

    def _on_shutdown_hours_changed(self, value: float) -> None:
        self.shutdown_hours = max(0.01, min(168.0, float(value)))
        try:
            self.db_manager.set_setting("shutdown_hours", f"{self.shutdown_hours:.2f}")
        except Exception:
            pass

    def toggle_timed_shutdown(self) -> None:
        if self._shutdown_timer_active or self._shutdown_sequence_active:
            self.cancel_timed_shutdown()
        else:
            self.start_timed_shutdown()

    def start_timed_shutdown(self, hours: Optional[float] = None) -> None:
        target_hours = float(hours if hours is not None else self.shutdown_hours_spin.value())
        target_hours = max(0.01, min(168.0, target_hours))
        self.shutdown_hours = target_hours
        if abs(self.shutdown_hours_spin.value() - target_hours) > 1e-4:
            self.shutdown_hours_spin.blockSignals(True)
            self.shutdown_hours_spin.setValue(target_hours)
            self.shutdown_hours_spin.blockSignals(False)
        self.db_manager.set_setting("shutdown_hours", f"{target_hours:.2f}")

        self._shutdown_seconds_left = max(1, int(round(target_hours * 3600)))
        self._shutdown_timer_active = True
        self._shutdown_sequence_active = False
        self.shutdown_hours_spin.setEnabled(False)
        self._update_shutdown_timer_ui()
        self._shutdown_tick_timer.start()
        self.show_toast(
            "Shutdown Timer Armed",
            f"Will save unsaved entries and safely power off in {target_hours:g}h ({format_countdown(self._shutdown_seconds_left)}).",
            level="info",
            action_label="Cancel",
            action_cb=self.cancel_timed_shutdown,
        )

    def cancel_timed_shutdown(self, silent: bool = False) -> None:
        was_active = self._shutdown_timer_active or self._shutdown_sequence_active
        self._shutdown_tick_timer.stop()
        self._shutdown_grace_timer.stop()
        self._shutdown_timer_active = False
        self._shutdown_sequence_active = False
        self._shutdown_seconds_left = 0
        self.shutdown_hours_spin.setEnabled(True)
        self._update_shutdown_timer_ui()
        if was_active and not silent:
            self.status_bar.showMessage("Timed system shutdown cancelled.", 4000)
            self.show_toast("Shutdown Cancelled", "Scheduled auto-save & shutdown aborted.", level="warning")

    def _update_shutdown_timer_ui(self) -> None:
        p = get_palette(self.current_theme, self.current_accent)
        if self._shutdown_sequence_active:
            lbl = "Saving before Shutdown..."
            for btn in (getattr(self, "shutdown_timer_btn", None), getattr(self, "perf_shutdown_btn", None)):
                if btn is not None:
                    btn.setText("Abort Shutdown")
                    btn.setObjectName("DangerButton")
                    btn.style().unpolish(btn)
                    btn.style().polish(btn)
                    btn.setIcon(render_svg_icon("power", color="#FFFFFF", size=15))
            if hasattr(self, "perf_tile_shutdown"):
                self.perf_tile_shutdown.set_value(lbl)
        elif self._shutdown_timer_active:
            cd = format_countdown(self._shutdown_seconds_left)
            if hasattr(self, "shutdown_timer_btn"):
                self.shutdown_timer_btn.setText(f"Cancel ({cd})")
                self.shutdown_timer_btn.setObjectName("DangerButton")
                self.shutdown_timer_btn.style().unpolish(self.shutdown_timer_btn)
                self.shutdown_timer_btn.style().polish(self.shutdown_timer_btn)
                self.shutdown_timer_btn.setIcon(render_svg_icon("power", color="#FFFFFF", size=15))
            if hasattr(self, "perf_shutdown_btn"):
                self.perf_shutdown_btn.setText(f"Cancel Shutdown ({cd})")
                self.perf_shutdown_btn.setObjectName("DangerButton")
                self.perf_shutdown_btn.style().unpolish(self.perf_shutdown_btn)
                self.perf_shutdown_btn.style().polish(self.perf_shutdown_btn)
                self.perf_shutdown_btn.setIcon(render_svg_icon("power", color="#FFFFFF", size=15))
            if hasattr(self, "perf_tile_shutdown"):
                self.perf_tile_shutdown.set_value(cd)
        else:
            if hasattr(self, "shutdown_timer_btn"):
                self.shutdown_timer_btn.setText("Auto-Shutdown")
                self.shutdown_timer_btn.setObjectName("")
                self.shutdown_timer_btn.style().unpolish(self.shutdown_timer_btn)
                self.shutdown_timer_btn.style().polish(self.shutdown_timer_btn)
                self.shutdown_timer_btn.setIcon(render_svg_icon("power", color=p["text_primary"], size=15))
            if hasattr(self, "perf_shutdown_btn"):
                self.perf_shutdown_btn.setText("Arm Timed Save && Shutdown")
                self.perf_shutdown_btn.setObjectName("")
                self.perf_shutdown_btn.style().unpolish(self.perf_shutdown_btn)
                self.perf_shutdown_btn.style().polish(self.perf_shutdown_btn)
                self.perf_shutdown_btn.setIcon(render_svg_icon("power", color=p["text_primary"], size=15))
            if hasattr(self, "perf_tile_shutdown"):
                self.perf_tile_shutdown.set_value("Off")

    def _on_shutdown_tick(self) -> None:
        if not self._shutdown_timer_active:
            return
        self._shutdown_seconds_left = max(0, self._shutdown_seconds_left - 1)
        self._update_shutdown_timer_ui()
        if self._shutdown_seconds_left <= 0:
            self._shutdown_tick_timer.stop()
            self._shutdown_timer_active = False
            self._begin_timed_shutdown_sequence()

    def _begin_timed_shutdown_sequence(self) -> None:
        """
        Safely stop future Auto loops, wait for active generation/save workers,
        save any unsaved generated entries to SQLite, flush WAL, and power down.
        """
        self._shutdown_sequence_active = True
        self._update_shutdown_timer_ui()
        if self.is_auto_running:
            self.stop_auto()

        self._persist_count_input()
        try:
            if hasattr(self, "embedded_notes_editor") and self.embedded_notes_editor.document().isModified():
                self._save_embedded_notes()
        except Exception:
            pass

        self.results_badge.setText("Auto-saving before shutdown...")
        self.header_bar.header_state_badge.setText("Preparing Shutdown")
        self._continue_timed_shutdown_after_workers()

    def _continue_timed_shutdown_after_workers(self) -> None:
        if not self._shutdown_sequence_active:
            return

        # Wait without blocking GUI if a generation or save worker is already mid-flight
        if (self.generation_worker and self.generation_worker.isRunning()) or (
            self.save_worker and self.save_worker.isRunning()
        ):
            QTimer.singleShot(150, self._continue_timed_shutdown_after_workers)
            return

        # Persist unsaved series silently (never block on duplicate/confirm modal popups)
        if self.table_model.totalRowCount() > 0 and self.current_batch_saved_id is None:
            self.save_to_database(silent_unattended=True)
            if self.save_worker and self.save_worker.isRunning():
                return

        self._schedule_shutdown_grace_period()

    def _schedule_shutdown_grace_period(self, grace_ms: int = 5000) -> None:
        if not self._shutdown_sequence_active:
            return

        if self.cloud_backup_worker and self.cloud_backup_worker.isRunning():
            QTimer.singleShot(150, lambda: self._schedule_shutdown_grace_period(grace_ms))
            return

        self.db_manager.flush_wal()
        self.results_badge.setText("Saved cleanly · Shutting down...")
        self.header_bar.header_state_badge.setText("Shutting Down")
        self.show_toast(
            "Saved & Shutting Down",
            "All unsaved entries persisted safely to database. System shutdown in 5 seconds.",
            level="warning",
            action_label="Cancel",
            action_cb=self.cancel_timed_shutdown,
            duration_ms=grace_ms,
        )
        self._shutdown_grace_timer.start(grace_ms)

    def _finalize_system_shutdown(self) -> None:
        if not self._shutdown_sequence_active:
            return
        self._shutdown_sequence_active = False
        self._shutdown_timer_active = False
        self.db_manager.flush_wal()
        try:
            self._shutdown_executor()
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Shutdown Failed",
                f"Database entries were saved safely, but system shutdown failed:\n{exc}",
            )
            self._update_shutdown_timer_ui()
            return
        self.close()

    def _init_tray_icon(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon = None
            return
        icon = self.windowIcon()
        if icon.isNull():
            ico_path = resolve_asset_file("app_icon.ico")
            png_path = resolve_asset_file("app_icon.png")
            if ico_path:
                icon = QIcon(ico_path)
            elif png_path:
                icon = QIcon(png_path)
        tray = QSystemTrayIcon(icon, self)
        tray.setToolTip(f"{APP_NAME} v{APP_VERSION}")
        menu = QMenu(self)
        show_act = QAction("Show Window", self)
        show_act.triggered.connect(self.restore_from_tray)
        menu.addAction(show_act)
        stop_auto_act = QAction("Stop Auto Mode", self)
        stop_auto_act.triggered.connect(self.stop_auto)
        menu.addAction(stop_auto_act)
        menu.addSeparator()
        quit_act = QAction("Quit", self)
        quit_act.triggered.connect(self.close)
        menu.addAction(quit_act)
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        self.tray_icon = tray

    def _on_tray_activated(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.restore_from_tray()

    def minimize_to_tray(self) -> None:
        if self.tray_icon is not None:
            self.tray_icon.show()
            self.hide()
            self.tray_icon.showMessage(
                APP_NAME,
                "Running in the background. Double-click the tray icon to restore.",
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )
        else:
            self.showMinimized()
            self.show_toast("Minimized", "System tray unavailable in current display environment.", level="info")

    def restore_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        if self.tray_icon is not None:
            self.tray_icon.hide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "toast_manager"):
            self.toast_manager.reposition()

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_titlebar_theme(self, self.current_theme)
        if hasattr(self, "toast_manager"):
            self.toast_manager.reposition()

    def closeEvent(self, event):
        self._shutdown_tick_timer.stop()
        self._shutdown_grace_timer.stop()
        self._shutdown_timer_active = False
        self._shutdown_sequence_active = False
        self._persist_count_input()
        self._persist_workspace_session()
        if self.is_auto_running:
            self.stop_auto()
        if self.hydration_worker and self.hydration_worker.isRunning():
            self.hydration_worker.wait(1000)
        if self.generation_worker and self.generation_worker.isRunning():
            self.generation_worker.cancel()
            self.generation_worker.wait(1000)
        if self.save_worker and self.save_worker.isRunning():
            self.save_worker.wait(2000)
        if self.export_worker and self.export_worker.isRunning():
            self.export_worker.cancel()
            self.export_worker.wait(1500)
        if self.db_stats_worker and self.db_stats_worker.isRunning():
            self.db_stats_worker.wait(1000)
        if self.release_worker and self.release_worker.isRunning():
            self.release_worker.wait(1000)
        if hasattr(self, "about_updater_widget"):
            self.about_updater_widget.stop_workers()
        if self.hw_worker and self.hw_worker.isRunning():
            self.hw_worker.stop()
            self.hw_worker.wait(1200)
        if self.bench_worker and self.bench_worker.isRunning():
            self.bench_worker.wait(1000)
        if self.audit_worker and self.audit_worker.isRunning():
            self.audit_worker.wait(1000)
        if self.cloud_backup_worker and self.cloud_backup_worker.isRunning():
            self.cloud_backup_worker.wait(2000)
        if self.tray_icon is not None:
            self.tray_icon.hide()
        super().closeEvent(event)

    def _start_async_hydration(self) -> None:
        self.header_bar.header_state_badge.setText("Loading DB...")
        self.hydration_worker = StartupHydrationWorker(self.db_manager, parent=self)
        self.hydration_worker.finished.connect(self._on_async_hydration_ready)
        self.hydration_worker.start()

    def _on_async_hydration_ready(self, payload: Dict[str, Any]) -> None:
        try:
            batch = payload.get("batch")
            codes = payload.get("codes")
            notes = payload.get("notes") or ""
            if hasattr(self, "embedded_notes_editor") and not self.embedded_notes_editor.document().isModified():
                self.embedded_notes_editor.blockSignals(True)
                self.embedded_notes_editor.setPlainText(notes)
                self.embedded_notes_editor.blockSignals(False)
                self._update_embedded_notes_stats()
                self.notes_page_badge.setText("Saved in DB")

            if batch and codes:
                self._apply_loaded_batch_to_ui(batch, codes, preserve_user_count=True)
            else:
                self.header_bar.header_state_badge.setText("Ready")
            self._check_startup_checkpoint(payload.get("checkpoint"))
        except Exception:
            self.header_bar.header_state_badge.setText("Ready")

    # ------------------------------------------------------------------
    # Database Operations & Embedded DB/Notes Views
    # ------------------------------------------------------------------

    def _apply_loaded_batch_to_ui(
        self,
        batch: Dict[str, Any],
        codes: List[str],
        preserve_user_count: bool = False,
    ) -> None:
        batch_id = int(batch["id"])
        b_mode = batch.get("progression_mode") or "alpha_bijective"
        b_stride = max(1, int(batch.get("stride") or 1))
        self.current_progression_mode = b_mode
        self.current_stride = b_stride
        if hasattr(self, "mode_combo"):
            idx_m = self.mode_combo.findData(b_mode)
            if idx_m >= 0:
                self.mode_combo.blockSignals(True)
                self.mode_combo.setCurrentIndex(idx_m)
                self.mode_combo.blockSignals(False)
        if hasattr(self, "stride_spin"):
            self.stride_spin.blockSignals(True)
            self.stride_spin.setValue(b_stride)
            self.stride_spin.blockSignals(False)

        self.table_model.set_format_context(
            template=None if self.current_expression_template == DEFAULT_EXPRESSION_TEMPLATE else self.current_expression_template,
            mantra=batch.get("mantra_text") or self.mantra_input.text().strip(),
            stride=b_stride,
            mode=b_mode,
        )
        self.table_model.set_codes(codes)

        self.start_input.blockSignals(True)
        self.start_input.setText(batch["starting_code"])
        self.start_input.blockSignals(False)

        total_entries = max(1, int(batch["requested_entries"]))
        has_saved_pref = bool(self.db_manager.get_setting("last_entries_count", default="").strip())
        if not (preserve_user_count and has_saved_pref):
            self.count_input.blockSignals(True)
            self.count_input.setValue(total_entries)
            self.count_input.blockSignals(False)
            self.count_scale_lbl.setText(format_scale_label(total_entries))

        if batch.get("mantra_text"):
            self.mantra_input.blockSignals(True)
            self.mantra_input.setText(batch["mantra_text"])
            self.mantra_input.blockSignals(False)

        self.current_batch_saved_id = batch_id
        scale_disp = format_scale_label(total_entries)
        last_seq = batch["last_sequence"]

        self.tile_entries.set_value(scale_disp)
        self.tile_latest.set_value(
            (last_seq[:14] + "…" + last_seq[-10:]) if len(last_seq) > 28 else last_seq
        )
        self.tile_latest.value_lbl.setToolTip(last_seq)
        self.status_count.setText(f"Entries: {scale_disp}")
        self.status_start.setText(f"Start: {batch['starting_code']}")
        self.status_last.setText(
            f"Last: {(last_seq[:18] + '…') if len(last_seq) > 24 else last_seq}"
        )
        self.status_saved.setText(f"Save Status: Saved (Batch #{batch_id})")
        self.results_badge.setText(f"Loaded Batch #{batch_id}")
        self.header_bar.header_state_badge.setText(f"Loaded #{batch_id}")

        self._update_preview()

    def load_batch_by_id(self, batch_id: int) -> bool:
        try:
            target_mgr = self.db_manager
            batch = target_mgr.get_batch_by_id(batch_id)
            if not batch:
                found = self.db_manager.find_batch_in_any_shard(batch_id)
                if not found:
                    return False
                batch, shard_path = found
                target_mgr = DatabaseManager(db_path=shard_path, is_shard=True)

            codes = target_mgr.load_batch_codes(batch_id)
            if not codes:
                return False

            self._apply_loaded_batch_to_ui(batch, codes)
            return True
        except Exception as exc:
            QMessageBox.critical(
                self, "Load Error", f"Could not load batch #{batch_id} from database:\n{exc}"
            )
            return False

    def _load_existing_database_state(self) -> bool:
        try:
            latest_batch = self.db_manager.get_latest_batch()
            if not latest_batch:
                return False
            codes = self.db_manager.load_batch_codes(latest_batch["id"])
            if not codes:
                return False
            self._apply_loaded_batch_to_ui(latest_batch, codes, preserve_user_count=True)
            return True
        except Exception:
            return False

    def _get_embedded_target_db_manager(self) -> DatabaseManager:
        if self._db_selected_path and self._db_selected_path != self.db_manager.db_path:
            return DatabaseManager(db_path=self._db_selected_path, is_shard=True)
        return self.db_manager

    def _on_embedded_db_shard_changed(self, index: int) -> None:
        self._db_selected_path = self.embedded_db_shard_combo.itemData(index)
        self._db_current_page = 0
        self._refresh_embedded_database_page()

    def _on_embedded_db_filter_changed(self) -> None:
        self._db_search_timer.stop()
        self._db_current_page = 0
        self._refresh_embedded_database_page()

    def _on_embedded_db_prev(self) -> None:
        if self._db_current_page > 0:
            self._db_current_page -= 1
            self._refresh_embedded_database_page()

    def _on_embedded_db_next(self) -> None:
        if self._db_current_page + 1 < self._db_total_pages:
            self._db_current_page += 1
            self._refresh_embedded_database_page()

    def _get_embedded_selected_batch(self) -> Optional[Dict[str, Any]]:
        sel = self.embedded_db_table.selectionModel().selectedRows()
        if not sel:
            return None
        return self._embedded_db_model.get_batch_at(sel[0].row())

    def _inspect_embedded_selected(self) -> None:
        batch = self._get_embedded_selected_batch()
        if not batch:
            QMessageBox.information(self, "No Batch Selected", "Select a batch row to inspect.")
            return
        detail = BatchDetailWindow(batch, self._get_embedded_target_db_manager(), parent=self)
        detail.exec()

    def _load_embedded_selected(self) -> None:
        batch = self._get_embedded_selected_batch()
        if not batch:
            QMessageBox.information(self, "No Batch Selected", "Select a batch row to load.")
            return
        if self.load_batch_by_id(batch["id"]):
            self.nav_rail.select_item("generator")

    def _delete_embedded_selected(self) -> None:
        batch = self._get_embedded_selected_batch()
        if not batch:
            QMessageBox.information(self, "No Batch Selected", "Select a batch row to delete.")
            return
        confirm = QMessageBox.question(
            self,
            "Delete Batch",
            f"Permanently delete Batch #{batch['id']} ({batch.get('starting_code', '')})?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        if self._get_embedded_target_db_manager().delete_batch(batch["id"]):
            self._refresh_embedded_database_page()

    def _refresh_embedded_database_page(self) -> None:
        if self.db_stats_worker and self.db_stats_worker.isRunning():
            return
        self.db_page_badge.setText("Loading...")
        self.db_stats_worker = DatabaseStatsWorker(
            self.db_manager,
            target_db_path=self._db_selected_path,
            search_term=self.embedded_db_search.text(),
            sort_by=self.embedded_db_sort.currentData() or "date_desc",
            limit=self._db_page_size,
            offset=self._db_current_page * self._db_page_size,
            parent=self,
        )
        self.db_stats_worker.finished.connect(self._on_embedded_db_stats_ready)
        self.db_stats_worker.error.connect(lambda err: self.db_page_badge.setText(f"Error: {err}"))
        self.db_stats_worker.start()

    def _on_embedded_db_stats_ready(self, payload: Dict[str, Any]) -> None:
        stats = payload.get("stats", {})
        recent = payload.get("recent_batches", [])
        filtered_count = payload.get("filtered_count", len(recent))

        active_bytes = stats.get("active_size_bytes", 0)
        self.db_tile_active_size.set_value(_fmt_size(active_bytes))
        self.db_tile_active_batches.set_value(f"{stats.get('active_batches', 0):,}")
        self.db_tile_chunks.set_value(f"{stats.get('chunk_count', 0):,}")
        self.db_tile_total_entries.set_value(format_scale_label(stats.get("active_entries", 0)))

        # Update storage quota bar against configured Auto-Split MB limit
        split_cfg = stats.get("split_cfg", {})
        max_mb = max(1, int(split_cfg.get("chunk_max_mb", DatabaseManager.DEFAULT_CHUNK_MAX_MB)))
        pct = min(100, int((active_bytes / (max_mb * 1024 * 1024)) * 100))
        self.db_quota_bar.setValue(pct)
        self.db_quota_bar.setFormat(f"{_fmt_size(active_bytes)} / {max_mb} MB chunk threshold ({pct}%)")

        # Refresh shard dropdown without recursion
        shards = stats.get("shards", [])
        self.embedded_db_shard_combo.blockSignals(True)
        prev_path = self._db_selected_path
        self.embedded_db_shard_combo.clear()
        self.embedded_db_shard_combo.addItem(f"Active Database ({_fmt_size(active_bytes)})", None)
        sel_idx = 0
        for s in shards:
            if not s.get("exists"):
                continue
            label = f"Chunk #{s['id']}: #{s['min_batch_id']:,}–#{s['max_batch_id']:,} ({_fmt_size(s['file_size_bytes'])})"
            self.embedded_db_shard_combo.addItem(label, s["resolved_path"])
            if prev_path == s["resolved_path"]:
                sel_idx = self.embedded_db_shard_combo.count() - 1
        self.embedded_db_shard_combo.setCurrentIndex(sel_idx)
        self.embedded_db_shard_combo.blockSignals(False)

        self._db_total_batches = filtered_count
        self._db_total_pages = max(1, (filtered_count + self._db_page_size - 1) // self._db_page_size)
        if self._db_current_page >= self._db_total_pages:
            self._db_current_page = self._db_total_pages - 1

        self.db_page_lbl.setText(
            f"Page {self._db_current_page + 1} of {self._db_total_pages} ({filtered_count:,} matches)"
        )
        self.db_prev_btn.setEnabled(self._db_current_page > 0)
        self.db_next_btn.setEnabled(self._db_current_page + 1 < self._db_total_pages)

        self._embedded_db_model.set_batches(recent)
        self.db_page_badge.setText(f"{len(recent)} shown")

    def _on_embedded_batch_double_clicked(self, index: QModelIndex) -> None:
        batch = self._embedded_db_model.get_batch_at(index.row())
        if batch and self.load_batch_by_id(batch["id"]):
            self.nav_rail.select_item("generator")

    def _open_chunks_dialog_from_page(self) -> None:
        dlg = DbChunksDialog(self.db_manager, parent=self)
        dlg.exec()
        self._refresh_embedded_database_page()

    def _load_embedded_notes(self) -> None:
        saved = self.db_manager.get_notes()
        self.embedded_notes_editor.blockSignals(True)
        self.embedded_notes_editor.setPlainText(saved)
        self.embedded_notes_editor.blockSignals(False)
        self.notes_page_badge.setText("Saved")
        self._update_embedded_notes_stats()

    def _on_embedded_notes_changed(self) -> None:
        self.notes_page_badge.setText("Unsaved Changes")
        self._update_embedded_notes_stats()

    def _update_embedded_notes_stats(self) -> None:
        txt = self.embedded_notes_editor.toPlainText()
        words = len(txt.split()) if txt.strip() else 0
        self.embedded_notes_stats.setText(f"{len(txt):,} characters | {words:,} words")

    def _save_embedded_notes(self) -> None:
        txt = self.embedded_notes_editor.toPlainText()
        self.db_manager.save_notes(txt)
        self.notes_page_badge.setText("Saved to DB")
        if self.notes_window is not None and not self.notes_window._is_modified:
            self.notes_window._load_saved_notes()
        self.status_bar.showMessage("Workspace notes saved to SQLite database.", 3000)

    def _export_embedded_notes(self) -> None:
        default_name = f"workspace_notes_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Notes to TXT", default_name, "Text Files (*.txt);;All Files (*.*)"
        )
        if not file_path:
            return
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(self.embedded_notes_editor.toPlainText())
            self.show_toast(
                "Notes Exported",
                f"Saved to {os.path.basename(file_path)}",
                level="success",
                action_label="Open Folder",
                action_cb=lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(file_path))),
            )
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", f"Could not write notes file:\n{exc}")

    def check_for_updates(self) -> None:
        """Check GitHub Releases asynchronously via shared ReleaseUpdateWidget."""
        if hasattr(self, "about_updater_widget"):
            self.about_updater_widget.check_for_updates()

    def open_database_viewer(self):
        db_win = DatabaseWindow(self.db_manager, parent=self)
        db_win.batch_loaded.connect(self.load_batch_by_id)
        db_win.exec()

    def open_cloud_sync_dialog(self):
        """
        Open Cloud Backup & Import dialog (OneDrive, Google Drive, Dropbox, Share URL).
        """
        dlg = CloudSyncDialog(self.db_manager, parent=self)
        dlg.exec()
        if dlg.import_performed:
            saved_mantra = self.db_manager.get_setting("mantra_text", default="")
            self.mantra_input.setText(saved_mantra)
            self._refresh_embedded_database_page()
            self._load_existing_database_state()

    def _maybe_auto_mirror_to_cloud(self) -> None:
        """
        Quietly mirror the active database to the user's configured cloud folder
        when auto-backup is enabled (throttled in rapid Auto Mode loops).
        """
        try:
            if self.db_manager.get_setting("cloud_auto_backup", default="0") != "1":
                return
            cloud_folder = self.db_manager.get_setting("cloud_backup_folder", default="").strip()
            if not cloud_folder:
                return
            now = time.monotonic()
            if self.is_auto_running and (now - self._last_cloud_mirror_time < 10.0):
                return
            if self.cloud_backup_worker and self.cloud_backup_worker.isRunning():
                return
            os.makedirs(cloud_folder, exist_ok=True)
            dest_file = os.path.join(cloud_folder, "series_database_latest_cloud_mirror.sqlite3")
            self._last_cloud_mirror_time = now
            self.cloud_backup_worker = CloudBackupWorker(
                db_manager=self.db_manager,
                dest_file=dest_file,
                include_chunks=False,
                parent=self,
            )
            self.cloud_backup_worker.finished.connect(
                lambda _res: self.status_db_path.setText(f"Cloud synced: {os.path.basename(cloud_folder)}")
            )
            self.cloud_backup_worker.start()
        except Exception:
            pass

    def backup_database(self):
        default_name = f"series_database_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.sqlite3"
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Database Backup to User Specified Location",
            default_name,
            "SQLite Database (*.sqlite3 *.db);;All Files (*.*)",
        )
        if not file_path:
            return

        try:
            self.db_manager.backup_database(file_path)
            size_bytes = os.path.getsize(file_path)
            size_kb = size_bytes / 1024
            size_str = f"{size_kb / 1024:.2f} MB" if size_kb >= 1024 else f"{size_kb:.1f} KB"
            self.status_db_path.setText(f"DB: Backed up to {os.path.basename(file_path)}")
            self.show_toast(
                "Database Backup Successful",
                f"{os.path.basename(file_path)} ({size_str})",
                level="success",
                action_label="Open Folder",
                action_cb=lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(file_path))),
            )
        except Exception as exc:
            QMessageBox.critical(
                self, "Backup Failed", f"Could not create database backup:\n{exc}"
            )

    def import_database(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Database File to Import",
            "",
            "SQLite Database (*.sqlite3 *.db *.bak);;All Files (*.*)",
        )
        if not file_path:
            return

        is_valid, err_msg, info = self.db_manager.validate_database_file(file_path)
        if not is_valid:
            QMessageBox.critical(
                self, "Invalid Database File", f"The selected file cannot be imported:\n\n{err_msg}"
            )
            return

        dialog = ImportDatabaseDialog(self.db_manager, file_path, info, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            saved_mantra = self.db_manager.get_setting("mantra_text", default="")
            self.mantra_input.setText(saved_mantra)
            self.status_db_path.setText(f"DB: Imported {os.path.basename(file_path)}")
            if self.table_model.totalRowCount() > 0:
                first_seq = self.table_model.get_first_sequence() or ""
                last_seq = self.table_model.get_last_sequence() or ""
                start_code = self.start_input.text().strip().upper()
                tot = self.table_model.totalRowCount()
                matching_id = self.db_manager.find_matching_batch(
                    start_code, tot, first_seq, last_seq, self.mantra_input.text().strip()
                )
                if matching_id is not None:
                    self.current_batch_saved_id = matching_id
                    self.status_saved.setText(f"Save Status: Saved (Batch #{matching_id})")

    def open_about_dialog(self):
        dialog = AboutDialog(parent=self)
        dialog.exec()

    def _open_full_docs_direct(self):
        doc_dlg = DocumentationDialog(parent=self)
        doc_dlg.exec()

    def open_notes_window(self):
        if self.notes_window is None:
            self.notes_window = NotesWindow(self.db_manager, parent=self)
            self.notes_window.notes_saved.connect(lambda _txt: self._load_embedded_notes())
        self.notes_window.show()
        self.notes_window.raise_()
        self.notes_window.activateWindow()

    def clear_all(self):
        saved_mantra = self.db_manager.get_setting("mantra_text", default="")
        self.mantra_input.setText(saved_mantra)
        self.start_input.clear()
        self.count_input.setValue(1000)
        self.table_model.clear()
        self.current_batch_saved_id = None

        self.tile_entries.set_value("0")
        self.tile_latest.set_value("None")
        self.status_count.setText("Entries: 0")
        self.status_start.setText("Start: None")
        self.status_last.setText("Last: None")
        self.status_saved.setText("Save Status: Not saved")
        self.results_badge.setText("Cleared")
        self.header_bar.header_state_badge.setText("Ready")
        self._update_preview()
        self.start_input.setFocus()

    # ------------------------------------------------------------------
    # Clipboard & Non-Blocking Full Exports
    # ------------------------------------------------------------------

    def copy_rows(self):
        total = self.table_model.totalRowCount()
        if total == 0:
            self.show_toast("Nothing to Copy", "Generate a series first.", level="warning")
            return

        selected = self.table_view.selectionModel().selectedIndexes()
        fmt = str(self.copy_format_combo.currentData() or "tsv") if hasattr(self, "copy_format_combo") else "tsv"
        text = self.table_model.format_clipboard_rows(selected, copy_fmt=fmt)
        if not text:
            self.show_toast("Nothing to Copy", "No rows available to copy.", level="warning")
            return

        QGuiApplication.clipboard().setText(text)
        copied_rows = len(text.splitlines())
        self.results_badge.setText(f"Copied {copied_rows:,} rows ({fmt.upper()})")
        self.show_toast(
            "Copied to Clipboard",
            f"Copied {copied_rows:,} row(s) as {fmt.upper()}.",
            level="success",
            duration_ms=2800,
        )

    def _start_background_export(
        self,
        file_path: str,
        fmt: str,
        start_k: int = 1,
        end_k: Optional[int] = None,
        compress_gzip: bool = False,
        split_max_rows: int = 0,
        write_sha256: bool = False,
    ) -> None:
        total_series = self.table_model.totalRowCount()
        if end_k is not None:
            k1 = max(1, int(start_k))
            k2 = min(total_series, int(end_k))
            export_total = max(0, k2 - k1 + 1)
            entries_iter = self.table_model.iter_entries_slice(k1, k2)
        else:
            export_total = total_series
            entries_iter = self.table_model.iter_entries()

        start_val = self.table_model.get_starting_code() or "series"
        mantra = self.mantra_input.text().strip()

        self.export_txt_btn.setEnabled(False)
        self.export_csv_btn.setEnabled(False)
        self.export_jsonl_btn.setEnabled(False)
        if hasattr(self, "export_range_btn"):
            self.export_range_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.cancel_worker_btn.setVisible(True)
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.results_badge.setText(f"Exporting {fmt.upper()}...")

        self.export_worker = SeriesExportWorker(
            entries_iter=entries_iter,
            total=export_total,
            start_val=start_val,
            mantra=mantra,
            file_path=file_path,
            fmt=fmt,
            compress_gzip=compress_gzip,
            split_max_rows=split_max_rows,
            write_sha256=write_sha256,
            parent=self,
        )
        self.export_worker.progress.connect(
            lambda cur, tot: self.progress_bar.setValue(self._scaled_permille(cur, tot))
        )
        self.export_worker.finished.connect(self._on_export_finished)
        self.export_worker.error.connect(self._on_export_error)
        self.export_worker.start()

    def _on_export_finished(self, written: int, file_path: str, fmt: str) -> None:
        self.export_txt_btn.setEnabled(True)
        self.export_csv_btn.setEnabled(True)
        self.export_jsonl_btn.setEnabled(True)
        if hasattr(self, "export_range_btn"):
            self.export_range_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.cancel_worker_btn.setVisible(False)
        self.results_badge.setText(f"Exported {written:,} rows")
        self.show_toast(
            f"{fmt.upper()} Export Succeeded",
            f"Saved {written:,} entries to {os.path.basename(file_path)}",
            level="success",
            action_label="Open Folder",
            action_cb=lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(file_path))),
        )

    def _on_export_error(self, err_msg: str) -> None:
        self.export_txt_btn.setEnabled(True)
        self.export_csv_btn.setEnabled(True)
        self.export_jsonl_btn.setEnabled(True)
        if hasattr(self, "export_range_btn"):
            self.export_range_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.cancel_worker_btn.setVisible(False)
        self.results_badge.setText("Export failed")
        QMessageBox.critical(self, "Export Failed", f"Could not export file:\n{err_msg}")

    def export_range(self):
        total = self.table_model.totalRowCount()
        if total == 0:
            self.show_toast("Nothing to Export", "Generate a series first.", level="warning")
            return
        dlg = RangeExportDialog(
            total,
            formats=("txt", "csv", "jsonl", "sql", "html"),
            db_manager=self.db_manager,
            parent=self,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        fmt = dlg.selected_format
        gz_ext = ".gz" if dlg.compress_gzip else ""
        ext_map = {
            "txt": ("Text Files (*.txt *.txt.gz);;All Files (*.*)", "Export Range to TXT"),
            "csv": ("CSV Files (*.csv *.csv.gz);;All Files (*.*)", "Export Range to CSV"),
            "jsonl": ("JSON Lines (*.jsonl *.jsonl.gz);;All Files (*.*)", "Export Range to JSONL"),
            "sql": ("SQL Script (*.sql *.sql.gz);;All Files (*.*)", "Export Range to SQL"),
            "html": ("HTML Report (*.html *.html.gz);;All Files (*.*)", "Export Range to HTML"),
        }
        filter_str, title = ext_map.get(fmt, ("All Files (*.*)", "Export Range"))
        start_val = self.table_model.get_starting_code() or "series"
        default_name = f"series_{start_val}_slice_{dlg.selected_start}_{dlg.selected_end}.{fmt}{gz_ext}"
        file_path, _ = QFileDialog.getSaveFileName(self, title, default_name, filter_str)
        if not file_path:
            return
        self._start_background_export(
            file_path,
            fmt=fmt,
            start_k=dlg.selected_start,
            end_k=dlg.selected_end,
            compress_gzip=dlg.compress_gzip,
            split_max_rows=dlg.split_max_rows,
            write_sha256=dlg.write_sha256,
        )

    def export_txt(self):
        total = self.table_model.totalRowCount()
        if total == 0:
            self.show_toast("Nothing to Export", "Generate a series first.", level="warning")
            return

        start_val = self.table_model.get_starting_code() or "series"
        default_name = f"series_{start_val}_{total}_entries.txt"
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Series to TXT", default_name, "Text Files (*.txt);;All Files (*.*)"
        )
        if not file_path:
            return
        self._start_background_export(file_path, fmt="txt")

    def export_csv(self):
        total = self.table_model.totalRowCount()
        if total == 0:
            self.show_toast("Nothing to Export", "Generate a series first.", level="warning")
            return

        start_val = self.table_model.get_starting_code() or "series"
        default_name = f"series_{start_val}_{total}_entries.csv"
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Series to CSV", default_name, "CSV Files (*.csv);;All Files (*.*)"
        )
        if not file_path:
            return
        self._start_background_export(file_path, fmt="csv")

    def export_jsonl(self):
        total = self.table_model.totalRowCount()
        if total == 0:
            self.show_toast("Nothing to Export", "Generate a series first.", level="warning")
            return

        start_val = self.table_model.get_starting_code() or "series"
        default_name = f"series_{start_val}_{total}_entries.jsonl"
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Series to JSONL", default_name, "JSON Lines (*.jsonl);;All Files (*.*)"
        )
        if not file_path:
            return
        self._start_background_export(file_path, fmt="jsonl")
