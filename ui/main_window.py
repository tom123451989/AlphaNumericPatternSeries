"""
Main Window for AlphaNumeric Pattern Series Generator.

Windows 11 Fluent-inspired desktop interface for:
- Entering persistent Mantra or Document Text
- Entering starting values and requested counts
- Dynamic live preview of exact mathematical expressions
- High-performance background generation of up to 10,000,000 series entries
- Two-column spreadsheet-style table displaying latest 50 entries with instant virtual scrolling
- SQLite database persistence with duplicate save protection and mantra association
- Dedicated database viewer and batch inspection
- Full clipboard copying and UTF-8 TXT/CSV exporting
- Light, Dark, and Windows System theme support
"""

import csv
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from typing import Any, List, Optional
from PySide6.QtCore import Qt, QModelIndex, QTimer
from PySide6.QtGui import QFont, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from core.expression_formatter import format_expression
from core.sequence_generator import (
    MAX_ENTRIES_LIMIT,
    generate_sequence_codes,
    split_start_code,
)
from database.database_manager import DatabaseManager
from ui.about_dialog import AboutDialog, resolve_asset_file
from ui.cpu_cores_dialog import CpuCoresDialog
from ui.database_window import DatabaseWindow
from ui.import_dialog import ImportDatabaseDialog
from ui.notes_window import NotesWindow
from ui.styles import get_stylesheet
from ui.table_models import SpreadsheetTableModel
from ui.workers import DatabaseSaveWorker, GenerationWorker


