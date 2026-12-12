"""
Tests for Cloud Storage Backup & Import (OneDrive, Google Drive, Dropbox, URLs).
"""

import io
import json
import os
import time
import urllib.request
import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from core.cloud_sync import (
    BACKUP_SUBFOLDER_NAME,
    detect_cloud_providers,
    list_cloud_backups,
    normalize_cloud_download_url,
)
from database.database_manager import DatabaseManager
from ui.cloud_sync_dialog import CloudSyncDialog
from ui.database_window import DatabaseWindow
from ui.main_window import MainWindow
from ui.workers import CloudBackupWorker, CloudDownloadWorker


@pytest.fixture(scope="session")
def cloud_qapp():
    import gc
    from PySide6.QtCore import QEvent

    app = QApplication.instance()
    if not app:
        app = QApplication([])
    yield app
    for widget in list(app.topLevelWidgets()):
        widget.close()
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, int(QEvent.Type.DeferredDelete))
    app.processEvents()
    gc.collect()


@pytest.fixture(autouse=True)
def suppress_dialogs(monkeypatch):
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "critical", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Yes)


def _wait(worker, timeout=5.0):
    t0 = time.time()
    while worker.isRunning() and time.time() - t0 < timeout:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    QCoreApplication.processEvents()


def test_normalize_cloud_download_urls():
    # Dropbox link conversions
    assert "dl=1" in normalize_cloud_download_url("https://www.dropbox.com/s/abc123/db.sqlite3?dl=0")
    assert "dl=1" in normalize_cloud_download_url("https://www.dropbox.com/scl/fi/xyz/db.sqlite3")

    # Google Drive link conversions
    assert (
        normalize_cloud_download_url("https://drive.google.com/file/d/1AbCdEfGhIjK/view?usp=sharing")
        == "https://drive.google.com/uc?export=download&id=1AbCdEfGhIjK"
    )
    assert (
        normalize_cloud_download_url("https://drive.google.com/open?id=99887766")
        == "https://drive.google.com/uc?export=download&id=99887766"
    )

    # OneDrive web share link
    onedrive_norm = normalize_cloud_download_url("https://onedrive.live.com/redir?resid=12345")
    assert "download=1" in onedrive_norm

    with pytest.raises(ValueError):
        normalize_cloud_download_url("")
    with pytest.raises(ValueError):
        normalize_cloud_download_url("ftp://example.com/file.sqlite3")


def test_detect_cloud_providers_via_env_and_dropbox_json(tmp_path, monkeypatch):
    fake_onedrive = tmp_path / "OneDrive"
    fake_onedrive.mkdir()
    monkeypatch.setenv("OneDrive", str(fake_onedrive))

    fake_appdata = tmp_path / "AppData"
    dropbox_meta = fake_appdata / "Dropbox"
    dropbox_meta.mkdir(parents=True)
    fake_dropbox = tmp_path / "Dropbox"
    fake_dropbox.mkdir()
    (dropbox_meta / "info.json").write_text(
        json.dumps({"personal": {"path": str(fake_dropbox)}}), encoding="utf-8"
    )
    monkeypatch.setenv("APPDATA", str(fake_appdata))

    providers = detect_cloud_providers()
    ids = {p["id"] for p in providers}
    roots = {os.path.abspath(p["root_path"]) for p in providers}
    assert "onedrive" in ids
    assert os.path.abspath(str(fake_onedrive)) in roots
    if os.name == "nt":
        assert "dropbox" in ids
        assert os.path.abspath(str(fake_dropbox)) in roots


def test_cloud_backup_worker_and_dialog_flow(cloud_qapp, tmp_path):
    db_path = str(tmp_path / "local.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    db_mgr.save_batch(
        starting_code="CLD1A",
        requested_entries=3,
        first_sequence="CLD1B",
        last_sequence="CLD1D",
        entries_data=[(1, "CLD1B", "e1"), (2, "CLD1C", "e2"), (3, "CLD1D", "e3")],
        mantra_text="CLOUD-TEST",
    )

    cloud_dir = tmp_path / "MockGoogleDrive" / BACKUP_SUBFOLDER_NAME
    dlg = CloudSyncDialog(db_mgr)
    dlg.folder_input.setText(str(cloud_dir))
    dlg.auto_backup_chk.setChecked(True)
    dlg.start_cloud_backup()
    if dlg.backup_worker:
        _wait(dlg.backup_worker)

    backups = list_cloud_backups(str(cloud_dir))
    assert len(backups) == 1
    assert dlg.backups_table.rowCount() == 1
    assert db_mgr.get_setting("cloud_auto_backup") == "1"
    assert db_mgr.get_setting("cloud_backup_folder") == str(cloud_dir)

    # Restore/merge into a second database via CloudSyncDialog helper
    db_path2 = str(tmp_path / "target.sqlite3")
    db_mgr2 = DatabaseManager(db_path=db_path2)
    dlg2 = CloudSyncDialog(db_mgr2)
    is_valid, _, info = db_mgr2.validate_database_file(backups[0]["path"])
    assert is_valid is True
    assert info["batches_count"] == 1
    assert db_mgr2.merge_database(backups[0]["path"]) == (1, 3)
    assert db_mgr2.get_batches_count() == 1

    # Verify entry buttons exist on MainWindow and DatabaseWindow
    main_win = MainWindow(db_manager=db_mgr)
    assert hasattr(main_win, "cloud_sync_btn")
    db_win = DatabaseWindow(db_manager=db_mgr)
    assert hasattr(db_win, "cloud_btn")

    dlg.close()
    dlg2.close()
    db_win.close()
    main_win.close()


def test_cloud_download_worker_validation(cloud_qapp, tmp_path, monkeypatch):
    # Prepare valid SQLite file bytes
    src_db = str(tmp_path / "src_download.sqlite3")
    mgr = DatabaseManager(db_path=src_db)
    mgr.save_batch(
        starting_code="URL1A",
        requested_entries=2,
        first_sequence="URL1B",
        last_sequence="URL1C",
        entries_data=[(1, "URL1B", "e1"), (2, "URL1C", "e2")],
    )
    backup_copy = str(tmp_path / "src_clean_copy.sqlite3")
    mgr.backup_database(backup_copy)
    with open(backup_copy, "rb") as f:
        sqlite_bytes = f.read()

    class _FakeHttpResp:
        def __init__(self, raw: bytes):
            self._bio = io.BytesIO(raw)
            self.headers = {"Content-Length": str(len(raw))}

        def read(self, n=-1):
            return self._bio.read(n)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(
        urllib.request, "urlopen", lambda req, timeout=20: _FakeHttpResp(sqlite_bytes)
    )
    worker = CloudDownloadWorker("https://www.dropbox.com/s/test123/backup.sqlite3?dl=0")
    out_files = []
    worker.finished.connect(lambda path, info: out_files.append((path, info)))
    worker.start()
    _wait(worker)

    assert len(out_files) == 1
    downloaded_path, info = out_files[0]
    assert os.path.isfile(downloaded_path)
    assert info["batches_count"] == 1
    os.remove(downloaded_path)

    # Reject non-SQLite HTML responses cleanly
    monkeypatch.setattr(
        urllib.request, "urlopen", lambda req, timeout=20: _FakeHttpResp(b"<html>Sign In</html>")
    )
    bad_worker = CloudDownloadWorker("https://drive.google.com/file/d/ABC123/view")
    errors = []
    bad_worker.error.connect(errors.append)
    bad_worker.start()
    _wait(bad_worker)
    assert len(errors) == 1
    assert "HTML preview page" in errors[0] or "direct SQLite" in errors[0]
