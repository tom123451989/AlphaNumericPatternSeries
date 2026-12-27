"""
Database Management Window for AlphaNumeric Pattern Series Generator.

Provides full, non-blocking management of saved generation batches:
- Server-side paginated loading (200 batches per page) for instant launch even with 200,000+ batches
- Search and filter batches by starting code, sequence, mantra text, or batch ID
- Sort by creation date or total entries
- Double-click or button to inspect complete entries in O(1) virtual spreadsheet table
- Streaming export of selected batch to TXT/CSV with progress and cancellation
- Delete batch with cascade confirmation
"""

import os
from datetime import datetime
from typing import Any, Dict, Optional
from PySide6.QtCore import Qt, QModelIndex, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSpinBox,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from core.sequence_generator import format_scale_label
from database.database_manager import DatabaseManager
from ui.table_models import BatchSummaryTableModel
from ui.batch_detail_window import BatchDetailWindow
from ui.cloud_sync_dialog import CloudSyncDialog
from ui.db_chunks_dialog import DbChunksDialog, _fmt_size
from ui.fluent_widgets import StatusBadge
from ui.import_dialog import ImportDatabaseDialog
from ui.styles import apply_windows_titlebar_theme, detect_active_theme_mode
from ui.workers import BatchExportWorker, ChainAuditWorker


