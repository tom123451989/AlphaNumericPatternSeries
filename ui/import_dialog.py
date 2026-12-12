"""
Database Import Dialog for AlphaNumeric Pattern Series Generator.

Allows users to import a database from a user-specified location with options to:
1. Merge / Append batches into the existing database.
2. Restore / Replace the current active database (with automated safety backup).
"""

import os
from typing import Any, Dict, Optional
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
)

from database.database_manager import DatabaseManager
from ui.styles import apply_windows_titlebar_theme, detect_active_theme_mode


class ImportDatabaseDialog(QDialog):
    """
    Dialog displaying imported database statistics and options to Merge or Restore.
    """

    def __init__(
        self,
        db_manager: DatabaseManager,
        import_file_path: str,
        db_info: Dict[str, Any],
        parent=None,
    ):
        super().__init__(parent)
        self.db_manager = db_manager
        self.import_file_path = import_file_path
        self.db_info = db_info
        self.import_result: Optional[Dict[str, Any]] = None

        self.setWindowTitle("Import Database — Options")
        self.resize(580, 420)
        self.setMinimumWidth(500)
        self._init_ui()

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_titlebar_theme(self, detect_active_theme_mode(self))

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        # Header Card
        header_card = QFrame()
        header_card.setObjectName("CardFrame")
        header_layout = QVBoxLayout(header_card)
        header_layout.setContentsMargins(14, 12, 14, 12)
        header_layout.setSpacing(4)

        title_lbl = QLabel("Database Import Tool")
        title_lbl.setObjectName("HeaderTitle")
        subtitle_lbl = QLabel("Review database details and choose how to import the data.")
        subtitle_lbl.setObjectName("HeaderSubtitle")
        header_layout.addWidget(title_lbl)
        header_layout.addWidget(subtitle_lbl)
        layout.addWidget(header_card)

        # File Info Card
        info_card = QFrame()
        info_card.setObjectName("CardFrame")
        info_layout = QVBoxLayout(info_card)
        info_layout.setContentsMargins(14, 12, 14, 12)
        info_layout.setSpacing(6)

        info_header = QLabel("DATABASE FILE DETAILS")
        info_header.setObjectName("SectionHeader")
        info_layout.addWidget(info_header)

        # File path
        filename = os.path.basename(self.import_file_path)
        file_size_kb = self.db_info.get("file_size_bytes", 0) / 1024
        size_str = (
            f"{file_size_kb / 1024:.2f} MB" if file_size_kb >= 1024 else f"{file_size_kb:.1f} KB"
        )

        batches_cnt = self.db_info.get("batches_count", 0)
        entries_cnt = self.db_info.get("entries_count", 0)
        codes = self.db_info.get("starting_codes", [])
        codes_str = ", ".join(codes[:5]) + ("..." if len(codes) > 5 else "") if codes else "None"

        path_lbl = QLabel(f"<b>File:</b> {filename} ({size_str})<br><b>Path:</b> {self.import_file_path}")
        path_lbl.setWordWrap(True)
        info_layout.addWidget(path_lbl)

        stats_lbl = QLabel(
            f"<b>Batches:</b> {batches_cnt:,} &nbsp;|&nbsp; "
            f"<b>Total Entries:</b> {entries_cnt:,} &nbsp;|&nbsp; "
            f"<b>Starting Codes:</b> {codes_str}"
        )
        info_layout.addWidget(stats_lbl)
        layout.addWidget(info_card)

        # Import Mode Options Card
        mode_card = QFrame()
        mode_card.setObjectName("CardFrame")
        mode_layout = QVBoxLayout(mode_card)
        mode_layout.setContentsMargins(14, 12, 14, 12)
        mode_layout.setSpacing(10)

        mode_header = QLabel("CHOOSE IMPORT METHOD")
        mode_header.setObjectName("SectionHeader")
        mode_layout.addWidget(mode_header)

        self.radio_merge = QRadioButton("Merge / Append into Current Database (Recommended)")
        self.radio_merge.setChecked(True)
        merge_desc = QLabel(
            "&nbsp;&nbsp;&nbsp;&nbsp;Imports all batches and entries into your existing database without deleting "
            "or modifying any existing data. New unique IDs are assigned."
        )
        merge_desc.setObjectName("HeaderSubtitle")
        merge_desc.setWordWrap(True)
        mode_layout.addWidget(self.radio_merge)
        mode_layout.addWidget(merge_desc)

        self.radio_restore = QRadioButton("Restore / Replace Current Database")
        restore_desc = QLabel(
            "&nbsp;&nbsp;&nbsp;&nbsp;Replaces your active database completely with this backup file. "
            "A safety snapshot of your current database will be saved automatically first."
        )
        restore_desc.setObjectName("HeaderSubtitle")
        restore_desc.setWordWrap(True)
        mode_layout.addWidget(self.radio_restore)
        mode_layout.addWidget(restore_desc)

        layout.addWidget(mode_card)

        # Action Buttons
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        btn_layout.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        self.proceed_btn = QPushButton("Proceed with Import")
        self.proceed_btn.setObjectName("PrimaryButton")
        self.proceed_btn.setMinimumHeight(34)
        self.proceed_btn.clicked.connect(self._do_import)
        btn_layout.addWidget(self.proceed_btn)

        layout.addLayout(btn_layout)

    def _do_import(self):
        if self.radio_merge.isChecked():
            # Merge mode
            try:
                b_cnt, e_cnt = self.db_manager.merge_database(self.import_file_path)
                self.import_result = {
                    "mode": "merge",
                    "batches_imported": b_cnt,
                    "entries_imported": e_cnt,
                }
                QMessageBox.information(
                    self,
                    "Import Successful",
                    f"Successfully merged {b_cnt:,} batch(es) and {e_cnt:,} entries into the database.",
                )
                self.accept()
            except Exception as exc:
                QMessageBox.critical(
                    self, "Import Failed", f"An error occurred while merging database:\n{exc}"
                )
        else:
            # Restore mode
            confirm = QMessageBox.warning(
                self,
                "Confirm Database Replacement",
                "Are you sure you want to replace your active database with this backup?\n\n"
                "A safety backup of your existing database will be created before replacing.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if confirm != QMessageBox.StandardButton.Yes:
                return

            try:
                ok, msg, safety_path = self.db_manager.restore_database(
                    self.import_file_path, create_safety_backup=True
                )
                if ok:
                    self.import_result = {
                        "mode": "restore",
                        "safety_backup_path": safety_path,
                        "message": msg,
                    }
                    extra = f"\n\nSafety backup created at:\n{safety_path}" if safety_path else ""
                    QMessageBox.information(
                        self, "Restore Successful", f"{msg}{extra}"
                    )
                    self.accept()
                else:
                    QMessageBox.critical(self, "Restore Failed", msg)
            except Exception as exc:
                QMessageBox.critical(
                    self, "Restore Failed", f"An error occurred while restoring database:\n{exc}"
                )
