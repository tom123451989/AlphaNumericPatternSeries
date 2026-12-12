"""
Database Chunking & Auto-Split Configuration Dialog.

Allows the user to:
- View current active database size vs. archived chunks in chunks/
- Configure automatic database splitting thresholds (max batches / max MB per chunk)
- Manually split an existing large database into smaller, self-contained SQLite chunk files
  and compact the active database without losing any batches or history.
"""

import os
from typing import Optional
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from database.database_manager import DatabaseManager
from ui.styles import apply_windows_titlebar_theme, detect_active_theme_mode
from ui.workers import DatabaseSplitWorker


def _fmt_size(size_bytes: int) -> str:
    kb = size_bytes / 1024
    if kb >= 1024 * 1024:
        return f"{kb / (1024 * 1024):.2f} GB"
    if kb >= 1024:
        return f"{kb / 1024:.2f} MB"
    return f"{kb:.1f} KB"


class DbChunksDialog(QDialog):
    """
    Dialog to configure Auto-Split thresholds and manually split/compact the database.
    """

    def __init__(self, db_manager: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.split_performed: bool = False
        self.split_worker: Optional[DatabaseSplitWorker] = None
        self.progress_dlg: Optional[QProgressDialog] = None

        self.setWindowTitle("Database Chunks & Auto-Split — AlphaNumeric Pattern Series Generator")
        self.resize(620, 480)
        self.setMinimumWidth(540)

        self._init_ui()
        self._refresh_stats()

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_titlebar_theme(self, detect_active_theme_mode(self))

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        # Header
        header_card = QFrame()
        header_card.setObjectName("CardFrame")
        header_layout = QVBoxLayout(header_card)
        header_layout.setContentsMargins(14, 12, 14, 12)
        header_layout.setSpacing(4)

        title = QLabel("Database Chunking & Auto-Split")
        title.setObjectName("HeaderTitle")
        subtitle = QLabel(
            "Keep your active database small and fast by automatically archiving older batches "
            "into compact, self-contained SQLite chunk files."
        )
        subtitle.setObjectName("HeaderSubtitle")
        subtitle.setWordWrap(True)
        header_layout.addWidget(title)
        header_layout.addWidget(subtitle)
        layout.addWidget(header_card)

        # Current Storage Stats Card
        stats_card = QFrame()
        stats_card.setObjectName("CardFrame")
        stats_layout = QVBoxLayout(stats_card)
        stats_layout.setContentsMargins(14, 12, 14, 12)
        stats_layout.setSpacing(6)

        stats_hdr = QLabel("CURRENT DATABASE STORAGE")
        stats_hdr.setObjectName("SectionHeader")
        stats_layout.addWidget(stats_hdr)

        self.active_stats_lbl = QLabel("")
        self.active_stats_lbl.setWordWrap(True)
        self.shards_stats_lbl = QLabel("")
        self.shards_stats_lbl.setWordWrap(True)
        self.chunks_dir_lbl = QLabel(f"<b>Chunks Folder:</b> {self.db_manager.get_chunks_dir()}")
        self.chunks_dir_lbl.setObjectName("HeaderSubtitle")
        self.chunks_dir_lbl.setWordWrap(True)

        stats_layout.addWidget(self.active_stats_lbl)
        stats_layout.addWidget(self.shards_stats_lbl)
        stats_layout.addWidget(self.chunks_dir_lbl)
        layout.addWidget(stats_card)

        # Auto-Split Settings Card
        cfg_card = QFrame()
        cfg_card.setObjectName("CardFrame")
        cfg_layout = QVBoxLayout(cfg_card)
        cfg_layout.setContentsMargins(14, 12, 14, 12)
        cfg_layout.setSpacing(10)

        cfg_hdr = QLabel("CHUNK SIZE & AUTO-SPLIT SETTINGS")
        cfg_hdr.setObjectName("SectionHeader")
        cfg_layout.addWidget(cfg_hdr)

        settings = self.db_manager.get_split_settings()

        self.auto_split_chk = QCheckBox(
            "Automatically split active database into chunks when limits are exceeded (Recommended)"
        )
        self.auto_split_chk.setChecked(settings["auto_split_enabled"])
        cfg_layout.addWidget(self.auto_split_chk)

        row_batches = QHBoxLayout()
        lbl_batches = QLabel("Max Batches per Chunk:")
        lbl_batches.setFixedWidth(180)
        self.max_batches_spin = QSpinBox()
        self.max_batches_spin.setRange(500, 100_000)
        self.max_batches_spin.setSingleStep(1_000)
        self.max_batches_spin.setValue(settings["chunk_max_batches"])
        row_batches.addWidget(lbl_batches)
        row_batches.addWidget(self.max_batches_spin)
        row_batches.addWidget(QLabel("batches (default: 25,000)"))
        row_batches.addStretch()
        cfg_layout.addLayout(row_batches)

        row_mb = QHBoxLayout()
        lbl_mb = QLabel("Max Chunk File Size (MB):")
        lbl_mb.setFixedWidth(180)
        self.max_mb_spin = QSpinBox()
        self.max_mb_spin.setRange(2, 500)
        self.max_mb_spin.setSingleStep(5)
        self.max_mb_spin.setValue(settings["chunk_max_mb"])
        row_mb.addWidget(lbl_mb)
        row_mb.addWidget(self.max_mb_spin)
        row_mb.addWidget(QLabel("MB (default: 10 MB)"))
        row_mb.addStretch()
        cfg_layout.addLayout(row_mb)

        layout.addWidget(cfg_card)

        # Actions Row
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.split_now_btn = QPushButton("Split Database into Chunks Now")
        self.split_now_btn.setObjectName("PrimaryButton")
        self.split_now_btn.setMinimumHeight(36)
        self.split_now_btn.clicked.connect(self._split_now)
        btn_row.addWidget(self.split_now_btn)

        self.save_cfg_btn = QPushButton("Save Settings")
        self.save_cfg_btn.setMinimumHeight(36)
        self.save_cfg_btn.clicked.connect(self._save_settings)
        btn_row.addWidget(self.save_cfg_btn)

        btn_row.addStretch()

        close_btn = QPushButton("Close")
        close_btn.setMinimumHeight(36)
        close_btn.clicked.connect(self._on_close)
        btn_row.addWidget(close_btn)

        layout.addLayout(btn_row)

    def _refresh_stats(self):
        active_bytes = (
            os.path.getsize(self.db_manager.db_path)
            if os.path.isfile(self.db_manager.db_path)
            else 0
        )
        active_batches = self.db_manager.get_batches_count()
        self.active_stats_lbl.setText(
            f"<b>Active Database:</b> {active_batches:,} batch(es) &nbsp;|&nbsp; Size: {_fmt_size(active_bytes)}"
        )

        shards = self.db_manager.get_shards()
        existing = [s for s in shards if s.get("exists")]
        archived_batches = sum(s.get("batch_count", 0) for s in existing)
        archived_bytes = sum(s.get("file_size_bytes", 0) for s in existing)
        self.shards_stats_lbl.setText(
            f"<b>Archived Chunks:</b> {len(existing):,} chunk file(s) &nbsp;|&nbsp; "
            f"{archived_batches:,} batch(es) &nbsp;|&nbsp; Total Chunk Size: {_fmt_size(archived_bytes)}"
        )

    def _apply_settings_silent(self):
        self.db_manager.save_split_settings(
            enabled=self.auto_split_chk.isChecked(),
            max_batches=self.max_batches_spin.value(),
            max_mb=self.max_mb_spin.value(),
        )

    def _save_settings(self):
        self._apply_settings_silent()
        QMessageBox.information(
            self,
            "Settings Saved",
            f"Auto-Split settings saved:\n\n"
            f"Enabled: {'Yes' if self.auto_split_chk.isChecked() else 'No'}\n"
            f"Max Batches per Chunk: {self.max_batches_spin.value():,}\n"
            f"Max Chunk Size: {self.max_mb_spin.value()} MB",
        )

    def _split_now(self):
        self._apply_settings_silent()
        max_batches = self.max_batches_spin.value()
        max_mb = self.max_mb_spin.value()

        self.split_now_btn.setEnabled(False)
        self.save_cfg_btn.setEnabled(False)

        self.progress_dlg = QProgressDialog(
            "Splitting database into compact chunks...", None, 0, 100, self
        )
        self.progress_dlg.setWindowModality(Qt.WindowModality.WindowModal)
        self.progress_dlg.setMinimumDuration(0)
        self.progress_dlg.setCancelButton(None)
        self.progress_dlg.setValue(0)

        self.split_worker = DatabaseSplitWorker(
            self.db_manager,
            max_batches=max_batches,
            max_mb=max_mb,
            vacuum_after=True,
            parent=self,
        )
        self.split_worker.progress.connect(self._on_split_progress)
        self.split_worker.finished.connect(self._on_split_finished)
        self.split_worker.error.connect(self._on_split_error)
        self.split_worker.start()

    def _on_split_progress(self, current: int, total: int, message: str):
        if self.progress_dlg:
            self.progress_dlg.setValue(min(current, total))
            self.progress_dlg.setLabelText(message)

    def _on_split_finished(self, result: dict):
        if self.progress_dlg:
            self.progress_dlg.close()
            self.progress_dlg = None

        self.split_now_btn.setEnabled(True)
        self.save_cfg_btn.setEnabled(True)
        self._refresh_stats()

        chunks_created = result.get("chunks_created", 0)
        batches_moved = result.get("batches_moved", 0)
        active_rem = result.get("active_remaining", 0)
        before_str = _fmt_size(result.get("size_before", 0))
        after_str = _fmt_size(result.get("size_after", 0))

        if chunks_created > 0 or result.get("size_after", 0) < result.get("size_before", 0):
            self.split_performed = True

        if chunks_created == 0:
            QMessageBox.information(
                self,
                "Database Optimized",
                f"Active database is already within your chunk thresholds ({active_rem:,} batches).\n\n"
                f"Size before: {before_str}\n"
                f"Size after optimization & VACUUM: {after_str}",
            )
        else:
            QMessageBox.information(
                self,
                "Database Split Complete",
                f"Successfully split database into {chunks_created:,} chunk file(s)!\n\n"
                f"Batches archived to chunks: {batches_moved:,}\n"
                f"Remaining batches in Active DB: {active_rem:,}\n"
                f"Active DB size: {before_str} ➔ {after_str}\n\n"
                f"Chunks Folder:\n{self.db_manager.get_chunks_dir()}",
            )

    def _on_split_error(self, err_msg: str):
        if self.progress_dlg:
            self.progress_dlg.close()
            self.progress_dlg = None
        self.split_now_btn.setEnabled(True)
        self.save_cfg_btn.setEnabled(True)
        QMessageBox.critical(self, "Split Failed", f"Could not split database:\n{err_msg}")

    def _on_close(self):
        if self.split_performed:
            self.accept()
        else:
            self.reject()

    def closeEvent(self, event):
        if self.split_worker and self.split_worker.isRunning():
            self.split_worker.wait(2000)
        super().closeEvent(event)
