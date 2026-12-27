"""
Batch Detail Window for AlphaNumeric Pattern Series Generator.

Displays entries of a saved batch in a two-column spreadsheet-style table.
Uses O(1) virtual pagination (10,000 rows per page) so batches up to
1,000,000,000 entries load instantaneously with near-zero RAM usage.
Supports searching within the batch, jumping to any entry index, copying rows,
and streaming exports to TXT and CSV.
"""

from typing import Any, Dict, List, Optional
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSpinBox,
    QTableView,
    QVBoxLayout,
)

from core.sequence_generator import format_scale_label
from database.database_manager import DatabaseManager
from ui.fluent_widgets import BigIntSpinBox, RangeExportDialog
from ui.styles import apply_windows_titlebar_theme, detect_active_theme_mode
from ui.table_models import DatabaseEntriesTableModel
from ui.workers import BatchExportWorker, DatabaseLoadWorker


class BatchDetailWindow(QDialog):
    """
    Detailed inspection window for a single generation batch.
    """

    PAGE_SIZE = 10_000

    def __init__(
        self,
        batch: Dict[str, Any],
        db_manager: DatabaseManager,
        parent=None,
    ):
        super().__init__(parent)
        self.batch = batch
        self.db_manager = db_manager
        self.total_entries: int = max(0, int(batch.get("requested_entries", 0)))
        self.total_pages: int = max(1, (self.total_entries + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        self.current_page: int = 0
        self.load_worker: Optional[DatabaseLoadWorker] = None
        self.export_worker: Optional[BatchExportWorker] = None
        self.export_progress: Optional[QProgressDialog] = None

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(250)
        self._search_timer.timeout.connect(self._execute_search)

        self.setWindowTitle(
            f"Batch #{batch['id']} Details — AlphaNumeric Pattern Series Generator"
        )
        self.resize(1020, 700)
        self.setMinimumSize(820, 520)

        self.table_model = DatabaseEntriesTableModel(self)
        self._init_ui()
        self._load_current_view()

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_titlebar_theme(self, detect_active_theme_mode(self))

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 18, 18, 18)
        main_layout.setSpacing(12)

        # Header Info Card
        header_card = QFrame()
        header_card.setObjectName("CardFrame")
        header_layout = QVBoxLayout(header_card)
        header_layout.setContentsMargins(16, 14, 16, 14)
        header_layout.setSpacing(8)

        top_info_row = QHBoxLayout()
        batch_badge = QLabel(f"BATCH #{self.batch['id']}")
        batch_badge.setObjectName("BadgeLabel")
        top_info_row.addWidget(batch_badge)

        created_label = QLabel(f"Created: {self.batch.get('created_at', '')}")
        created_label.setObjectName("HeaderSubtitle")
        top_info_row.addWidget(created_label)
        top_info_row.addStretch()

        header_layout.addLayout(top_info_row)

        details_row = QHBoxLayout()
        details_row.setSpacing(24)

        start_lbl = QLabel(f"<b>Starting Value:</b> {self.batch.get('starting_code', '')}")
        mantra_val = self.batch.get("mantra_text", "") or "(None)"
        mantra_lbl = QLabel(f"<b>Mantra / Doc Text:</b> {mantra_val}")
        entries_lbl = QLabel(f"<b>Total Entries:</b> {format_scale_label(self.total_entries)}")
        entries_lbl.setToolTip(f"{self.total_entries:,}")
        range_lbl = QLabel(
            f"<b>Sequence Range:</b> {self.batch.get('first_sequence', '')} ➔ {self.batch.get('last_sequence', '')}"
        )

        details_row.addWidget(start_lbl)
        details_row.addWidget(mantra_lbl)
        details_row.addWidget(entries_lbl)
        details_row.addWidget(range_lbl)
        details_row.addStretch()

        header_layout.addLayout(details_row)
        main_layout.addWidget(header_card)

        # Search & Jump Bar Card
        search_card = QFrame()
        search_card.setObjectName("CardFrame")
        search_layout = QHBoxLayout(search_card)
        search_layout.setContentsMargins(14, 10, 14, 10)
        search_layout.setSpacing(10)

        search_label = QLabel("Search entries:")
        search_label.setObjectName("SectionHeader")
        search_layout.addWidget(search_label)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter by sequence or expression text (searches first 100k, max 5,000 matches)...")
        self.search_input.textChanged.connect(self._on_search_changed)
        self.search_input.returnPressed.connect(self._execute_search)
        search_layout.addWidget(self.search_input, stretch=2)

        jump_lbl = QLabel("Go to Entry #:")
        jump_lbl.setObjectName("SectionHeader")
        search_layout.addWidget(jump_lbl)

        self.jump_spin = BigIntSpinBox()
        self.jump_spin.setRange(1, max(1, self.total_entries))
        self.jump_spin.setValue(1)
        self.jump_spin.setMinimumWidth(190)
        search_layout.addWidget(self.jump_spin)

        jump_btn = QPushButton("Go")
        jump_btn.clicked.connect(self._jump_to_entry)
        search_layout.addWidget(jump_btn)

        self.count_badge = QLabel("Ready")
        self.count_badge.setObjectName("BadgeLabel")
        search_layout.addWidget(self.count_badge)

        main_layout.addWidget(search_card)

        # Spreadsheet Table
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
        self.table_view.setColumnWidth(0, 170)
        self.table_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table_view.customContextMenuRequested.connect(self._on_table_context_menu)

        main_layout.addWidget(self.table_view, stretch=1)

        # Pagination Bar
        page_row = QHBoxLayout()
        page_row.setSpacing(8)

        self.first_page_btn = QPushButton("« First")
        self.first_page_btn.clicked.connect(self._first_page)
        page_row.addWidget(self.first_page_btn)

        self.prev_page_btn = QPushButton("‹ Prev")
        self.prev_page_btn.clicked.connect(self._prev_page)
        page_row.addWidget(self.prev_page_btn)

        self.page_info_lbl = QLabel("")
        self.page_info_lbl.setObjectName("HeaderSubtitle")
        page_row.addWidget(self.page_info_lbl)

        self.next_page_btn = QPushButton("Next ›")
        self.next_page_btn.clicked.connect(self._next_page)
        page_row.addWidget(self.next_page_btn)

        self.last_page_btn = QPushButton("Last »")
        self.last_page_btn.clicked.connect(self._last_page)
        page_row.addWidget(self.last_page_btn)

        page_row.addStretch()
        main_layout.addLayout(page_row)

        # Bottom Action Bar
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(10)

        self.copy_btn = QPushButton("Copy Displayed Rows")
        self.copy_btn.clicked.connect(self._copy_rows)
        bottom_row.addWidget(self.copy_btn)

        self.export_txt_btn = QPushButton("Export TXT")
        self.export_txt_btn.clicked.connect(self._export_txt)
        bottom_row.addWidget(self.export_txt_btn)

        self.export_csv_btn = QPushButton("Export CSV")
        self.export_csv_btn.clicked.connect(self._export_csv)
        bottom_row.addWidget(self.export_csv_btn)

        self.export_range_btn = QPushButton("Export Range...")
        self.export_range_btn.clicked.connect(self._export_range)
        bottom_row.addWidget(self.export_range_btn)

        bottom_row.addStretch()

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        bottom_row.addWidget(close_btn)

        main_layout.addLayout(bottom_row)

    def _load_current_view(self):
        search_term = self.search_input.text().strip()
        if search_term:
            self._load_search_entries(search_term)
        else:
            self._load_virtual_page()

    def _load_virtual_page(self):
        if self.load_worker and self.load_worker.isRunning():
            self.load_worker.cancel()

        offset = self.current_page * self.PAGE_SIZE
        self.table_model.set_virtual_page(
            starting_code=self.batch["starting_code"],
            total_entries=self.total_entries,
            page_offset=offset,
            page_size=self.PAGE_SIZE,
            mode=self.batch.get("progression_mode") or "alpha_bijective",
            stride=int(self.batch.get("stride") or 1),
            mantra=self.batch.get("mantra_text") or "",
        )
        start_num = offset + 1 if self.total_entries > 0 else 0
        end_num = min(self.total_entries, offset + self.PAGE_SIZE)
        self.count_badge.setText(
            f"Entries {format_scale_label(start_num)}–{format_scale_label(end_num)} of {format_scale_label(self.total_entries)}"
        )
        self._update_pagination_controls(is_search=False)

    def _update_pagination_controls(self, is_search: bool):
        if is_search:
            self.first_page_btn.setEnabled(False)
            self.prev_page_btn.setEnabled(False)
            self.next_page_btn.setEnabled(False)
            self.last_page_btn.setEnabled(False)
            self.page_info_lbl.setText("Search filter active (showing matching entries)")
        else:
            self.first_page_btn.setEnabled(self.current_page > 0)
            self.prev_page_btn.setEnabled(self.current_page > 0)
            self.next_page_btn.setEnabled(self.current_page + 1 < self.total_pages)
            self.last_page_btn.setEnabled(self.current_page + 1 < self.total_pages)
            self.page_info_lbl.setText(
                f"Page {self.current_page + 1:,} of {self.total_pages:,} ({self.PAGE_SIZE:,} rows/page)"
            )

    def _first_page(self):
        self.current_page = 0
        self._load_virtual_page()

    def _prev_page(self):
        if self.current_page > 0:
            self.current_page -= 1
            self._load_virtual_page()

    def _next_page(self):
        if self.current_page + 1 < self.total_pages:
            self.current_page += 1
            self._load_virtual_page()

    def _last_page(self):
        self.current_page = max(0, self.total_pages - 1)
        self._load_virtual_page()

    def _jump_to_entry(self):
        if self.search_input.text().strip():
            self.search_input.blockSignals(True)
            self.search_input.clear()
            self.search_input.blockSignals(False)

        target_entry = self.jump_spin.value()
        page_idx = (target_entry - 1) // self.PAGE_SIZE
        row_idx = (target_entry - 1) % self.PAGE_SIZE
        self.current_page = max(0, min(page_idx, self.total_pages - 1))
        self._load_virtual_page()
        if 0 <= row_idx < self.table_model.rowCount():
            model_idx = self.table_model.index(row_idx, 0)
            self.table_view.selectRow(row_idx)
            self.table_view.scrollTo(model_idx, QTableView.ScrollHint.PositionAtCenter)

    def _on_search_changed(self, text: str):
        self._search_timer.start()

    def _execute_search(self):
        term = self.search_input.text().strip()
        if not term:
            self._load_virtual_page()
        else:
            self._load_search_entries(term)

    def _load_search_entries(self, search_term: str):
        self.count_badge.setText("Searching...")
        self._update_pagination_controls(is_search=True)
        if self.load_worker and self.load_worker.isRunning():
            self.load_worker.cancel()

        self.load_worker = DatabaseLoadWorker(
            self.db_manager,
            self.batch["id"],
            search_term=search_term,
            limit=5_000,
            offset=0,
            parent=self,
        )
        self.load_worker.finished.connect(self._on_entries_loaded)
        self.load_worker.error.connect(self._on_entries_error)
        self.load_worker.start()

    def _on_entries_loaded(self, entries: List[Dict[str, Any]]):
        # Ignore stale search result if search box was cleared while worker ran
        if not self.search_input.text().strip():
            return
        self.table_model.set_entries(entries)
        total = len(entries)
        self.count_badge.setText(f"{total:,} match(es) shown")

    def _on_entries_error(self, err_msg: str):
        self.count_badge.setText("Error loading entries")
        QMessageBox.critical(self, "Load Error", f"Failed to load entries:\n{err_msg}")

    def _copy_rows(self):
        selected = self.table_view.selectionModel().selectedIndexes()
        text = self.table_model.get_tsv_for_selection(selected)
        if not text:
            QMessageBox.information(self, "Nothing to Copy", "No entries available to copy.")
            return

        QGuiApplication.clipboard().setText(text)
        count = len(text.splitlines())
        QMessageBox.information(
            self, "Copied", f"Copied {count:,} row(s) to clipboard (tab-separated)."
        )

    def _on_table_context_menu(self, pos) -> None:
        idx = self.table_view.indexAt(pos)
        if not idx.isValid():
            return
        seq, expr = self.table_model.get_row_values(idx.row())
        menu = QMenu(self)
        act_seq = menu.addAction(f"Copy Sequence ({seq[:24]})")
        act_expr = menu.addAction("Copy Formatted Expression")
        act_row = menu.addAction("Copy Full Row (TSV)")
        chosen = menu.exec(self.table_view.viewport().mapToGlobal(pos))
        if chosen == act_seq:
            QGuiApplication.clipboard().setText(seq)
        elif chosen == act_expr:
            QGuiApplication.clipboard().setText(expr)
        elif chosen == act_row:
            QGuiApplication.clipboard().setText(f"{seq}\t{expr}")

    def _start_streaming_export(
        self,
        fmt: str,
        start_k: int = 1,
        end_k: Optional[int] = None,
        compress_gzip: bool = False,
        split_max_rows: int = 0,
        write_sha256: bool = False,
    ):
        if self.total_entries == 0:
            QMessageBox.information(self, "Empty", "No entries to export.")
            return

        k1 = max(1, int(start_k))
        k2 = min(self.total_entries, int(end_k)) if end_k is not None else self.total_entries
        slice_count = max(0, k2 - k1 + 1)

        if slice_count > 500_000:
            est_gb_int = max(0, (slice_count * 80) // (1024 ** 3))
            est_str = f"~{format_scale_label(est_gb_int)} GB" if est_gb_int >= 1 else "~0.05 GB"
            confirm = QMessageBox.warning(
                self,
                "Large Batch Export Warning",
                f"Export selection contains {format_scale_label(slice_count)} entries.\n"
                f"Exporting will generate {est_str} on disk and may take considerable time.\n\n"
                "Do you want to proceed with exporting?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if confirm != QMessageBox.StandardButton.Yes:
                return

        gz_ext = ".gz" if compress_gzip else ""
        ext_map = {
            "csv": ("CSV Files (*.csv *.csv.gz);;All Files (*.*)", "Export Batch as CSV"),
            "jsonl": ("JSON Lines (*.jsonl *.jsonl.gz);;All Files (*.*)", "Export Batch as JSONL"),
            "sql": ("SQL Script (*.sql *.sql.gz);;All Files (*.*)", "Export Batch as SQL"),
            "html": ("HTML Report (*.html *.html.gz);;All Files (*.*)", "Export Batch as HTML"),
            "txt": ("Text Files (*.txt *.txt.gz);;All Files (*.*)", "Export Batch as TXT"),
        }
        filter_str, dialog_title = ext_map.get(fmt, ("Text Files (*.txt *.txt.gz);;All Files (*.*)", "Export Batch"))
        default_name = f"batch_{self.batch['id']}_{self.batch.get('starting_code', 'series')}.{fmt}{gz_ext}"
        file_path, _ = QFileDialog.getSaveFileName(
            self, dialog_title, default_name, filter_str
        )
        if not file_path:
            return

        self.export_progress = QProgressDialog(
            f"Exporting {format_scale_label(slice_count)} entries...", "Cancel", 0, 1000, self
        )
        self.export_progress.setWindowModality(Qt.WindowModality.WindowModal)
        self.export_progress.setMinimumDuration(0)
        self.export_progress.setValue(0)

        self.export_worker = BatchExportWorker(
            self.db_manager,
            self.batch,
            file_path,
            fmt=fmt,
            start_k=k1,
            end_k=k2,
            compress_gzip=compress_gzip,
            split_max_rows=split_max_rows,
            write_sha256=write_sha256,
            parent=self,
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
                self, "Export Succeeded", f"Saved {written:,} entries to:\n{file_path}"
            )

    def _on_export_error(self, err_msg: str):
        if self.export_progress:
            self.export_progress.close()
            self.export_progress = None
        QMessageBox.critical(self, "Export Failed", f"Could not write file:\n{err_msg}")

    def _export_txt(self):
        self._start_streaming_export("txt")

    def _export_csv(self):
        self._start_streaming_export("csv")

    def _export_range(self):
        if self.total_entries == 0:
            QMessageBox.information(self, "Empty", "No entries to export.")
            return
        dlg = RangeExportDialog(
            self.total_entries,
            formats=("txt", "csv", "jsonl", "sql", "html"),
            db_manager=self.db_manager,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._start_streaming_export(
                dlg.selected_format,
                start_k=dlg.selected_start,
                end_k=dlg.selected_end,
                compress_gzip=dlg.compress_gzip,
                split_max_rows=dlg.split_max_rows,
                write_sha256=dlg.write_sha256,
            )

    def closeEvent(self, event):
        if self.load_worker and self.load_worker.isRunning():
            self.load_worker.cancel()
            self.load_worker.wait(1000)
        if self.export_worker and self.export_worker.isRunning():
            self.export_worker.cancel()
            self.export_worker.wait(2000)
        super().closeEvent(event)