class MainWindow(QMainWindow):
    """
    Main application window.
    """

    def __init__(self, db_manager: Optional[DatabaseManager] = None):
        super().__init__()
        self.db_manager = db_manager or DatabaseManager()

        self.setWindowTitle("AlphaNumeric Pattern Series Generator")
        self.resize(1180, 840)
        self.setMinimumSize(880, 680)

        # State tracking
        self.current_theme = "light"
        self.current_batch_saved_id: Optional[int] = None
        self.generation_worker: Optional[GenerationWorker] = None
        self.save_worker: Optional[DatabaseSaveWorker] = None
        self.notes_window: Optional[NotesWindow] = None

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

        # Completion sound preference & anti-spam cooldown for Auto Mode
        self.sound_enabled: bool = (
            self.db_manager.get_setting("save_sound_enabled", default="1") != "0"
        )
        self._last_sound_time: float = 0.0

        self.table_model = SpreadsheetTableModel(self)

        self._init_ui()
        self._set_theme("light")
        self._update_preview()
        self._load_existing_database_state()

        # Keyboard shortcuts
        QShortcut(QKeySequence("Ctrl+C"), self, self._on_copy_shortcut)
        QShortcut(QKeySequence("Return"), self, self._on_return_pressed)

    def _init_ui(self):
        # Central widget
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(20, 16, 20, 14)
        main_layout.setSpacing(12)

        # 1. Header Section
        header_card = QFrame()
        header_card.setObjectName("CardFrame")
        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(18, 12, 18, 12)

        header_text_col = QVBoxLayout()
        header_text_col.setSpacing(3)
        title_label = QLabel("AlphaNumeric Pattern Series Generator")
        title_label.setObjectName("HeaderTitle")
        subtitle_label = QLabel(
            "Generate, format, manage and store alphanumeric mathematical sequences."
        )
        subtitle_label.setObjectName("HeaderSubtitle")
        header_text_col.addWidget(title_label)
        header_text_col.addWidget(subtitle_label)
        header_layout.addLayout(header_text_col)

        header_layout.addStretch()

        # Theme selector in header
        theme_box = QHBoxLayout()
        theme_box.setSpacing(6)
        theme_lbl = QLabel("Theme:")
        theme_lbl.setObjectName("SectionHeader")
        theme_box.addWidget(theme_lbl)

        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Light", "light")
        self.theme_combo.addItem("Dark", "dark")
        self.theme_combo.addItem("Windows System", "system")
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        theme_box.addWidget(self.theme_combo)

        self.sound_btn = QPushButton()
        self._update_sound_btn_text()
        self.sound_btn.setToolTip("Toggle completion sound when saving generated series to the database")
        self.sound_btn.clicked.connect(self.toggle_sound)
        theme_box.addWidget(self.sound_btn)

        self.about_btn = QPushButton("ℹ About")
        self.about_btn.setToolTip("View App Details, How to Use Guide, Developer Info & Complete Documentation")
        self.about_btn.clicked.connect(self.open_about_dialog)
        theme_box.addWidget(self.about_btn)

        header_layout.addLayout(theme_box)

        main_layout.addWidget(header_card)

        # 2. Input Section Card
        input_card = QFrame()
        input_card.setObjectName("CardFrame")
        input_layout = QVBoxLayout(input_card)
        input_layout.setContentsMargins(18, 14, 18, 14)
        input_layout.setSpacing(10)

        # 2A. Mantra or Doc Text row (positioned just above Starting Value with matching size)
        mantra_row = QHBoxLayout()
        mantra_row.setSpacing(16)

        mantra_col = QVBoxLayout()
        mantra_col.setSpacing(4)
        mantra_lbl = QLabel("Mantra or Doc Text:")
        mantra_lbl.setObjectName("SectionHeader")
        mantra_hint = QLabel("Enter alphanumeric text (persisted across sessions & saved with batches)")
        mantra_hint.setObjectName("HeaderSubtitle")
        self.mantra_input = QLineEdit()
        self.mantra_input.setPlaceholderText("Enter alphanumeric mantra or document text...")
        # Load persistent value from database settings
        saved_mantra = self.db_manager.get_setting("mantra_text", default="")
        self.mantra_input.setText(saved_mantra)
        self.mantra_input.textChanged.connect(self._on_mantra_text_changed)
        mantra_col.addWidget(mantra_lbl)
        mantra_col.addWidget(self.mantra_input)
        mantra_col.addWidget(mantra_hint)
        mantra_row.addLayout(mantra_col, stretch=3)

        mantra_action_col = QVBoxLayout()
        mantra_action_col.setSpacing(4)
        mantra_action_lbl = QLabel("Persistence:")
        mantra_action_lbl.setObjectName("SectionHeader")
        self.save_mantra_btn = QPushButton("Save Mantra")
        self.save_mantra_btn.clicked.connect(self._manual_save_mantra)
        self.mantra_status_lbl = QLabel("Auto-saved to DB")
        self.mantra_status_lbl.setObjectName("HeaderSubtitle")
        mantra_action_col.addWidget(mantra_action_lbl)
        mantra_action_col.addWidget(self.save_mantra_btn)
        mantra_action_col.addWidget(self.mantra_status_lbl)
        mantra_row.addLayout(mantra_action_col, stretch=1)

        input_layout.addLayout(mantra_row)

        # 2B. Starting Value and Number of Entries row
        inputs_row = QHBoxLayout()
        inputs_row.setSpacing(16)

        # Starting Value field
        start_col = QVBoxLayout()
        start_col.setSpacing(4)
        start_lbl = QLabel("Starting Value:")
        start_lbl.setObjectName("SectionHeader")
        start_hint = QLabel("e.g., A1JAVRIP, A1A, A1Z, ABC123XYZ")
        start_hint.setObjectName("HeaderSubtitle")
        self.start_input = QLineEdit()
        self.start_input.setText("A1JAVRIP")
        self.start_input.setPlaceholderText("Enter starting code (e.g. A1JAVRIP)")
        self.start_input.textChanged.connect(self._on_start_value_changed)
        start_col.addWidget(start_lbl)
        start_col.addWidget(self.start_input)
        start_col.addWidget(start_hint)
        inputs_row.addLayout(start_col, stretch=3)

        # Number of Entries field
        count_col = QVBoxLayout()
        count_col.setSpacing(4)
        count_lbl = QLabel("Number of Entries:")
        count_lbl.setObjectName("SectionHeader")
        count_hint = QLabel(f"Up to {MAX_ENTRIES_LIMIT:,} entries")
        count_hint.setObjectName("HeaderSubtitle")
        self.count_input = QSpinBox()
        self.count_input.setRange(1, MAX_ENTRIES_LIMIT)
        self.count_input.setValue(1000)
        self.count_input.setSingleStep(100)
        count_col.addWidget(count_lbl)
        count_col.addWidget(self.count_input)
        count_col.addWidget(count_hint)
        inputs_row.addLayout(count_col, stretch=1)

        input_layout.addLayout(inputs_row)

        # 3. Preview Section
        preview_frame = QFrame()
        preview_frame.setObjectName("PreviewCard")
        preview_layout = QVBoxLayout(preview_frame)
        preview_layout.setContentsMargins(12, 8, 12, 8)
        preview_layout.setSpacing(4)

        preview_header_row = QHBoxLayout()
        preview_title = QLabel("OUTPUT PATTERN PREVIEW (First Expression)")
        preview_title.setObjectName("SectionHeader")
        preview_header_row.addWidget(preview_title)
        preview_header_row.addStretch()

        self.preview_badge = QLabel("Live Formula")
        self.preview_badge.setObjectName("BadgeLabel")
        preview_header_row.addWidget(self.preview_badge)
        preview_layout.addLayout(preview_header_row)

        self.preview_text = QLabel()
        self.preview_text.setObjectName("PreviewLabel")
        self.preview_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        preview_layout.addWidget(self.preview_text)

        input_layout.addWidget(preview_frame)

        # 4. Action Buttons Row
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.generate_btn = QPushButton("Generate Series")
        self.generate_btn.setObjectName("PrimaryButton")
        self.generate_btn.setMinimumHeight(38)
        self.generate_btn.clicked.connect(self.generate_series)
        btn_row.addWidget(self.generate_btn)

        self.save_btn = QPushButton("Save Generated Entries to Database")
        self.save_btn.setObjectName("SuccessButton")
        self.save_btn.setMinimumHeight(38)
        self.save_btn.clicked.connect(self.save_to_database)
        btn_row.addWidget(self.save_btn)

        self.autofill_start_btn = QPushButton("Use Latest Sequence as Start")
        self.autofill_start_btn.setMinimumHeight(38)
        self.autofill_start_btn.setToolTip("Auto-fill Starting Value with the latest sequence entry from the current series or database")
        self.autofill_start_btn.clicked.connect(self.autofill_start_with_latest_sequence)
        btn_row.addWidget(self.autofill_start_btn)

        self.view_db_btn = QPushButton("View Saved Database")
        self.view_db_btn.setMinimumHeight(38)
        self.view_db_btn.clicked.connect(self.open_database_viewer)
        btn_row.addWidget(self.view_db_btn)

        self.backup_btn = QPushButton("Backup Database")
        self.backup_btn.setMinimumHeight(38)
        self.backup_btn.setToolTip("Back up the database to a user-specified folder or drive")
        self.backup_btn.clicked.connect(self.backup_database)
        btn_row.addWidget(self.backup_btn)

        self.import_btn = QPushButton("Import Database")
        self.import_btn.setMinimumHeight(38)
        self.import_btn.setToolTip("Import or restore database batches from a backup file")
        self.import_btn.clicked.connect(self.import_database)
        btn_row.addWidget(self.import_btn)

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setMinimumHeight(38)
        self.clear_btn.clicked.connect(self.clear_all)
        btn_row.addWidget(self.clear_btn)

        self.notes_btn = QPushButton("Notes")
        self.notes_btn.setMinimumHeight(38)
        self.notes_btn.setToolTip("Open notepad window for persistent notes and documentation")
        self.notes_btn.clicked.connect(self.open_notes_window)
        btn_row.addWidget(self.notes_btn)

        # CPU Cores Button (just right to Notes button)
        self.cpu_cores_btn = QPushButton()
        self.cpu_cores_btn.setMinimumHeight(38)
        self._update_cpu_cores_btn_text()
        self.cpu_cores_btn.setToolTip("Configure number of CPU cores and threads to use for parallel generation")
        self.cpu_cores_btn.clicked.connect(self.open_cpu_cores_dialog)
        btn_row.addWidget(self.cpu_cores_btn)

        # Auto Button (just right to CPU Cores button)
        self.auto_btn = QPushButton("▶ Auto")
        self.auto_btn.setMinimumHeight(38)
        self.auto_btn.setToolTip(
            "Automatically chain in a continuous loop:\n"
            "1. Use Latest Sequence as Start\n"
            "2. Generate Series\n"
            "3. Save Generated Entries to Database\n\n"
            "Click to start. Click again anytime to stop."
        )
        self.auto_btn.clicked.connect(self.toggle_auto)
        btn_row.addWidget(self.auto_btn)

        btn_row.addStretch()

        input_layout.addLayout(btn_row)
        main_layout.addWidget(input_card)

        # 5. Main Results Section (Spreadsheet-Style Table)
        results_card = QFrame()
        results_card.setObjectName("CardFrame")
        results_layout = QVBoxLayout(results_card)
        results_layout.setContentsMargins(14, 12, 14, 12)
        results_layout.setSpacing(10)

        results_header = QHBoxLayout()
        results_title = QLabel("Generated Series Spreadsheet (Latest at Top — Descending)")
        results_title.setObjectName("SectionHeader")
        results_header.addWidget(results_title)

        self.results_badge = QLabel("Ready")
        self.results_badge.setObjectName("BadgeLabel")
        results_header.addWidget(self.results_badge)
        results_header.addStretch()

        results_layout.addLayout(results_header)

        # Table View
        self.table_view = QTableView()
        self.table_view.setModel(self.table_model)
        self.table_view.setShowGrid(True)
        self.table_view.setAlternatingRowColors(False)
        self.table_view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table_view.setSelectionMode(QTableView.SelectionMode.ExtendedSelection)
        self.table_view.verticalHeader().setDefaultSectionSize(32)
        self.table_view.verticalHeader().setVisible(True)

        header = self.table_view.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table_view.setColumnWidth(0, 160)

        results_layout.addWidget(self.table_view, stretch=1)

        # 6. Bottom Toolbar
        bottom_toolbar = QHBoxLayout()
        bottom_toolbar.setSpacing(10)

        self.copy_btn = QPushButton("Copy Displayed Rows")
        self.copy_btn.clicked.connect(self.copy_rows)
        bottom_toolbar.addWidget(self.copy_btn)

        self.export_txt_btn = QPushButton("Export Full TXT")
        self.export_txt_btn.clicked.connect(self.export_txt)
        bottom_toolbar.addWidget(self.export_txt_btn)

        self.export_csv_btn = QPushButton("Export Full CSV")
        self.export_csv_btn.clicked.connect(self.export_csv)
        bottom_toolbar.addWidget(self.export_csv_btn)

        bottom_toolbar.addStretch()
        results_layout.addLayout(bottom_toolbar)

        main_layout.addWidget(results_card, stretch=1)

        # 7. Status Bar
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

        # Progress bar in status area
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setFixedWidth(180)
        self.status_bar.addPermanentWidget(self.progress_bar)
        self.status_bar.addPermanentWidget(self.status_db_path)

    def _set_theme(self, theme_mode: str):
        self.current_theme = theme_mode
        qss = get_stylesheet(theme_mode)
        QApplication.instance().setStyleSheet(qss)

    def _on_theme_changed(self, index: int):
        theme_mode = self.theme_combo.itemData(index) or "light"
        self._set_theme(theme_mode)

    def _update_sound_btn_text(self):
        if self.sound_enabled:
            self.sound_btn.setText("🔊 Sound: On")
        else:
            self.sound_btn.setText("🔇 Sound: Off")

    def toggle_sound(self):
        """
        Toggle database save completion chime on/off and persist in SQLite settings.
        """
        self.sound_enabled = not self.sound_enabled
        self.db_manager.set_setting("save_sound_enabled", "1" if self.sound_enabled else "0")
        self._update_sound_btn_text()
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

    def _manual_save_mantra(self):
        text = self.mantra_input.text()
        self.db_manager.set_setting("mantra_text", text)
        self.mantra_status_lbl.setText("Persistently saved!")
        QMessageBox.information(
            self,
            "Mantra / Doc Text Saved",
            f"Mantra or Doc Text has been persistently saved:\n\n\"{text}\"\n\n"
            "This text will be remembered across sessions and associated with saved generation batches.",
        )

    def _on_start_value_changed(self, text: str):
        self._update_preview()

    def _update_preview(self):
        val = self.start_input.text().strip()
        if not val:
            self.preview_text.setText("Enter a starting value above to see output pattern.")
            return

        try:
            prefix, suffix = split_start_code(val)
            normalized_code = f"{prefix}{suffix}"
            expr = format_expression(normalized_code)
            self.preview_text.setText(expr)
        except Exception as exc:
            self.preview_text.setText(f"Invalid code pattern: {exc}")

    def _on_return_pressed(self):
        if self.start_input.hasFocus() or self.count_input.hasFocus() or self.mantra_input.hasFocus():
            self.generate_series()

    def _on_copy_shortcut(self):
        if self.table_view.hasFocus():
            self.copy_rows()

    def generate_series(self):
        """
        Validate inputs and launch background sequence generation.
        """
        start_val = self.start_input.text().strip()
        count = self.count_input.value()

        try:
            prefix, suffix = split_start_code(start_val)
        except ValueError as exc:
            QMessageBox.critical(self, "Invalid Starting Value", str(exc))
            self.start_input.setFocus()
            return

        if count < 1 or count > MAX_ENTRIES_LIMIT:
            QMessageBox.critical(
                self,
                "Invalid Entry Count",
                f"Number of entries must be between 1 and {MAX_ENTRIES_LIMIT:,}.",
            )
            self.count_input.setFocus()
            return

        # Prepare UI for generation
        self.generate_btn.setEnabled(False)
        self.save_btn.setEnabled(False)
        self.results_badge.setText("Generating...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, count)
        self.progress_bar.setValue(0)

        # Launch background worker
        self.generation_worker = GenerationWorker(start_val, count, num_cores=self.cpu_cores, parent=self)
        self.generation_worker.progress.connect(self._on_generation_progress)
        self.generation_worker.finished.connect(self._on_generation_finished)
        self.generation_worker.error.connect(self._on_generation_error)
        self.generation_worker.start()

    def _on_generation_progress(self, current: int, total: int):
        self.progress_bar.setValue(current)
        self.results_badge.setText(f"Generating ({current:,}/{total:,})...")

    def _on_generation_finished(self, codes: List[str]):
        self.generate_btn.setEnabled(True)
        self.save_btn.setEnabled(True)
        self.progress_bar.setVisible(False)

        self.table_model.set_codes(codes)
        total_count = self.table_model.totalRowCount()
        displayed_count = self.table_model.rowCount()

        first_seq = self.table_model.get_first_sequence() or ""
        last_seq = self.table_model.get_last_sequence() or ""
        start_code = self.table_model.get_starting_code() or ""

        self.current_batch_saved_id = None
        if total_count > displayed_count:
            self.status_count.setText(f"Total: {total_count:,} (Spreadsheet: latest {displayed_count} descending)")
            self.results_badge.setText(f"Showing latest {displayed_count} of {total_count:,} (Descending)")
        else:
            self.status_count.setText(f"Entries: {total_count:,} (Descending)")
            self.results_badge.setText(f"{total_count:,} entries (Descending)")

        self.status_start.setText(f"Start: {start_code}")
        self.status_last.setText(f"Last: {last_seq}")
        self.status_saved.setText("Save Status: Not saved")

        # Scroll to top of the displayed latest items
        if displayed_count > 0:
            self.table_view.scrollTo(self.table_model.index(0, 0))

        # Auto Mode Step 3: Trigger Save Generated Entries to Database
        if self.is_auto_running:
            self.results_badge.setText(f"Auto Cycle #{self.auto_cycles_completed + 1}: Saving to DB...")
            QTimer.singleShot(60, self.save_to_database)

    def _on_generation_error(self, err_msg: str):
        if self.is_auto_running:
            self.stop_auto()
        self.generate_btn.setEnabled(True)
        self.save_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.results_badge.setText("Error")
        QMessageBox.critical(self, "Generation Failed", f"Could not generate series:\n{err_msg}")

    def save_to_database(self):
        """
        Verify that a series has been generated and save the complete batch to SQLite.
        Includes duplicate detection, mantra text association, and background transaction.
        """
        total_count = self.table_model.totalRowCount()
        if total_count == 0:
            QMessageBox.warning(
                self, "No Series Generated", "Please generate a series before saving to the database."
            )
            return

        starting_code = self.table_model.get_starting_code()
        first_sequence = self.table_model.get_first_sequence()
        last_sequence = self.table_model.get_last_sequence()
        mantra_text = self.mantra_input.text().strip()

        # Check if already saved in this session
        if self.current_batch_saved_id is not None:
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

        # Check if matching batch exists in database
        existing_id = self.db_manager.find_matching_batch(
            starting_code, total_count, first_sequence, last_sequence, mantra_text
        )
        if existing_id is not None and self.current_batch_saved_id is None:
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

        # Prepare saving
        self.save_btn.setEnabled(False)
        self.generate_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, total_count)
        self.progress_bar.setValue(0)
        self.results_badge.setText("Saving to database...")

        # Worker
        entries_generator = self.table_model.iter_entries()
        self.save_worker = DatabaseSaveWorker(
            db_manager=self.db_manager,
            starting_code=starting_code,
            requested_entries=total_count,
            first_sequence=first_sequence,
            last_sequence=last_sequence,
            entries_data=entries_generator,
            mantra_text=mantra_text,
            parent=self,
        )
        self.save_worker.progress.connect(self._on_save_progress)
        self.save_worker.finished.connect(self._on_save_finished)
        self.save_worker.error.connect(self._on_save_error)
        self.save_worker.start()

    def _on_save_progress(self, saved: int, total: int):
        self.progress_bar.setValue(saved)
        self.results_badge.setText(f"Saving ({saved:,}/{total:,})...")

    def _on_save_finished(self, batch_id: int):
        self.save_btn.setEnabled(True)
        self.generate_btn.setEnabled(True)
        self.progress_bar.setVisible(False)

        total_count = self.table_model.totalRowCount()
        self.current_batch_saved_id = batch_id
        self.status_saved.setText(f"Save Status: Saved (Batch #{batch_id})")
        self.results_badge.setText(f"Saved #{batch_id}")
        self.play_save_completion_sound()

        # If Auto Mode is active, advance to next cycle without blocking dialog
        if self.is_auto_running:
            self.auto_cycles_completed += 1
            self.results_badge.setText(f"Auto Cycle #{self.auto_cycles_completed} Saved (#{batch_id})")
            self.status_bar.showMessage(
                f"Auto Mode: Completed Cycle #{self.auto_cycles_completed} (Saved Batch #{batch_id}). Continuing loop...",
                3000,
            )
            QTimer.singleShot(100, self._auto_loop_step)
            return

        mantra_info = f"Mantra / Doc Text: {self.mantra_input.text().strip() or '(None)'}\n"
        QMessageBox.information(
            self,
            "Saved Successfully",
            f"Series successfully saved to permanent database!\n\n"
            f"Batch ID: #{batch_id}\n"
            f"{mantra_info}"
            f"Total Saved Entries: {total_count:,}\n"
            f"Database: {self.db_manager.db_path}",
        )

    def _on_save_error(self, err_msg: str):
        if self.is_auto_running:
            self.stop_auto()
        self.save_btn.setEnabled(True)
        self.generate_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.results_badge.setText("Save failed")
        QMessageBox.critical(
            self, "Save Failed", f"Database transaction failed and was rolled back:\n{err_msg}"
        )

    def autofill_start_with_latest_sequence(self, silent: bool = False) -> bool:
        """
        Auto-fills the Starting Value input with the latest sequence entry from
        the currently displayed series or the most recent saved database batch.
        Returns True if a code was found and filled, False otherwise.
        """
        latest_code: Optional[str] = None

        # 1. Check if a series is currently loaded in table
        if self.table_model.totalRowCount() > 0:
            latest_code = self.table_model.get_last_sequence()

        # 2. If table is empty, check the database for the most recent batch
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
        else:
            if not silent:
                QMessageBox.information(
                    self,
                    "No Sequence Available",
                    "No sequence entries are currently available to auto-fill.\n\n"
                    "Please generate a series or save a batch to the database first.",
                )
            return False

    def _update_cpu_cores_btn_text(self):
        """
        Update the CPU Cores button label to reflect active hardware core allocation.
        """
        if self.cpu_cores == self.max_system_cores:
            self.cpu_cores_btn.setText(f"⚡ CPU Cores: Max ({self.cpu_cores})")
        else:
            self.cpu_cores_btn.setText(f"⚡ CPU Cores: {self.cpu_cores}/{self.max_system_cores}")

    def open_cpu_cores_dialog(self):
        """
        Open CPU Cores & Threads configuration dialog to let user choose core allocation.
        """
        dialog = CpuCoresDialog(self.db_manager, current_cores=self.cpu_cores, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.cpu_cores = dialog.selected_cores
            self._update_cpu_cores_btn_text()
            self.status_bar.showMessage(
                f"CPU configuration updated: Dedicated {self.cpu_cores} core(s) for sequence generation.",
                4000,
            )

    def toggle_auto(self):
        """
        Toggle Auto continuous generation & save loop.
        """
        if self.is_auto_running:
            self.stop_auto()
        else:
            self.start_auto()

    def start_auto(self):
        """
        Start the continuous 3-step automation loop:
        1: Clicks "Use Latest Sequence as Start"
        2: Clicks "Generate Series"
        3: Clicks "Save Generated Entries to Database"
        Repeats continuously until stopped.
        """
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
        self.auto_btn.setStyleSheet(
            "background-color: #dc2626; color: white; font-weight: bold; border-radius: 6px; padding: 7px 14px;"
        )
        self.results_badge.setText("Auto Mode: Active")
        self.status_bar.showMessage(
            "Auto Mode started: Executing continuous 3-step loop (Use Latest -> Generate -> Save)...",
            4000,
        )
        self._auto_loop_step()

    def stop_auto(self):
        """
        Stop the continuous automation loop.
        """
        self.is_auto_running = False
        self.auto_btn.setText("▶ Auto")
        self.auto_btn.setStyleSheet("")
        self.results_badge.setText(f"Auto stopped ({self.auto_cycles_completed} cycles)")
        self.status_bar.showMessage(
            f"Auto Mode stopped. Completed {self.auto_cycles_completed} continuous generation cycle(s).",
            5000,
        )

    def _auto_loop_step(self):
        """
        Execute one cycle of the 3-step automation:
        Step 1: Autofill Starting Value with latest sequence.
        Step 2: Generate Series (which triggers Step 3 on completion).
        """
        if not self.is_auto_running:
            return

        # Step 1: Autofill Starting Value with latest sequence if a prior series exists
        if self.table_model.totalRowCount() > 0 or self.current_batch_saved_id is not None:
            self.autofill_start_with_latest_sequence(silent=True)

        start_val = self.start_input.text().strip()
        if not start_val:
            self.stop_auto()
            QMessageBox.warning(
                self, "Auto Mode Stopped", "Starting Value is empty. Auto Mode stopped."
            )
            return

        # Step 2: Trigger Generate Series
        self.generate_series()

    def closeEvent(self, event):
        """
        Clean up background worker threads and stop Auto loop on application close.
        """
        if self.is_auto_running:
            self.stop_auto()
        if self.generation_worker and self.generation_worker.isRunning():
            self.generation_worker.cancel()
            self.generation_worker.wait(1000)
        if self.save_worker and self.save_worker.isRunning():
            self.save_worker.wait(2000)
        super().closeEvent(event)

    def load_batch_by_id(self, batch_id: int) -> bool:
        """
        Load a specific batch from the active database or any archived chunk into the main table.
        """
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

            self.table_model.set_codes(codes)

            self.start_input.blockSignals(True)
            self.start_input.setText(batch["starting_code"])
            self.start_input.blockSignals(False)

            self.count_input.blockSignals(True)
            self.count_input.setValue(batch["requested_entries"])
            self.count_input.blockSignals(False)

            if batch.get("mantra_text"):
                self.mantra_input.blockSignals(True)
                self.mantra_input.setText(batch["mantra_text"])
                self.mantra_input.blockSignals(False)

            self.current_batch_saved_id = batch_id
            total_entries = batch["requested_entries"]

            self.status_count.setText(f"Entries: {total_entries:,}")
            self.status_start.setText(f"Start: {batch['starting_code']}")
            self.status_last.setText(f"Last: {batch['last_sequence']}")
            self.status_saved.setText(f"Save Status: Saved (Batch #{batch_id})")
            self.results_badge.setText(f"Loaded Batch #{batch_id}")

            self._update_preview()
            return True
        except Exception as exc:
            QMessageBox.critical(
                self, "Load Error", f"Could not load batch #{batch_id} from database:\n{exc}"
            )
            return False

    def _load_existing_database_state(self) -> bool:
        """
        Check if saved generation batches exist in the database.
        If found, automatically load the most recent batch and populate the spreadsheet table,
        inputs, and status indicators so entries are visible immediately upon reopening the app.
        """
        try:
            latest_batch = self.db_manager.get_latest_batch()
            if not latest_batch:
                return False
            return self.load_batch_by_id(latest_batch["id"])
        except Exception:
            return False

    def open_database_viewer(self):
        """
        Open the dedicated database viewer window.
        """
        db_win = DatabaseWindow(self.db_manager, parent=self)
        db_win.batch_loaded.connect(self.load_batch_by_id)
        db_win.exec()

    def backup_database(self):
        """
        Create a full database backup at a user-specified destination.
        """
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
            QMessageBox.information(
                self,
                "Database Backup Successful",
                f"Full database backup successfully saved to:\n\n{file_path}\n\nFile Size: {size_str}",
            )
        except Exception as exc:
            QMessageBox.critical(
                self, "Backup Failed", f"Could not create database backup:\n{exc}"
            )

    def import_database(self):
        """
        Import or restore database batches from a user-specified file.
        """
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
            # If restore was performed, refresh persistent settings such as Mantra
            saved_mantra = self.db_manager.get_setting("mantra_text", default="")
            self.mantra_input.setText(saved_mantra)
            self.status_db_path.setText(f"DB: Imported {os.path.basename(file_path)}")
            # If a series is currently generated, check matching batch id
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
        """
        Open the About dialog with App Details, Developer credit (Chotu TPP),
        How-to-Use overview, and Complete Documentation link.
        """
        dialog = AboutDialog(parent=self)
        dialog.exec()

    def open_notes_window(self):
        """
        Open the persistent Notes notepad window.
        """
        if self.notes_window is None:
            self.notes_window = NotesWindow(self.db_manager, parent=self)
        self.notes_window.show()
        self.notes_window.raise_()
        self.notes_window.activateWindow()

    def clear_all(self):
        """
        Clear input fields and results table.
        Restores persistent mantra text from database settings.
        """
        saved_mantra = self.db_manager.get_setting("mantra_text", default="")
        self.mantra_input.setText(saved_mantra)
        self.start_input.clear()
        self.count_input.setValue(1000)
        self.table_model.clear()
        self.current_batch_saved_id = None

        self.status_count.setText("Entries: 0")
        self.status_start.setText("Start: None")
        self.status_last.setText("Last: None")
        self.status_saved.setText("Save Status: Not saved")
        self.results_badge.setText("Cleared")
        self._update_preview()
        self.start_input.setFocus()

    def copy_rows(self):
        """
        Copy selected rows (or all currently displayed latest rows) separated by tabs.
        """
        total = self.table_model.totalRowCount()
        if total == 0:
            QMessageBox.information(self, "Nothing to Copy", "Generate a series first.")
            return

        selected = self.table_view.selectionModel().selectedIndexes()
        text = self.table_model.get_tsv_for_selection(selected)
        if not text:
            QMessageBox.information(self, "Nothing to Copy", "No rows available to copy.")
            return

        QGuiApplication.clipboard().setText(text)
        copied_rows = len(text.splitlines())
        self.results_badge.setText(f"Copied {copied_rows:,} rows")
        QMessageBox.information(
            self, "Copied to Clipboard", f"Successfully copied {copied_rows:,} row(s) (tab-separated)."
        )

    def export_txt(self):
        """
        Export the complete two-column series to a UTF-8 TXT file.
        """
        total = self.table_model.totalRowCount()
        if total == 0:
            QMessageBox.information(self, "Nothing to Export", "Generate a series first.")
            return

        start_val = self.table_model.get_starting_code() or "series"
        default_name = f"series_{start_val}_{total}_entries.txt"
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Series to TXT", default_name, "Text Files (*.txt);;All Files (*.*)"
        )
        if not file_path:
            return

        mantra = self.mantra_input.text().strip()
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(f"AlphaNumeric Pattern Series - Starting Value: {start_val}\n")
                if mantra:
                    f.write(f"Mantra or Doc Text: {mantra}\n")
                f.write(f"Total Generated Entries: {total:,}\n")
                f.write("Sequence\tFormatted Expression\n")
                f.write("=" * 100 + "\n")
                for entry_num, seq, expr in self.table_model.iter_entries():
                    f.write(f"{seq}\t{expr}\n")

            QMessageBox.information(
                self, "Export Succeeded", f"TXT file successfully saved ({total:,} entries):\n{file_path}"
            )
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", f"Could not write file:\n{exc}")

    def export_csv(self):
        """
        Export the complete series to a UTF-8 CSV file with exact headers:
        `Sequence, Formatted Expression`
        """
        total = self.table_model.totalRowCount()
        if total == 0:
            QMessageBox.information(self, "Nothing to Export", "Generate a series first.")
            return

        start_val = self.table_model.get_starting_code() or "series"
        default_name = f"series_{start_val}_{total}_entries.csv"
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Series to CSV", default_name, "CSV Files (*.csv);;All Files (*.*)"
        )
        if not file_path:
            return

        try:
            with open(file_path, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["Sequence", "Formatted Expression"])
                for entry_num, seq, expr in self.table_model.iter_entries():
                    writer.writerow([seq, expr])

            QMessageBox.information(
                self, "Export Succeeded", f"CSV file successfully saved ({total:,} entries):\n{file_path}"
            )
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", f"Could not write CSV:\n{exc}")