class DatabaseWindow(QDialog):
    """
    Dedicated database management window with server-side pagination and chunk switching.
    """

    batch_loaded = Signal(int)
    PAGE_SIZE = 200
    MAX_DROPDOWN_CODES = 200

    def __init__(self, db_manager: DatabaseManager, parent=None):
        super().__init__(parent)
        self.root_db_manager = db_manager
        self.db_manager = db_manager
        self._current_shard_id: Optional[int] = None
        self.current_page: int = 0
        self.total_batches: int = 0
        self.total_pages: int = 1
        self.export_worker: Optional[BatchExportWorker] = None
        self.export_progress: Optional[QProgressDialog] = None
        self.audit_worker: Optional[ChainAuditWorker] = None
        self.audit_progress: Optional[QProgressDialog] = None

        self._filter_timer = QTimer(self)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(250)
        self._filter_timer.timeout.connect(self._on_filter_changed)

        self.setWindowTitle("Saved Database Batches — AlphaNumeric Pattern Series Generator")
        self.resize(1080, 680)
        self.setMinimumSize(860, 500)

        self.table_model = BatchSummaryTableModel(self)
        self._init_ui()
        self.refresh_batches()

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_titlebar_theme(self, detect_active_theme_mode(self))

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 18, 18, 18)
        main_layout.setSpacing(12)

        # Header Title Card
        header_card = QFrame()
        header_card.setObjectName("CardFrame")
        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(16, 12, 16, 12)

        title_col = QVBoxLayout()
        title_lbl = QLabel("Saved Generation Batches")
        title_lbl.setObjectName("HeaderTitle")
        self.sub_lbl = QLabel(f"Database Location: {self.db_manager.db_path}")
        self.sub_lbl.setObjectName("HeaderSubtitle")
        title_col.addWidget(title_lbl)
        title_col.addWidget(self.sub_lbl)
        header_layout.addLayout(title_col)

        header_layout.addStretch()

        self.split_btn = QPushButton("Split DB / Chunks...")
        self.split_btn.setToolTip("Split large database into smaller chunk files and configure Auto-Split")
        self.split_btn.clicked.connect(self._open_chunks_dialog)
        header_layout.addWidget(self.split_btn)

        self.audit_btn = QPushButton("Audit Chain...")
        self.audit_btn.setToolTip("Verify sequence math parity and consecutive batch linkage across DB & chunks")
        self.audit_btn.clicked.connect(self._audit_chain_continuity)
        header_layout.addWidget(self.audit_btn)

        self.insights_btn = QPushButton("Insights...")
        self.insights_btn.setToolTip("View mode distribution analytics and run SQLite PRAGMA integrity check")
        self.insights_btn.clicked.connect(self._open_analytics_dialog)
        header_layout.addWidget(self.insights_btn)

        self.compact_btn = QPushButton("Compact Database (VACUUM)")
        self.compact_btn.setToolTip("Reclaim disk space and optimize database using SQLite VACUUM")
        self.compact_btn.clicked.connect(self._compact_database)
        header_layout.addWidget(self.compact_btn)

        self.backup_btn = QPushButton("Backup Database...")
        self.backup_btn.setToolTip("Save a complete database backup to a user-specified location")
        self.backup_btn.clicked.connect(self._backup_database)
        header_layout.addWidget(self.backup_btn)

        self.import_btn = QPushButton("Import Database...")
        self.import_btn.setToolTip("Import or restore database batches from a user-specified file")
        self.import_btn.clicked.connect(self._import_database)
        header_layout.addWidget(self.import_btn)

        self.cloud_btn = QPushButton("Cloud Sync...")
        self.cloud_btn.setToolTip("Back up or import database via OneDrive, Google Drive, Dropbox, or Share URL")
        self.cloud_btn.clicked.connect(self._open_cloud_sync)
        header_layout.addWidget(self.cloud_btn)

        self.batch_count_badge = StatusBadge("0 batches")
        header_layout.addWidget(self.batch_count_badge)

        main_layout.addWidget(header_card)

        # Filter & Search Toolbar Card
        filter_card = QFrame()
        filter_card.setObjectName("CardFrame")
        filter_layout = QHBoxLayout(filter_card)
        filter_layout.setContentsMargins(14, 10, 14, 10)
        filter_layout.setSpacing(10)

        # DB Chunk / Shard selector
        shard_lbl = QLabel("DB Chunk:")
        shard_lbl.setObjectName("SectionHeader")
        filter_layout.addWidget(shard_lbl)

        self.shard_combo = QComboBox()
        self.shard_combo.setMinimumWidth(180)
        self.shard_combo.currentIndexChanged.connect(self._on_shard_changed)
        filter_layout.addWidget(self.shard_combo, stretch=1)

        # Search box
        search_lbl = QLabel("Search:")
        search_lbl.setObjectName("SectionHeader")
        filter_layout.addWidget(search_lbl)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by code, batch ID, mantra, or sequence...")
        self.search_input.textChanged.connect(self._schedule_filter_changed)
        self.search_input.returnPressed.connect(self._on_filter_changed)
        filter_layout.addWidget(self.search_input, stretch=2)

        # Filter starting code (editable + capped to avoid freezing UI on 200k+ unique codes)
        code_filter_lbl = QLabel("Starting Code:")
        code_filter_lbl.setObjectName("SectionHeader")
        filter_layout.addWidget(code_filter_lbl)

        self.code_combo = QComboBox()
        self.code_combo.setEditable(True)
        self.code_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        if self.code_combo.lineEdit():
            self.code_combo.lineEdit().setPlaceholderText("All (or type exact code)")
            self.code_combo.lineEdit().returnPressed.connect(self._on_filter_changed)
        self.code_combo.addItem("All")
        self.code_combo.currentTextChanged.connect(self._schedule_filter_changed)
        filter_layout.addWidget(self.code_combo, stretch=1)

        # Tag filter
        tag_lbl = QLabel("Tag:")
        tag_lbl.setObjectName("SectionHeader")
        filter_layout.addWidget(tag_lbl)

        self.tag_combo = QComboBox()
        self.tag_combo.addItem("All Tags")
        self.tag_combo.currentIndexChanged.connect(self._on_sort_or_reset_page)
        filter_layout.addWidget(self.tag_combo)

        # Sort order
        sort_lbl = QLabel("Sort:")
        sort_lbl.setObjectName("SectionHeader")
        filter_layout.addWidget(sort_lbl)

        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Date (Newest First)", "date_desc")
        self.sort_combo.addItem("Date (Oldest First)", "date_asc")
        self.sort_combo.addItem("Entries (Highest First)", "entries_desc")
        self.sort_combo.addItem("Entries (Lowest First)", "entries_asc")
        self.sort_combo.addItem("Starting Code (A-Z)", "code_asc")
        self.sort_combo.currentIndexChanged.connect(self._on_sort_or_reset_page)
        filter_layout.addWidget(self.sort_combo, stretch=1)

        # Refresh button
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_batches)
        filter_layout.addWidget(refresh_btn)

        main_layout.addWidget(filter_card)

        # Batches Table View
        self.table_view = QTableView()
        self.table_view.setModel(self.table_model)
        self.table_view.setShowGrid(True)
        self.table_view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table_view.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.table_view.verticalHeader().setVisible(False)
        self.table_view.verticalHeader().setDefaultSectionSize(34)
        self.table_view.doubleClicked.connect(self._on_table_double_clicked)

        header = self.table_view.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.table_view.setColumnWidth(0, 95)
        self.table_view.setColumnWidth(1, 145)
        self.table_view.setColumnWidth(2, 135)
        self.table_view.setColumnWidth(3, 180)
        self.table_view.setColumnWidth(4, 115)

        main_layout.addWidget(self.table_view, stretch=1)

        # Pagination Toolbar
        page_layout = QHBoxLayout()
        page_layout.setSpacing(8)

        self.first_page_btn = QPushButton("« First")
        self.first_page_btn.clicked.connect(self._first_page)
        page_layout.addWidget(self.first_page_btn)

        self.prev_page_btn = QPushButton("‹ Prev")
        self.prev_page_btn.clicked.connect(self._prev_page)
        page_layout.addWidget(self.prev_page_btn)

        self.page_info_lbl = QLabel("Page 1 of 1")
        self.page_info_lbl.setObjectName("HeaderSubtitle")
        page_layout.addWidget(self.page_info_lbl)

        self.next_page_btn = QPushButton("Next ›")
        self.next_page_btn.clicked.connect(self._next_page)
        page_layout.addWidget(self.next_page_btn)

        self.last_page_btn = QPushButton("Last »")
        self.last_page_btn.clicked.connect(self._last_page)
        page_layout.addWidget(self.last_page_btn)

        page_layout.addSpacing(12)
        goto_lbl = QLabel("Go to Page:")
        goto_lbl.setObjectName("HeaderSubtitle")
        page_layout.addWidget(goto_lbl)

        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, 1)
        self.page_spin.setFixedWidth(95)
        page_layout.addWidget(self.page_spin)

        goto_btn = QPushButton("Go")
        goto_btn.clicked.connect(self._goto_page)
        page_layout.addWidget(goto_btn)

        page_layout.addStretch()
        main_layout.addLayout(page_layout)

        # Action Buttons Toolbar
        action_layout = QHBoxLayout()
        action_layout.setSpacing(10)

        self.open_btn = QPushButton("Inspect Selected Batch")
        self.open_btn.setObjectName("PrimaryButton")
        self.open_btn.clicked.connect(self._inspect_selected)
        action_layout.addWidget(self.open_btn)

        self.load_main_btn = QPushButton("Load into Main Table")
        self.load_main_btn.setToolTip("Load this saved batch into the main window spreadsheet table")
        self.load_main_btn.clicked.connect(self._load_selected_into_main)
        action_layout.addWidget(self.load_main_btn)

        self.export_batch_btn = QPushButton("Export Batch CSV")
        self.export_batch_btn.clicked.connect(self._export_selected_csv)
        action_layout.addWidget(self.export_batch_btn)

        self.export_batch_txt_btn = QPushButton("Export Batch TXT")
        self.export_batch_txt_btn.clicked.connect(self._export_selected_txt)
        action_layout.addWidget(self.export_batch_txt_btn)

        self.tag_batch_btn = QPushButton("Tag...")
        self.tag_batch_btn.setToolTip("Assign or remove a project tag on the selected batch")
        self.tag_batch_btn.clicked.connect(self._manage_selected_tags)
        action_layout.addWidget(self.tag_batch_btn)

        self.compare_btn = QPushButton("Compare...")
        self.compare_btn.setToolTip("Compare two batches side-by-side for mode/stride diff and chain continuity")
        self.compare_btn.clicked.connect(self._compare_selected_batches)
        action_layout.addWidget(self.compare_btn)

        self.delete_btn = QPushButton("Delete Batch")
        self.delete_btn.setObjectName("DangerButton")
        self.delete_btn.clicked.connect(self._delete_selected)
        action_layout.addWidget(self.delete_btn)

        action_layout.addStretch()

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        action_layout.addWidget(close_btn)

        main_layout.addLayout(action_layout)

    def _refresh_shard_combo(self):
        """
        Populate the DB Chunk selector with the Active DB and all archived chunk files.
        """
        prev_shard_id = self._current_shard_id
        self.shard_combo.blockSignals(True)
        self.shard_combo.clear()

        active_bytes = (
            os.path.getsize(self.root_db_manager.db_path)
            if os.path.isfile(self.root_db_manager.db_path)
            else 0
        )
        self.shard_combo.addItem(
            f"Active Database ({_fmt_size(active_bytes)})",
            userData=None,
        )

        shards = self.root_db_manager.get_shards()
        select_idx = 0
        for s in shards:
            if not s.get("exists"):
                continue
            label = (
                f"Chunk #{s['id']}: #{s['min_batch_id']:,}–#{s['max_batch_id']:,} "
                f"({s['batch_count']:,} batches · {_fmt_size(s['file_size_bytes'])})"
            )
            self.shard_combo.addItem(label, userData=s)
            if prev_shard_id == s["id"]:
                select_idx = self.shard_combo.count() - 1

        self.shard_combo.setCurrentIndex(select_idx)
        self._apply_selected_shard(select_idx)
        self.shard_combo.blockSignals(False)

    def _apply_selected_shard(self, index: int):
        shard_data = self.shard_combo.itemData(index)
        if shard_data is None:
            self.db_manager = self.root_db_manager
            self._current_shard_id = None
        else:
            self.db_manager = DatabaseManager(db_path=shard_data["resolved_path"], is_shard=True)
            self._current_shard_id = shard_data["id"]

    def _on_shard_changed(self, index: int):
        self._apply_selected_shard(index)
        self.refresh_batches(reload_shards=False)

    def _open_chunks_dialog(self):
        dlg = DbChunksDialog(self.root_db_manager, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted or dlg.split_performed:
            self._current_shard_id = None
            self.refresh_batches(reload_shards=True)

    def _audit_chain_continuity(self):
        if self.audit_worker and self.audit_worker.isRunning():
            return
        self.audit_progress = QProgressDialog("Auditing chain continuity...", "Close", 0, 100, self)
        self.audit_progress.setWindowTitle("Chain Continuity Audit")
        self.audit_progress.setWindowModality(Qt.WindowModality.WindowModal)
        self.audit_progress.show()

        self.audit_worker = ChainAuditWorker(self.root_db_manager, include_shards=True, parent=self)
        self.audit_worker.progress.connect(self._on_audit_progress)
        self.audit_worker.finished.connect(self._on_audit_finished)
        self.audit_worker.error.connect(self._on_audit_error)
        self.audit_worker.start()

    def _on_audit_progress(self, cur: int, total: int, msg: str):
        if self.audit_progress:
            pct = min(100, int((cur * 100) // max(1, total)))
            self.audit_progress.setValue(pct)
            self.audit_progress.setLabelText(msg)

    def _on_audit_finished(self, res: Dict[str, Any]):
        if self.audit_progress:
            self.audit_progress.close()
            self.audit_progress = None
        total_b = res.get("total_batches", 0)
        total_e = res.get("total_entries", 0)
        m_errs = res.get("math_errors", [])
        breaks = res.get("chain_breaks", [])
        if res.get("is_clean"):
            QMessageBox.information(
                self,
                "Chain Audit Passed",
                f"Audited {total_b:,} batch(es) ({format_scale_label(total_e)} entries).\n\n"
                "All first/last sequence formulas and consecutive batch links verified clean with zero gaps.",
            )
        else:
            details = []
            if m_errs:
                details.append(f"• Math mismatches: {len(m_errs)} (first at Batch #{m_errs[0].get('batch_id')})")
            if breaks:
                b0 = breaks[0]
                details.append(
                    f"• Chain breaks: {len(breaks)} (Batch #{b0['prev_batch_id']} ended '{b0['prev_last_sequence']}' != "
                    f"Batch #{b0['next_batch_id']} start '{b0['next_starting_code']}')"
                )
            QMessageBox.warning(
                self,
                "Chain Audit Found Anomalies",
                f"Audited {total_b:,} batch(es) ({format_scale_label(total_e)} entries):\n\n"
                + "\n".join(details),
            )

    def _on_audit_error(self, err_msg: str):
        if self.audit_progress:
            self.audit_progress.close()
            self.audit_progress = None
        QMessageBox.critical(self, "Audit Failed", f"Could not complete chain audit:\n{err_msg}")

    def _open_cloud_sync(self):
        dlg = CloudSyncDialog(self.root_db_manager, parent=self)
        dlg.exec()
        if dlg.import_performed:
            self._current_shard_id = None
            self.refresh_batches(reload_shards=True)

    def refresh_batches(self, reload_shards: bool = True):
        """
        Reload paginated batches, update database file size, and populate bounded starting code choices.
        """
        if reload_shards:
            self._refresh_shard_combo()

        if os.path.isfile(self.db_manager.db_path):
            size_bytes = os.path.getsize(self.db_manager.db_path)
            size_str = _fmt_size(size_bytes)
        else:
            size_str = "0 KB"
        self.sub_lbl.setText(f"Database Location: {self.db_manager.db_path} ({size_str})")

        current_code = self.code_combo.currentText().strip() or "All"

        # Fetch capped distinct starting codes so QComboBox stays instant even on 200k+ batches
        distinct_codes = self.db_manager.get_distinct_starting_codes(limit=self.MAX_DROPDOWN_CODES)
        self.code_combo.blockSignals(True)
        self.code_combo.clear()
        self.code_combo.addItem("All")
        if distinct_codes:
            self.code_combo.addItems(distinct_codes)

        idx = self.code_combo.findText(current_code)
        if idx >= 0:
            self.code_combo.setCurrentIndex(idx)
        elif current_code and current_code != "All":
            self.code_combo.setEditText(current_code)
        else:
            self.code_combo.setCurrentIndex(0)
        self.code_combo.blockSignals(False)

        if hasattr(self, "tag_combo"):
            prev_tag = self.tag_combo.currentText() or "All Tags"
            self.tag_combo.blockSignals(True)
            self.tag_combo.clear()
            self.tag_combo.addItem("All Tags")
            for tg in self.db_manager.list_all_tags():
                self.tag_combo.addItem(tg["name"])
            t_idx = self.tag_combo.findText(prev_tag)
            self.tag_combo.setCurrentIndex(t_idx if t_idx >= 0 else 0)
            self.tag_combo.blockSignals(False)

        self.current_page = 0
        self._load_current_page()

    def _schedule_filter_changed(self):
        self._filter_timer.start()

    def _on_sort_or_reset_page(self):
        self.current_page = 0
        self._load_current_page()

    def _on_filter_changed(self):
        self._filter_timer.stop()
        self.current_page = 0
        self._load_current_page()

    def _load_current_page(self):
        search_term = self.search_input.text().strip()
        code_filter = self.code_combo.currentText().strip()
        if not code_filter or code_filter.lower() == "all":
            code_filter_param = None
        else:
            code_filter_param = code_filter

        sort_by = self.sort_combo.currentData() or "date_desc"
        tag_filter = None
        if hasattr(self, "tag_combo"):
            tf = self.tag_combo.currentText().strip()
            if tf and tf != "All Tags":
                tag_filter = tf

        self.total_batches = self.db_manager.get_batches_count(
            search_term=search_term if search_term else None,
            starting_code_filter=code_filter_param,
            tag_filter=tag_filter,
        )
        self.total_pages = max(1, (self.total_batches + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        if self.current_page >= self.total_pages:
            self.current_page = self.total_pages - 1

        offset = self.current_page * self.PAGE_SIZE
        batches = self.db_manager.get_batches(
            search_term=search_term if search_term else None,
            starting_code_filter=code_filter_param,
            sort_by=sort_by,
            limit=self.PAGE_SIZE,
            offset=offset,
            tag_filter=tag_filter,
        )
        self.table_model.set_batches(batches)
        self.batch_count_badge.setText(f"{self.total_batches:,} batch(es)")
        self._update_pagination_ui(len(batches), offset)

    def _update_pagination_ui(self, visible_count: int, offset: int):
        start_num = offset + 1 if visible_count > 0 else 0
        end_num = offset + visible_count
        self.page_info_lbl.setText(
            f"Page {self.current_page + 1:,} of {self.total_pages:,} "
            f"(Showing {start_num:,}–{end_num:,} of {self.total_batches:,})"
        )
        self.first_page_btn.setEnabled(self.current_page > 0)
        self.prev_page_btn.setEnabled(self.current_page > 0)
        self.next_page_btn.setEnabled(self.current_page + 1 < self.total_pages)
        self.last_page_btn.setEnabled(self.current_page + 1 < self.total_pages)
        self.page_spin.blockSignals(True)
        self.page_spin.setRange(1, self.total_pages)
        self.page_spin.setValue(self.current_page + 1)
        self.page_spin.blockSignals(False)

    def _first_page(self):
        self.current_page = 0
        self._load_current_page()

    def _prev_page(self):
        if self.current_page > 0:
            self.current_page -= 1
            self._load_current_page()

    def _next_page(self):
        if self.current_page + 1 < self.total_pages:
            self.current_page += 1
            self._load_current_page()

    def _last_page(self):
        self.current_page = max(0, self.total_pages - 1)
        self._load_current_page()

    def _goto_page(self):
        self.current_page = max(0, min(self.page_spin.value() - 1, self.total_pages - 1))
        self._load_current_page()

    def _get_selected_batch(self) -> Optional[Dict[str, Any]]:
        selection = self.table_view.selectionModel().selectedRows()
        if not selection:
            return None
        row = selection[0].row()
        return self.table_model.get_batch_at(row)

    def _on_table_double_clicked(self, index: QModelIndex):
        batch = self.table_model.get_batch_at(index.row())
        if batch:
            self._open_batch_detail(batch)

    def _inspect_selected(self):
        batch = self._get_selected_batch()
        if not batch:
            QMessageBox.information(
                self, "Select a Batch", "Please select a batch from the table to inspect."
            )
            return
        self._open_batch_detail(batch)

    def _load_selected_into_main(self):
        batch = self._get_selected_batch()
        if not batch:
            QMessageBox.information(
                self, "Select a Batch", "Please select a batch to load into the main table."
            )
            return
        self.batch_loaded.emit(batch["id"])
        self.accept()

    def _open_batch_detail(self, batch: Dict[str, Any]):
        detail_win = BatchDetailWindow(batch, self.db_manager, parent=self)
        detail_win.exec()

    def _delete_selected(self):
        batch = self._get_selected_batch()
        if not batch:
            QMessageBox.information(
                self, "Select a Batch", "Please select a batch from the table to delete."
            )
            return

        batch_id = batch["id"]
        confirm = QMessageBox.question(
            self,
            "Confirm Batch Deletion",
            f"Are you sure you want to permanently delete Batch #{batch_id}?\n\n"
            f"Starting Value: {batch['starting_code']}\n"
            f"Total Entries: {format_scale_label(batch['requested_entries'])}\n\n"
            "This will delete the batch record and all associated generated entries.\n"
            "This action cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if confirm == QMessageBox.StandardButton.Yes:
            success = self.db_manager.delete_batch(batch_id)
            if success:
                if self._current_shard_id is not None:
                    self.root_db_manager.sync_shard_metadata(self._current_shard_id)
                QMessageBox.information(
                    self, "Deleted", f"Batch #{batch_id} and all its entries were deleted."
                )
                self._load_current_page()
            else:
                QMessageBox.critical(
                    self, "Delete Failed", f"Could not delete Batch #{batch_id}."
                )

    def _start_streaming_export(self, batch: Dict[str, Any], fmt: str):
        total = int(batch.get("requested_entries", 0))
        if total > 500_000:
            est_gb_int = max(0, (total * 80) // (1024 ** 3))
            est_str = f"~{format_scale_label(est_gb_int)} GB" if est_gb_int >= 1 else "~0.05 GB"
            confirm = QMessageBox.warning(
                self,
                "Large Batch Export Warning",
                f"Batch #{batch['id']} contains {format_scale_label(total)} entries.\n"
                f"Exporting the entire batch will generate {est_str} on disk and may take considerable time.\n\n"
                "Do you want to proceed with exporting?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if confirm != QMessageBox.StandardButton.Yes:
                return

        ext = "csv" if fmt == "csv" else "txt"
        filter_str = "CSV Files (*.csv);;All Files (*.*)" if fmt == "csv" else "Text Files (*.txt);;All Files (*.*)"
        default_name = f"batch_{batch['id']}_{batch['starting_code']}.{ext}"
        file_path, _ = QFileDialog.getSaveFileName(
            self, f"Export Batch as {ext.upper()}", default_name, filter_str
        )
        if not file_path:
            return

        self.export_progress = QProgressDialog(
            f"Exporting {format_scale_label(total)} entries...", "Cancel", 0, 1000, self
        )
        self.export_progress.setWindowModality(Qt.WindowModality.WindowModal)
        self.export_progress.setMinimumDuration(0)
        self.export_progress.setValue(0)

        self.export_worker = BatchExportWorker(
            self.db_manager, batch, file_path, fmt=fmt, parent=self
        )
        self.export_progress.canceled.connect(self.export_worker.cancel)
        self.export_worker.progress.connect(self._on_export_progress)
        self.export_worker.finished.connect(self._on_export_finished)
        self.export_worker.error.connect(self._on_export_error)
        self.export_worker.start()

    def _on_export_progress(self, written: int, total: int):
        if self.export_progress:
            permille = min(1000, max(0, (int(written) * 1000) // int(total))) if total > 0 else 0
            self.export_progress.setValue(permille)
            self.export_progress.setLabelText(f"Exported {written:,} of {total:,} entries...")

    def _on_export_finished(self, written: int, file_path: str):
        cancelled = self.export_worker and self.export_worker._is_cancelled
        if self.export_progress:
            self.export_progress.close()
            self.export_progress = None
        if cancelled:
            QMessageBox.information(
                self, "Export Cancelled", f"Export stopped after writing {written:,} entries to:\n{file_path}"
            )
        else:
            QMessageBox.information(
                self, "Export Complete", f"Saved {written:,} entries to:\n{file_path}"
            )

    def _on_export_error(self, err_msg: str):
        if self.export_progress:
            self.export_progress.close()
            self.export_progress = None
        QMessageBox.critical(self, "Export Failed", f"Could not export batch:\n{err_msg}")

    def _export_selected_csv(self):
        batch = self._get_selected_batch()
        if not batch:
            QMessageBox.information(
                self, "Select a Batch", "Please select a batch to export."
            )
            return
        self._start_streaming_export(batch, "csv")

    def _export_selected_txt(self):
        batch = self._get_selected_batch()
        if not batch:
            QMessageBox.information(
                self, "Select a Batch", "Please select a batch to export."
            )
            return
        self._start_streaming_export(batch, "txt")

    def _backup_database(self):
        """
        Back up the entire database to a user-specified destination.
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

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.db_manager.backup_database(file_path)
            size_bytes = os.path.getsize(file_path)
            size_kb = size_bytes / 1024
            size_str = f"{size_kb / 1024:.2f} MB" if size_kb >= 1024 else f"{size_kb:.1f} KB"
            QApplication.restoreOverrideCursor()
            QMessageBox.information(
                self,
                "Database Backup Successful",
                f"Full database backup successfully saved to:\n\n{file_path}\n\nFile Size: {size_str}",
            )
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(
                self, "Backup Failed", f"Could not create database backup:\n{exc}"
            )

    def _import_database(self):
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

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            is_valid, err_msg, info = self.db_manager.validate_database_file(file_path)
        finally:
            QApplication.restoreOverrideCursor()

        if not is_valid:
            QMessageBox.critical(
                self, "Invalid Database File", f"The selected file cannot be imported:\n\n{err_msg}"
            )
            return

        dialog = ImportDatabaseDialog(self.root_db_manager, file_path, info, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._current_shard_id = None
            self.refresh_batches(reload_shards=True)

    def _compact_database(self):
        """
        Compact database and reclaim disk space using SQLite VACUUM.
        """
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            ok, msg, before, after = self.db_manager.shrink_and_vacuum_database()
        finally:
            QApplication.restoreOverrideCursor()

        if ok:
            if self._current_shard_id is not None:
                self.root_db_manager.sync_shard_metadata(self._current_shard_id)
            QMessageBox.information(self, "Database Compacted", msg)
            self.refresh_batches()
        else:
            QMessageBox.critical(self, "Compaction Failed", msg)

    def _manage_selected_tags(self):
        batch = self._get_selected_batch()
        if not batch:
            QMessageBox.information(self, "No Selection", "Please select a batch to tag.")
            return
        bid = int(batch["id"])
        existing = [t["name"] for t in self.db_manager.get_batch_tags(bid)]
        hint = f"Current tags: {', '.join(existing) or '(none)'}\nEnter tag name (prefix with '-' to remove):"
        raw, ok = QInputDialog.getText(self, f"Tag Batch #{bid}", hint)
        if not ok or not raw.strip():
            return
        txt = raw.strip()
        if txt.startswith("-") and len(txt) > 1:
            self.db_manager.remove_tag_from_batch(bid, txt[1:].strip())
        else:
            self.db_manager.add_tag_to_batch(bid, txt)
        self.refresh_batches(reload_shards=False)

    def _compare_selected_batches(self):
        rows = self.table_view.selectionModel().selectedRows()
        if len(rows) >= 2:
            ba = self.table_model.get_batch_at(rows[0].row())
            bb = self.table_model.get_batch_at(rows[1].row())
            id_a, id_b = int(ba["id"]), int(bb["id"])
        else:
            sel = self._get_selected_batch()
            if not sel:
                QMessageBox.information(
                    self, "Select Batch", "Select two batches (Ctrl+Click) or select one and enter the second ID."
                )
                return
            id_a = int(sel["id"])
            id_b, ok = QInputDialog.getInt(
                self, "Compare With Batch ID", f"Compare Batch #{id_a} with Batch #:", value=max(1, id_a - 1), minValue=1
            )
            if not ok:
                return
        try:
            diff = self.db_manager.compare_batches(id_a, id_b)
        except Exception as exc:
            QMessageBox.warning(self, "Compare Failed", str(exc))
            return
        ba, bb = diff["batch_a"], diff["batch_b"]
        msg = (
            f"Batch #{ba['id']} ({ba['starting_code']} -> {ba['last_sequence']})\n"
            f"  vs\n"
            f"Batch #{bb['id']} ({bb['starting_code']} -> {bb['last_sequence']})\n\n"
            f"• Mode Match: {'Yes' if diff['same_mode'] else 'No'} ({ba.get('progression_mode')} vs {bb.get('progression_mode')})\n"
            f"• Stride Match: {'Yes' if diff['same_stride'] else 'No'} ({ba.get('stride')} vs {bb.get('stride')})\n"
            f"• Mantra Match: {'Yes' if diff['same_mantra'] else 'No'}\n"
            f"• Entry Delta (B - A): {diff['entry_delta']:+,}\n"
            f"• Continuous Link (A.last == B.start): {'YES' if diff['chain_a_to_b'] else 'No'}\n"
            f"• Reverse Link (B.last == A.start): {'YES' if diff['chain_b_to_a'] else 'No'}"
        )
        QMessageBox.information(self, f"Batch Comparison: #{id_a} vs #{id_b}", msg)

    def _open_analytics_dialog(self):
        summary = self.root_db_manager.get_analytics_summary(include_shards=True)
        dlg = DatabaseAnalyticsDialog(self.root_db_manager, summary, parent=self)
        dlg.exec()

    def closeEvent(self, event):
        if self.export_worker and self.export_worker.isRunning():
            self.export_worker.cancel()
            self.export_worker.wait(2000)
        super().closeEvent(event)


class ModeDistributionChart(QWidget):
    """Lightweight pure-QPainter horizontal bar chart for database progression mode breakdown."""

    def __init__(self, mode_breakdown: Dict[str, Dict[str, int]], parent=None):
        super().__init__(parent)
        self.mode_breakdown = mode_breakdown or {}
        self.setMinimumHeight(max(90, 32 * max(1, len(self.mode_breakdown)) + 16))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        if not self.mode_breakdown:
            painter.setPen(QColor("#9CA6B8"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No batches saved yet.")
            painter.end()
            return
        max_b = max((v.get("batches", 0) for v in self.mode_breakdown.values()), default=1) or 1
        colors = ["#0078D4", "#059669", "#7C3AED", "#D97706", "#E11D48"]
        y = 10
        bar_area_x = 175
        bar_max_w = max(80, w - bar_area_x - 95)
        for idx, (mode_name, stats) in enumerate(sorted(self.mode_breakdown.items())):
            cnt_b = int(stats.get("batches", 0))
            painter.setPen(QColor("#9CA6B8"))
            painter.drawText(10, y, bar_area_x - 16, 22, Qt.AlignmentFlag.AlignVCenter, mode_name)
            fill_w = max(6, int((cnt_b / max_b) * bar_max_w))
            painter.setBrush(QColor(colors[idx % len(colors)]))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(bar_area_x, y + 3, fill_w, 16, 4, 4)
            painter.setPen(QColor("#9CA6B8"))
            painter.drawText(bar_area_x + fill_w + 8, y, 80, 22, Qt.AlignmentFlag.AlignVCenter, f"{cnt_b:,} batch")
            y += 28
        painter.end()


class DatabaseAnalyticsDialog(QDialog):
    """Analytics summary, mode distribution chart, and PRAGMA integrity runner."""

    def __init__(self, db_manager: DatabaseManager, summary: Dict[str, Any], parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.setWindowTitle("Database Insights & Integrity")
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        hdr = QLabel(
            f"<b>Total Batches:</b> {summary.get('total_batches', 0):,} &nbsp;|&nbsp; "
            f"<b>Total Entries:</b> {format_scale_label(summary.get('total_entries', 0))} &nbsp;|&nbsp; "
            f"<b>Disk:</b> {_fmt_size(summary.get('disk_bytes', 0))} &nbsp;|&nbsp; "
            f"<b>Chunks:</b> {summary.get('shard_count', 0)}"
        )
        hdr.setWordWrap(True)
        layout.addWidget(hdr)

        chart = ModeDistributionChart(summary.get("mode_breakdown") or {}, parent=self)
        layout.addWidget(chart)

        self.integrity_lbl = QLabel("SQLite Integrity Status: Not checked yet.")
        self.integrity_lbl.setObjectName("HeaderSubtitle")
        layout.addWidget(self.integrity_lbl)

        btn_row = QHBoxLayout()
        check_btn = QPushButton("Run PRAGMA integrity_check")
        check_btn.setObjectName("PrimaryButton")
        check_btn.clicked.connect(self._run_integrity)
        btn_row.addWidget(check_btn)
        btn_row.addStretch()
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def _run_integrity(self):
        res = self.db_manager.run_integrity_check()
        status = "ALL OK (Active DB & Chunks healthy)" if res.get("all_ok") else f"Issues detected: {res.get('active_status')}"
        self.integrity_lbl.setText(f"SQLite Integrity Status: {status}")
