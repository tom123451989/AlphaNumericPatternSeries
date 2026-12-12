"""
Cloud Backup & Import Dialog for AlphaNumeric Pattern Series Generator.

Supports:
- Auto-detected desktop cloud folders: Microsoft OneDrive, Google Drive, Dropbox,
  iCloud Drive, Box, MEGA, pCloud, Nextcloud, or any custom folder
- One-click transactional SQLite backup (with optional archived chunks/ shards)
- Optional automatic cloud mirror backup whenever new series are saved
- Browsing & restoring/merging backups stored inside a synced cloud folder
- Importing directly from shared cloud URLs (Dropbox, Google Drive, OneDrive, HTTPS)
"""

import os
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from core.cloud_sync import (
    BACKUP_SUBFOLDER_NAME,
    build_cloud_backup_filename,
    detect_cloud_providers,
    list_cloud_backups,
)
from database.database_manager import DatabaseManager
from ui.db_chunks_dialog import _fmt_size
from ui.fluent_widgets import ModularCard, StatusBadge
from ui.import_dialog import ImportDatabaseDialog
from ui.styles import apply_windows_titlebar_theme, detect_active_theme_mode
from ui.workers import CloudBackupWorker, CloudDownloadWorker


class CloudSyncDialog(QDialog):
    """
    Windows 11 Fluent dialog for backing up and importing series databases
    via OneDrive, Google Drive, Dropbox, other sync folders, or shared cloud URLs.
    """

    def __init__(self, db_manager: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.import_performed: bool = False
        self.backup_worker: Optional[CloudBackupWorker] = None
        self.download_worker: Optional[CloudDownloadWorker] = None
        self.providers: List[Dict[str, Any]] = detect_cloud_providers()

        self.setWindowTitle("Cloud Backup & Import (OneDrive / Google Drive / Dropbox)")
        self.resize(840, 680)
        self.setMinimumSize(700, 560)

        self._init_ui()
        self._load_saved_preferences()
        self.refresh_cloud_backups()

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_titlebar_theme(self, detect_active_theme_mode(self))

    def closeEvent(self, event):
        if self.backup_worker and self.backup_worker.isRunning():
            self.backup_worker.wait(1500)
        if self.download_worker and self.download_worker.isRunning():
            self.download_worker.cancel()
            self.download_worker.wait(1500)
        super().closeEvent(event)

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)

        # 1. Header Card
        header_card = ModularCard(
            "Cloud Database Backup & Sync",
            f"{len(self.providers)} Drive(s) Detected" if self.providers else "Manual / URL Mode",
            padding=16,
            spacing=6,
        )
        self.header_badge = header_card.badge_label
        subtitle = QLabel(
            "Back up or import your SQLite database across Microsoft OneDrive, Google Drive, Dropbox, "
            "iCloud Drive, Box, custom sync folders, or shared cloud download URLs."
        )
        subtitle.setObjectName("HeaderSubtitle")
        subtitle.setWordWrap(True)
        header_card.body_layout.addWidget(subtitle)
        layout.addWidget(header_card)

        # 2. Provider & Sync Folder Card
        sync_card = ModularCard("1. Cloud Destination & Auto-Sync", "", padding=16, spacing=10)

        prov_row = QHBoxLayout()
        prov_row.setSpacing(8)
        prov_lbl = QLabel("Cloud Service:")
        prov_lbl.setObjectName("SectionHeader")
        prov_row.addWidget(prov_lbl)

        self.provider_combo = QComboBox()
        for p in self.providers:
            self.provider_combo.addItem(f"{p['name']} ({p['root_path']})", userData=p)
        self.provider_combo.addItem("Custom Cloud / Sync Folder...", userData={"id": "custom", "backup_dir": ""})
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        prov_row.addWidget(self.provider_combo, stretch=1)
        sync_card.body_layout.addLayout(prov_row)

        folder_row = QHBoxLayout()
        folder_row.setSpacing(8)
        folder_lbl = QLabel("Backup Folder:")
        folder_lbl.setObjectName("SectionHeader")
        folder_row.addWidget(folder_lbl)

        self.folder_input = QLineEdit()
        self.folder_input.setPlaceholderText("Select a OneDrive, Google Drive, Dropbox, or custom folder...")
        self.folder_input.textChanged.connect(self._on_folder_text_changed)
        folder_row.addWidget(self.folder_input, stretch=1)

        self.browse_btn = QPushButton("Browse...")
        self.browse_btn.clicked.connect(self._browse_folder)
        folder_row.addWidget(self.browse_btn)

        self.open_folder_btn = QPushButton("Open Folder")
        self.open_folder_btn.clicked.connect(self._open_cloud_folder)
        folder_row.addWidget(self.open_folder_btn)
        sync_card.body_layout.addLayout(folder_row)

        opts_row = QHBoxLayout()
        opts_row.setSpacing(16)
        self.auto_backup_chk = QCheckBox("Auto-mirror latest backup to this cloud folder after saving batches")
        self.auto_backup_chk.stateChanged.connect(self._save_preferences)
        opts_row.addWidget(self.auto_backup_chk)

        self.include_chunks_chk = QCheckBox("Also include archived chunks/ files")
        self.include_chunks_chk.setChecked(True)
        opts_row.addWidget(self.include_chunks_chk)
        opts_row.addStretch()
        sync_card.body_layout.addLayout(opts_row)

        backup_row = QHBoxLayout()
        backup_row.setSpacing(10)
        self.backup_now_btn = QPushButton("Backup Database to Cloud Now")
        self.backup_now_btn.setObjectName("PrimaryButton")
        self.backup_now_btn.setMinimumHeight(36)
        self.backup_now_btn.clicked.connect(self.start_cloud_backup)
        backup_row.addWidget(self.backup_now_btn)

        self.backup_progress = QProgressBar()
        self.backup_progress.setRange(0, 100)
        self.backup_progress.setVisible(False)
        self.backup_progress.setFixedWidth(180)
        backup_row.addWidget(self.backup_progress)

        self.backup_status_lbl = QLabel("Ready")
        self.backup_status_lbl.setObjectName("HeaderSubtitle")
        backup_row.addWidget(self.backup_status_lbl, stretch=1)
        sync_card.body_layout.addLayout(backup_row)

        layout.addWidget(sync_card)

        # 3. Cloud Folder Backups Table (Import / Restore)
        list_card = ModularCard("2. Available Backups in Cloud Folder", "0 files", padding=16, spacing=10)
        self.list_badge = list_card.badge_label

        self.backups_table = QTableWidget(0, 3)
        self.backups_table.setHorizontalHeaderLabels(["Backup File", "Modified", "Size"])
        self.backups_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.backups_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.backups_table.verticalHeader().setVisible(False)
        self.backups_table.verticalHeader().setDefaultSectionSize(30)
        hdr = self.backups_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.backups_table.setColumnWidth(1, 160)
        self.backups_table.setColumnWidth(2, 100)
        self.backups_table.setMinimumHeight(140)
        self.backups_table.doubleClicked.connect(self.import_selected_cloud_backup)
        list_card.body_layout.addWidget(self.backups_table, stretch=1)

        list_actions = QHBoxLayout()
        list_actions.setSpacing(8)
        self.import_selected_btn = QPushButton("Import / Restore Selected Backup...")
        self.import_selected_btn.setObjectName("SuccessButton")
        self.import_selected_btn.setMinimumHeight(34)
        self.import_selected_btn.clicked.connect(self.import_selected_cloud_backup)
        list_actions.addWidget(self.import_selected_btn)

        refresh_btn = QPushButton("Refresh List")
        refresh_btn.setMinimumHeight(34)
        refresh_btn.clicked.connect(self.refresh_cloud_backups)
        list_actions.addWidget(refresh_btn)
        list_actions.addStretch()
        list_card.body_layout.addLayout(list_actions)

        layout.addWidget(list_card, stretch=1)

        # 4. Cloud Share URL Import Card (Dropbox / Google Drive / OneDrive / HTTPS)
        url_card = ModularCard("3. Import from Cloud Share Link (Dropbox / Google Drive / OneDrive URL)", "", padding=16, spacing=8)
        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        self.share_url_input = QLineEdit()
        self.share_url_input.setPlaceholderText(
            "Paste a public Dropbox (?dl=0/1), Google Drive file share URL, or direct .sqlite3 HTTPS link..."
        )
        url_row.addWidget(self.share_url_input, stretch=1)

        self.download_url_btn = QPushButton("Download && Import...")
        self.download_url_btn.setMinimumHeight(34)
        self.download_url_btn.clicked.connect(self.import_from_share_url)
        url_row.addWidget(self.download_url_btn)
        url_card.body_layout.addLayout(url_row)

        self.url_status_lbl = QLabel("Supports public shared links from Dropbox, Google Drive, OneDrive, or HTTPS.")
        self.url_status_lbl.setObjectName("HeaderSubtitle")
        url_card.body_layout.addWidget(self.url_status_lbl)
        layout.addWidget(url_card)

        # Bottom Close
        bottom_row = QHBoxLayout()
        bottom_row.addStretch()
        close_btn = QPushButton("Close")
        close_btn.setMinimumHeight(34)
        close_btn.clicked.connect(self.accept)
        bottom_row.addWidget(close_btn)
        layout.addLayout(bottom_row)

    # ------------------------------------------------------------------
    # Preferences & Folder Resolution
    # ------------------------------------------------------------------

    def _load_saved_preferences(self) -> None:
        saved_folder = self.db_manager.get_setting("cloud_backup_folder", default="")
        saved_auto = self.db_manager.get_setting("cloud_auto_backup", default="0") == "1"

        self.auto_backup_chk.blockSignals(True)
        self.auto_backup_chk.setChecked(saved_auto)
        self.auto_backup_chk.blockSignals(False)

        if saved_folder:
            matched_idx = -1
            for i in range(self.provider_combo.count()):
                pdata = self.provider_combo.itemData(i)
                if pdata and pdata.get("backup_dir") and os.path.abspath(pdata["backup_dir"]).lower() == os.path.abspath(saved_folder).lower():
                    matched_idx = i
                    break
            self.provider_combo.blockSignals(True)
            if matched_idx >= 0:
                self.provider_combo.setCurrentIndex(matched_idx)
            else:
                self.provider_combo.setCurrentIndex(self.provider_combo.count() - 1)
            self.provider_combo.blockSignals(False)
            self.folder_input.setText(saved_folder)
        elif self.providers:
            self.provider_combo.setCurrentIndex(0)
            self.folder_input.setText(self.providers[0]["backup_dir"])

    def _save_preferences(self) -> None:
        folder = self.folder_input.text().strip()
        if folder:
            self.db_manager.set_setting("cloud_backup_folder", folder)
        self.db_manager.set_setting("cloud_auto_backup", "1" if self.auto_backup_chk.isChecked() else "0")

    def _on_provider_changed(self, index: int) -> None:
        pdata = self.provider_combo.itemData(index) or {}
        bdir = pdata.get("backup_dir", "")
        if bdir:
            self.folder_input.setText(bdir)
            self._save_preferences()
            self.refresh_cloud_backups()

    def _on_folder_text_changed(self, _text: str) -> None:
        self._save_preferences()
        self.refresh_cloud_backups()

    def _browse_folder(self) -> None:
        current = self.folder_input.text().strip() or os.path.expanduser("~")
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Cloud Sync Folder (OneDrive, Google Drive, Dropbox, etc.)", current
        )
        if not chosen:
            return
        if os.path.basename(chosen.rstrip("\\/")) != BACKUP_SUBFOLDER_NAME:
            chosen = os.path.join(chosen, BACKUP_SUBFOLDER_NAME)
        self.provider_combo.blockSignals(True)
        self.provider_combo.setCurrentIndex(self.provider_combo.count() - 1)
        self.provider_combo.blockSignals(False)
        self.folder_input.setText(chosen)
        self._save_preferences()
        self.refresh_cloud_backups()

    def _open_cloud_folder(self) -> None:
        folder = self.folder_input.text().strip()
        if not folder:
            return
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    # ------------------------------------------------------------------
    # Cloud Backup & Import Flows (Non-blocking QThread)
    # ------------------------------------------------------------------

    def refresh_cloud_backups(self) -> None:
        folder = self.folder_input.text().strip()
        items = list_cloud_backups(folder)
        self.backups_table.setRowCount(len(items))
        for r, item in enumerate(items):
            name_item = QTableWidgetItem(item["filename"])
            name_item.setData(Qt.ItemDataRole.UserRole, item["path"])
            mod_item = QTableWidgetItem(item["modified_str"])
            size_item = QTableWidgetItem(_fmt_size(item["size_bytes"]))
            for cell in (name_item, mod_item, size_item):
                cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.backups_table.setItem(r, 0, name_item)
            self.backups_table.setItem(r, 1, mod_item)
            self.backups_table.setItem(r, 2, size_item)

        self.list_badge.setText(f"{len(items)} file(s)")

    def start_cloud_backup(self) -> None:
        folder = self.folder_input.text().strip()
        if not folder:
            QMessageBox.warning(
                self, "Cloud Folder Required", "Please select or browse a cloud sync backup folder first."
            )
            return

        os.makedirs(folder, exist_ok=True)
        self._save_preferences()
        dest_file = os.path.join(folder, build_cloud_backup_filename())

        self.backup_now_btn.setEnabled(False)
        self.backup_progress.setVisible(True)
        self.backup_progress.setValue(0)
        self.backup_status_lbl.setText("Starting cloud backup...")

        self.backup_worker = CloudBackupWorker(
            db_manager=self.db_manager,
            dest_file=dest_file,
            include_chunks=self.include_chunks_chk.isChecked(),
            parent=self,
        )
        self.backup_worker.progress.connect(self._on_cloud_backup_progress)
        self.backup_worker.finished.connect(self._on_cloud_backup_finished)
        self.backup_worker.error.connect(self._on_cloud_backup_error)
        self.backup_worker.start()

    def _on_cloud_backup_progress(self, pct: int, msg: str) -> None:
        self.backup_progress.setValue(pct)
        self.backup_status_lbl.setText(msg)

    def _on_cloud_backup_finished(self, result: Dict[str, Any]) -> None:
        self.backup_now_btn.setEnabled(True)
        self.backup_progress.setVisible(False)
        dest_file = result.get("dest_file", "")
        size_str = _fmt_size(result.get("size_bytes", 0))
        chunks_cnt = result.get("chunks_copied", 0)
        extra = f" (+ {chunks_cnt} archived chunk(s))" if chunks_cnt else ""
        self.backup_status_lbl.setText(f"Saved: {os.path.basename(dest_file)} ({size_str})")
        self.refresh_cloud_backups()
        QMessageBox.information(
            self,
            "Cloud Backup Saved",
            f"Database backup written to your cloud sync folder:\n\n{dest_file}\n\n"
            f"Size: {size_str}{extra}\n"
            "Your desktop cloud client (OneDrive / Google Drive / Dropbox) will upload it automatically.",
        )

    def _on_cloud_backup_error(self, err_msg: str) -> None:
        self.backup_now_btn.setEnabled(True)
        self.backup_progress.setVisible(False)
        self.backup_status_lbl.setText("Backup failed")
        QMessageBox.critical(self, "Cloud Backup Failed", err_msg)

    def import_selected_cloud_backup(self) -> None:
        sel = self.backups_table.selectedItems()
        if not sel:
            QMessageBox.information(self, "No Backup Selected", "Select a backup file in the cloud list first.")
            return
        row = sel[0].row()
        file_path = self.backups_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        self._launch_import_validation(file_path)

    def _launch_import_validation(self, file_path: str) -> None:
        is_valid, err_msg, info = self.db_manager.validate_database_file(file_path)
        if not is_valid:
            QMessageBox.critical(
                self, "Invalid Cloud Backup", f"Cannot import selected file:\n\n{err_msg}"
            )
            return

        dlg = ImportDatabaseDialog(self.db_manager, file_path, info, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.import_performed = True
            self.backup_status_lbl.setText("Cloud database imported successfully!")

    def import_from_share_url(self) -> None:
        url = self.share_url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "URL Required", "Paste a cloud share link or HTTPS URL first.")
            return

        self.download_url_btn.setEnabled(False)
        self.url_status_lbl.setText("Downloading and verifying SQLite database from cloud link...")
        self.download_worker = CloudDownloadWorker(url, parent=self)
        self.download_worker.progress.connect(self._on_download_progress)
        self.download_worker.finished.connect(self._on_download_finished)
        self.download_worker.error.connect(self._on_download_error)
        self.download_worker.start()

    def _on_download_progress(self, downloaded: int, total: int) -> None:
        if total > 0:
            pct = int((downloaded / total) * 100)
            self.url_status_lbl.setText(f"Downloading: {_fmt_size(downloaded)} / {_fmt_size(total)} ({pct}%)")
        else:
            self.url_status_lbl.setText(f"Downloaded {_fmt_size(downloaded)}...")

    def _on_download_finished(self, temp_path: str, info: Dict[str, Any]) -> None:
        self.download_url_btn.setEnabled(True)
        self.url_status_lbl.setText(
            f"Verified ({info.get('batches_count', 0):,} batches). Choose Merge or Restore..."
        )
        try:
            dlg = ImportDatabaseDialog(self.db_manager, temp_path, info, parent=self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self.import_performed = True
                self.url_status_lbl.setText("Cloud link backup imported successfully!")
        finally:
            try:
                if os.path.isfile(temp_path):
                    os.remove(temp_path)
            except Exception:
                pass

    def _on_download_error(self, err_msg: str) -> None:
        self.download_url_btn.setEnabled(True)
        self.url_status_lbl.setText("Download failed")
        QMessageBox.critical(self, "Cloud Link Import Failed", err_msg)
