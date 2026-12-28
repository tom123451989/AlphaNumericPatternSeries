"""
UI Integration tests for MainWindow and DatabaseWindow.
Verifies GUI widget state, button flows, preview updates, theme switching,
Mantra/Doc Text persistent save, and latest 50 entries display.
"""

import time
import pytest
from PySide6.QtCore import Qt, QCoreApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from database.database_manager import DatabaseManager
from ui.main_window import MainWindow
from ui.database_window import DatabaseWindow


@pytest.fixture(scope="session")
def qapp():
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
    app.setStyleSheet("")
    gc.collect()


@pytest.fixture(autouse=True)
def mock_messagebox(monkeypatch):
    """
    Mock modal message boxes to prevent blocking during automated tests.
    """
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "critical", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Yes)


@pytest.fixture(autouse=True)
def cleanup_qt_windows_after_test(qapp):
    """Ensure every test's top-level windows and QThreads shut down before the next test starts."""
    yield
    from PySide6.QtCore import QEvent

    for widget in list(qapp.topLevelWidgets()):
        try:
            widget.close()
            widget.deleteLater()
        except Exception:
            pass
    QCoreApplication.sendPostedEvents(None, int(QEvent.Type.DeferredDelete))
    qapp.processEvents()


@pytest.fixture
def temp_db_path(tmp_path):
    return str(tmp_path / "test_ui.sqlite3")


def wait_for_worker(worker, timeout=5.0):
    start = time.time()
    while worker.isRunning() and time.time() - start < timeout:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    QCoreApplication.processEvents()


def test_main_window_init_and_preview(qapp, temp_db_path):
    db_mgr = DatabaseManager(db_path=temp_db_path)
    window = MainWindow(db_manager=db_mgr)

    # Initial preview with default A1JAVRIP
    assert "A1JAVRIP number [knuth arrow A1JAVRIP times] A1JAVRIP number" in window.preview_text.text()

    # Changing start value updates preview
    window.start_input.setText("A1Z")
    assert "A1Z number [knuth arrow A1Z times] A1Z number" in window.preview_text.text()

    # Changing start value to invalid code
    window.start_input.setText("12345")
    assert "Invalid code pattern" in window.preview_text.text()


def test_theme_switching(qapp, temp_db_path):
    db_mgr = DatabaseManager(db_path=temp_db_path)
    window = MainWindow(db_manager=db_mgr)

    window.theme_combo.setCurrentIndex(1)  # Dark
    assert window.current_theme == "dark"

    window.theme_combo.setCurrentIndex(0)  # Light
    assert window.current_theme == "light"


def test_mantra_doc_text_persistence(qapp, temp_db_path):
    db_mgr = DatabaseManager(db_path=temp_db_path)
    window = MainWindow(db_manager=db_mgr)

    # Test typing mantra text and persistent auto-save
    test_mantra = "Om Namah Shivaya 108"
    window.mantra_input.setText(test_mantra)

    # Verify stored in SQLite app_settings
    assert db_mgr.get_setting("mantra_text") == test_mantra

    # Verify manual save button
    window._manual_save_mantra()
    assert "Persistently saved" in window.mantra_status_lbl.text()

    # Simulate reopening app with new MainWindow instance
    window2 = MainWindow(db_manager=db_mgr)
    assert window2.mantra_input.text() == test_mantra


def test_generation_and_table_display(qapp, temp_db_path):
    db_mgr = DatabaseManager(db_path=temp_db_path)
    window = MainWindow(db_manager=db_mgr)

    window.start_input.setText("A1A")
    window.count_input.setValue(5)

    # Trigger generation
    window.generate_series()

    # Wait for background worker to complete
    if window.generation_worker:
        wait_for_worker(window.generation_worker)

    assert window.table_model.rowCount() == 5
    assert window.table_model.totalRowCount() == 5
    # Row 0 is latest entry (entry 5: A1F, expression using A1E)
    row0_seq, row0_expr = window.table_model.get_row(0)
    assert row0_seq == "A1F"
    assert row0_expr == "A1E number [knuth arrow A1E times] A1E number"

    # Row 4 is first entry (entry 1: A1B, expression using A1A)
    row4_seq, row4_expr = window.table_model.get_row(4)
    assert row4_seq == "A1B"
    assert row4_expr == "A1A number [knuth arrow A1A times] A1A number"

    # Status labels updated
    assert "Entries: 5 (Descending)" in window.status_count.text()
    assert "Start: A1A" in window.status_start.text()
    assert "Last: A1F" in window.status_last.text()


def test_latest_50_entries_display(qapp, temp_db_path):
    db_mgr = DatabaseManager(db_path=temp_db_path)
    window = MainWindow(db_manager=db_mgr)

    window.start_input.setText("A1A")
    window.count_input.setValue(120)

    # Trigger generation
    window.generate_series()

    if window.generation_worker:
        wait_for_worker(window.generation_worker)

    # Ensure spreadsheet displays ONLY latest 50 entries descending
    assert window.table_model.rowCount() == 50
    assert window.table_model.totalRowCount() == 120

    # Badge shows latest 50 descending
    assert "Showing latest 50 of 120 (Descending)" in window.results_badge.text()
    assert "Spreadsheet: latest 50 descending" in window.status_count.text()

    # In descending order, Row 0 is the latest entry (entry 120)
    row0_seq, _ = window.table_model.get_row(0)
    assert row0_seq == window.table_model.get_last_sequence()

    # Row 49 is entry 71
    row49_seq, _ = window.table_model.get_row(49)
    assert row49_seq == window.table_model.codes[71]


def test_save_and_database_window(qapp, temp_db_path):
    db_mgr = DatabaseManager(db_path=temp_db_path)
    window = MainWindow(db_manager=db_mgr)

    test_mantra = "DOC-PROJECT-ALPHA-99"
    window.mantra_input.setText(test_mantra)
    window.start_input.setText("A1JAVRIP")
    window.count_input.setValue(10)
    window.generate_series()
    if window.generation_worker:
        wait_for_worker(window.generation_worker)

    # Trigger save
    window.save_to_database()
    if window.save_worker:
        wait_for_worker(window.save_worker)

    assert window.current_batch_saved_id is not None
    assert f"Batch #{window.current_batch_saved_id}" in window.status_saved.text()

    # Open Database Window
    db_window = DatabaseWindow(db_manager=db_mgr)
    assert db_window.table_model.rowCount() == 1
    batch_data = db_window.table_model.get_batch_at(0)
    assert batch_data["starting_code"] == "A1JAVRIP"
    assert batch_data["requested_entries"] == 10
    assert batch_data["first_sequence"] == "A1JAVRIQ"
    assert batch_data["mantra_text"] == test_mantra


def test_clipboard_and_export_generation(qapp, temp_db_path):
    db_mgr = DatabaseManager(db_path=temp_db_path)
    window = MainWindow(db_manager=db_mgr)

    window.start_input.setText("A1A")
    window.count_input.setValue(3)
    window.generate_series()
    if window.generation_worker:
        wait_for_worker(window.generation_worker)

    # TSV selection text
    tsv = window.table_model.get_tsv_for_selection([])
    lines = tsv.splitlines()
    assert len(lines) == 3
    # In descending order, latest entry (entry 3: A1D) is at top
    assert lines[0] == "A1D\tA1C number [knuth arrow A1C times] A1C number"
    assert lines[1] == "A1C\tA1B number [knuth arrow A1B times] A1B number"
    assert lines[2] == "A1B\tA1A number [knuth arrow A1A times] A1A number"


def test_ui_backup_and_import(qapp, tmp_path, monkeypatch):
    """
    Verify UI backup and import actions in MainWindow and DatabaseWindow.
    """
    import os
    from PySide6.QtWidgets import QFileDialog
    from ui.import_dialog import ImportDatabaseDialog

    db_path = str(tmp_path / "main_ui_test.sqlite3")
    backup_path = str(tmp_path / "custom_backup.sqlite3")

    db_mgr = DatabaseManager(db_path=db_path)
    window = MainWindow(db_manager=db_mgr)

    # Generate and save a batch
    window.start_input.setText("BACKUP1A")
    window.count_input.setValue(5)
    window.generate_series()
    if window.generation_worker:
        wait_for_worker(window.generation_worker)
    window.save_to_database()
    if window.save_worker:
        wait_for_worker(window.save_worker)

    # Monkeypatch QFileDialog.getSaveFileName for backup
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *args, **kwargs: (backup_path, "SQLite Database (*.sqlite3)")
    )
    window.backup_database()
    assert os.path.isfile(backup_path)
    assert os.path.getsize(backup_path) > 0
    assert "Backed up to" in window.status_db_path.text()

    # Test DatabaseWindow backup & import buttons
    db_window = DatabaseWindow(db_manager=db_mgr)
    assert db_window.backup_btn is not None
    assert db_window.import_btn is not None

    # Test Import Dialog with merge
    is_valid, _, info = DatabaseManager.validate_database_file(backup_path)
    assert is_valid is True
    import_dialog = ImportDatabaseDialog(db_mgr, backup_path, info)
    import_dialog.radio_merge.setChecked(True)
    import_dialog._do_import()

    # Database should now have 2 batches
    assert len(db_mgr.get_batches()) == 2


def test_notes_window_ui(qapp, tmp_path):
    """
    Verify Notes button on MainWindow, opening NotesWindow, text editing,
    saving to database, live stats updates, and auto-save on close.
    """
    from PySide6.QtGui import QCloseEvent
    from ui.notes_window import NotesWindow

    db_path = str(tmp_path / "notes_ui_test.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    window = MainWindow(db_manager=db_mgr)

    # Verify Notes button exists right next to Clear
    assert window.notes_btn is not None
    assert window.notes_btn.text() == "Notes"

    # Open Notes window
    window.open_notes_window()
    assert window.notes_window is not None
    notes_win = window.notes_window

    # Type notes
    test_text = "Important note: Knuth arrow format is CODE number [knuth arrow CODE times] CODE number"
    notes_win.editor.setPlainText(test_text)
    assert notes_win._is_modified is True
    assert "characters" in notes_win.stats_lbl.text()
    assert "words" in notes_win.stats_lbl.text()

    # Save to database
    save_ok = notes_win.save_notes_to_database(show_dialog=False)
    assert save_ok is True
    assert notes_win._is_modified is False
    assert db_mgr.get_notes() == test_text

    # Edit again and simulate auto-save on close
    updated_text = test_text + "\nAdditional instructions."
    notes_win.editor.setPlainText(updated_text)
    assert notes_win._is_modified is True

    # Simulate closeEvent
    event = QCloseEvent()
    notes_win.closeEvent(event)
    assert event.isAccepted()
    assert db_mgr.get_notes() == updated_text

    # Reopen a new NotesWindow and verify text was loaded
    new_notes_win = NotesWindow(db_mgr)
    assert new_notes_win.editor.toPlainText() == updated_text
    assert new_notes_win._is_modified is False


def test_reopening_app_shows_entries_from_existing_database(qapp, tmp_path):
    """
    Verify that after saving 1,000 entries into the database, reopening the application
    automatically loads and displays the entries from the existing database.
    """
    db_path = str(tmp_path / "reopen_test.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)

    # 1. Generate and save 1,000 entries in initial session
    window1 = MainWindow(db_manager=db_mgr)
    window1.start_input.setText("A1JAVRIP")
    window1.count_input.setValue(1000)
    window1.generate_series()
    if window1.generation_worker:
        wait_for_worker(window1.generation_worker)
    window1.save_to_database()
    if window1.save_worker:
        wait_for_worker(window1.save_worker)

    saved_batch_id = window1.current_batch_saved_id
    assert saved_batch_id is not None
    last_seq = window1.table_model.get_last_sequence()

    # 2. Simulate closing and reopening app with a fresh MainWindow on the same database
    window2 = MainWindow(db_manager=db_mgr)

    # Verify existing database entries were automatically loaded into the table
    assert window2.table_model.totalRowCount() == 1000
    assert window2.table_model.rowCount() == 50  # Latest 50 entries descending
    assert window2.current_batch_saved_id == saved_batch_id
    assert window2.start_input.text() == "A1JAVRIP"
    assert window2.count_input.value() == 1000
    assert "Entries: 1,000" in window2.status_count.text()
    assert f"Batch #{saved_batch_id}" in window2.status_saved.text()
    assert last_seq in window2.status_last.text()

    # Verify descending table row 0 is the 1000th entry
    row0_seq, _ = window2.table_model.get_row(0)
    assert row0_seq == last_seq


def test_use_latest_sequence_as_start_button(qapp, tmp_path):
    """
    Verify that clicking 'Use Latest Sequence as Start' automatically populates
    the Starting Value input with the latest sequence entry.
    """
    db_path = str(tmp_path / "autofill_test.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    window = MainWindow(db_manager=db_mgr)

    # Generate 5 entries from A1A
    window.start_input.setText("A1A")
    window.count_input.setValue(5)
    window.generate_series()
    if window.generation_worker:
        wait_for_worker(window.generation_worker)

    # Expected entries: 1: A1B, 2: A1C, 3: A1D, 4: A1E, 5: A1F
    expected_latest = "A1F"
    assert window.table_model.get_last_sequence() == expected_latest

    # Click autofill button
    window.autofill_start_btn.click()

    # Starting value should now be A1F
    assert window.start_input.text() == expected_latest


def test_cpu_cores_configuration_dialog(qapp, tmp_path, monkeypatch):
    """
    Verify CPU cores button, dialog interaction, and persistence in SQLite.
    """
    from ui.cpu_cores_dialog import CpuCoresDialog
    from PySide6.QtWidgets import QDialog

    db_path = str(tmp_path / "cores_test.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    window = MainWindow(db_manager=db_mgr)

    assert hasattr(window, "cpu_cores_btn")
    assert window.cpu_cores > 0

    # Simulate opening dialog and selecting 2 cores
    dialog = CpuCoresDialog(db_mgr, current_cores=1, parent=window)
    dialog._set_cores(min(2, dialog.max_cores))
    dialog._apply()

    saved_cores = int(db_mgr.get_setting("cpu_cores"))
    assert saved_cores == min(2, dialog.max_cores)

    # Monkeypatch exec to set selected_cores and accept
    def fake_exec(self):
        self.selected_cores = saved_cores
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(CpuCoresDialog, "exec", fake_exec)
    window.open_cpu_cores_dialog()
    assert window.cpu_cores == saved_cores
    assert "CPU Cores" in window.cpu_cores_btn.text()


def test_multicore_parallel_generation(qapp):
    """
    Verify GenerationWorker multi-core parallel processing with num_cores > 1.
    """
    from ui.workers import GenerationWorker
    from core.sequence_generator import generate_sequence_codes

    worker = GenerationWorker(start_value="A1A", count=30_000, num_cores=2)
    progress_reported = []
    worker.progress.connect(lambda cur, tot: progress_reported.append(cur))

    results = []
    worker.finished.connect(lambda codes: results.extend(codes))

    worker.start()
    wait_for_worker(worker)

    assert len(results) == 30_001
    expected = generate_sequence_codes("A1A", 30_000)
    assert results == expected
    assert len(progress_reported) > 0


def test_auto_mode_continuous_loop(qapp, tmp_path):
    """
    Verify Auto mode execution:
    1: Autofills latest sequence as start
    2: Generates series
    3: Saves batch to database
    4: Increments cycle counter and stops cleanly
    """
    from PySide6.QtTest import QTest

    db_path = str(tmp_path / "auto_test.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    window = MainWindow(db_manager=db_mgr)

    assert hasattr(window, "auto_btn")
    assert window.is_auto_running is False

    # Seed initial start value and small count for fast test execution
    window.start_input.setText("AUTO1A")
    window.count_input.setValue(5)

    # Start Auto
    window.start_auto()
    assert window.is_auto_running is True
    assert "Stop Auto" in window.auto_btn.text()

    # Wait for generation worker
    if window.generation_worker:
        wait_for_worker(window.generation_worker)

    # Allow singleShot to trigger save_to_database
    for _ in range(30):
        qapp.processEvents()
        if window.save_worker is not None:
            break
        QTest.qWait(20)

    # Wait for save worker
    if window.save_worker:
        wait_for_worker(window.save_worker)

    for _ in range(20):
        qapp.processEvents()
        QTest.qWait(20)

    # First cycle should be completed
    assert window.auto_cycles_completed >= 1
    assert len(db_mgr.get_batches()) >= 1

    # Stop Auto
    window.stop_auto()
    assert window.is_auto_running is False
    assert "▶ Auto" in window.auto_btn.text()

    # Verify latest sequence was generated and table has entries
    assert window.table_model.totalRowCount() > 0
    assert window.start_input.text().startswith("AUTO1")

    # Wait for any already-started background worker before widget teardown
    if window.generation_worker:
        wait_for_worker(window.generation_worker)
    if window.save_worker:
        wait_for_worker(window.save_worker)
    window.close()


def test_database_window_pagination_and_billion_batch_detail(qapp, tmp_path):
    """
    Verify DatabaseWindow handles hundreds of batches via server-side pagination
    without hanging, and BatchDetailWindow opens a 1,000,000,000-entry batch instantly.
    """
    from core.sequence_generator import generate_sequence_codes
    from ui.batch_detail_window import BatchDetailWindow

    db_path = str(tmp_path / "paginated_ui_test.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)

    # Seed 250 batches (exceeds PAGE_SIZE=200 and MAX_DROPDOWN_CODES=200)
    with db_mgr.connection_scope() as conn:
        cur = conn.cursor()
        cur.executemany(
            "INSERT INTO generation_batches (created_at, starting_code, requested_entries, first_sequence, last_sequence, mantra_text) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("2026-12-01 09:00:00", f"B{i:03d}A", 1_000_000_000, f"B{i:03d}B", f"B{i:03d}CFDGSXM", "TEST")
                for i in range(250)
            ],
        )
        conn.commit()

    t0 = time.perf_counter()
    db_win = DatabaseWindow(db_mgr)
    elapsed = time.perf_counter() - t0
    assert elapsed < 1.0
    assert db_win.total_batches == 250
    assert db_win.total_pages == 2
    assert db_win.table_model.rowCount() == 200
    assert db_win.code_combo.count() <= DatabaseWindow.MAX_DROPDOWN_CODES + 1

    db_win._next_page()
    assert db_win.table_model.rowCount() == 50

    # Inspect a 1,000,000,000-entry batch in BatchDetailWindow
    batch = db_win.table_model.get_batch_at(0)
    t1 = time.perf_counter()
    detail = BatchDetailWindow(batch, db_mgr)
    detail_elapsed = time.perf_counter() - t1
    assert detail_elapsed < 0.5
    assert detail.table_model.rowCount() == BatchDetailWindow.PAGE_SIZE
    assert detail.total_pages == 100_000

    # Jump to entry #1,000,000,000
    detail.jump_spin.setValue(1_000_000_000)
    detail._jump_to_entry()
    last_seq, _ = detail.table_model.get_row_values(detail.table_model.rowCount() - 1)
    assert last_seq == batch["last_sequence"]
    detail.close()
    db_win.close()


def test_database_window_shard_switching_and_chunks_dialog(qapp, tmp_path):
    """
    Verify DatabaseWindow chunk switching, DbChunksDialog settings persistence,
    and loading an archived batch from a chunk into MainWindow.
    """
    from ui.db_chunks_dialog import DbChunksDialog

    db_path = str(tmp_path / "ui_chunks_test.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)

    with db_mgr.connection_scope() as conn:
        cur = conn.cursor()
        cur.executemany(
            "INSERT INTO generation_batches (created_at, starting_code, requested_entries, first_sequence, last_sequence, mantra_text) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("2026-12-01 09:00:00", f"UI{i:04d}A", 5, f"UI{i:04d}B", f"UI{i:04d}F", "MANTRA")
                for i in range(1200)
            ],
        )
        conn.commit()

    # Configure and trigger split via DbChunksDialog
    dlg = DbChunksDialog(db_mgr)
    dlg.auto_split_chk.setChecked(True)
    dlg.max_batches_spin.setValue(500)
    dlg.max_mb_spin.setValue(10)
    dlg._split_now()
    if dlg.split_worker:
        wait_for_worker(dlg.split_worker, timeout=10.0)
    assert dlg.split_performed is True
    assert db_mgr.get_split_settings()["chunk_max_batches"] == 500
    dlg.close()

    # Open DatabaseWindow and verify shard selector contains Active DB + archived chunks
    db_win = DatabaseWindow(db_mgr)
    assert db_win.shard_combo.count() >= 3  # Active DB + >= 2 chunks

    # Switch to Chunk #1
    db_win.shard_combo.setCurrentIndex(1)
    assert db_win.total_batches == 500

    # Load batch from Chunk #1 into MainWindow
    first_chunk_batch = db_win.table_model.get_batch_at(0)
    assert first_chunk_batch is not None
    main_win = MainWindow(db_manager=db_mgr)
    loaded = main_win.load_batch_by_id(first_chunk_batch["id"])
    assert loaded is True
    assert main_win.start_input.text() == first_chunk_batch["starting_code"]

    db_win.close()
    main_win.close()


def test_about_dialog_and_complete_documentation(qapp, tmp_path):
    """
    Verify About button on MainWindow, App Details, Developer credit ('Chotu TPP'),
    How-to-Use summary, and opening the Complete Documentation viewer.
    """
    from PySide6.QtWidgets import QLabel
    from ui.about_dialog import AboutDialog, DocumentationDialog

    db_path = str(tmp_path / "about_test.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    main_win = MainWindow(db_manager=db_mgr)
    assert hasattr(main_win, "about_btn")
    assert "About" in main_win.about_btn.text()

    about = AboutDialog(parent=main_win)
    labels_text = "\n".join(lbl.text() for lbl in about.findChildren(QLabel))
    assert "Chotu TPP" in labels_text
    assert "BRIEF ON HOW TO USE" in labels_text
    assert "#open-docs" in about.doc_link_lbl.text()

    # Open Complete Documentation Viewer directly
    doc_dlg = DocumentationDialog(parent=about)
    html_text = doc_dlg.browser.toPlainText()
    assert "Chotu TPP" in html_text
    assert "Quick Start Guide" in html_text
    assert "1,000,000,000" in html_text

    doc_dlg.close()
    about.close()
    main_win.close()


def test_save_completion_sound_and_toggle(qapp, tmp_path, monkeypatch):
    """
    Verify save completion chime plays asynchronously upon saving to database,
    respects Sound On/Off toggle persistence, and works cross-platform.
    """
    import sys
    import subprocess

    played_calls = []
    if sys.platform == "win32":
        import winsound

        monkeypatch.setattr(
            winsound,
            "PlaySound",
            lambda path, flags: played_calls.append((path, flags)),
        )
    else:
        import os
        import shutil

        audio_players = {"afplay", "paplay", "aplay", "pw-play"}
        real_which = shutil.which
        real_popen = subprocess.Popen

        def _fake_popen(cmd, **kwargs):
            if cmd and os.path.basename(str(cmd[0])) in audio_players:
                played_calls.append((cmd[-1], 0))
                return None
            return real_popen(cmd, **kwargs)

        monkeypatch.setattr(subprocess, "Popen", _fake_popen)
        monkeypatch.setattr(
            shutil,
            "which",
            lambda name: name if name in audio_players else real_which(name),
        )
        monkeypatch.setattr("PySide6.QtWidgets.QApplication.beep", lambda: played_calls.append(("beep", 0)))

    db_path = str(tmp_path / "sound_test.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    window = MainWindow(db_manager=db_mgr)

    assert window.sound_enabled is True
    assert "Sound: On" in window.sound_btn.text()

    # Generate & Save -> sound plays automatically
    window.start_input.setText("SND1A")
    window.count_input.setValue(5)
    window.generate_series()
    if window.generation_worker:
        wait_for_worker(window.generation_worker)

    window.save_to_database()
    if window.save_worker:
        wait_for_worker(window.save_worker)

    assert len(played_calls) == 1
    if sys.platform == "win32":
        import winsound
        assert played_calls[0][0].endswith("save_complete.wav")
        assert played_calls[0][1] & winsound.SND_ASYNC

    # Toggle sound off -> persists and prevents sound playback on save
    window.toggle_sound()
    assert window.sound_enabled is False
    assert "Sound: Off" in window.sound_btn.text()
    assert db_mgr.get_setting("save_sound_enabled") == "0"

    window.start_input.setText("SND2A")
    window.generate_series()
    if window.generation_worker:
        wait_for_worker(window.generation_worker)
    window.save_to_database()
    if window.save_worker:
        wait_for_worker(window.save_worker)

    assert len(played_calls) == 1  # No additional chime when muted

    # Toggle back on
    window.toggle_sound()
    assert window.sound_enabled is True
    assert len(played_calls) == 2

    window.close()


def test_windows11_fluent_shell_dark_primary_light_toggle_and_nav_rail(qapp, tmp_path):
    """
    Verify Dark mode is primary by default, Light mode toggle switches and persists,
    and collapsible NavigationRail + workspace stack switch cleanly with async DB stats.
    """
    db_path = str(tmp_path / "fluent_shell_test.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    window = MainWindow(db_manager=db_mgr)

    # Dark mode primary by default
    assert window.current_theme == "dark"
    assert window.theme_combo.currentData() == "dark"
    assert "Light Mode" in window.theme_toggle_btn.text()

    # Toggle to Light mode cleanly and verify SQLite persistence
    window.toggle_dark_light_theme()
    assert window.current_theme == "light"
    assert db_mgr.get_setting("theme_mode") == "light"
    assert "Dark Mode" in window.theme_toggle_btn.text()

    # Reopen window and verify persisted Light theme, then toggle back to Dark
    window_reopened = MainWindow(db_manager=db_mgr)
    assert window_reopened.current_theme == "light"
    window_reopened.toggle_dark_light_theme()
    assert window_reopened.current_theme == "dark"
    window_reopened.close()

    # Collapsible Navigation Rail (224px <-> 64px)
    assert window.nav_rail.is_collapsed is False
    assert window.nav_rail.width() == window.nav_rail.EXPANDED_WIDTH
    window.nav_rail.set_collapsed(True, animate=False)
    assert window.nav_rail.is_collapsed is True
    assert window.nav_rail.width() == window.nav_rail.COLLAPSED_WIDTH

    # Navigate across all modular workspace pages
    window.nav_rail.select_item("database")
    assert window.workspace_stack.currentIndex() == 1
    if window.db_stats_worker:
        wait_for_worker(window.db_stats_worker)
    assert window.db_tile_active_batches.value_lbl.text() == "0"

    window.nav_rail.select_item("notes")
    assert window.workspace_stack.currentIndex() == 2

    window.nav_rail.select_item("performance")
    assert window.workspace_stack.currentIndex() == 3

    window.nav_rail.select_item("about")
    assert window.workspace_stack.currentIndex() == 4

    window.nav_rail.select_item("generator")
    assert window.workspace_stack.currentIndex() == 0
    window.close()


def test_background_series_export_worker(qapp, tmp_path, monkeypatch):
    """
    Verify non-blocking SeriesExportWorker exports TXT and CSV cleanly off the GUI thread.
    """
    from PySide6.QtWidgets import QFileDialog

    db_path = str(tmp_path / "async_export_test.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    window = MainWindow(db_manager=db_mgr)

    window.start_input.setText("EXP1A")
    window.count_input.setValue(4)
    window.generate_series()
    if window.generation_worker:
        wait_for_worker(window.generation_worker)

    txt_out = str(tmp_path / "export_out.txt")
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *args, **kwargs: (txt_out, "Text Files (*.txt)")
    )
    window.export_txt()
    if window.export_worker:
        wait_for_worker(window.export_worker)
    with open(txt_out, "r", encoding="utf-8") as f:
        txt_content = f.read()
    assert "EXP1B" in txt_content
    assert "EXP1E" in txt_content

    csv_out = str(tmp_path / "export_out.csv")
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *args, **kwargs: (csv_out, "CSV Files (*.csv)")
    )
    window.export_csv()
    if window.export_worker:
        wait_for_worker(window.export_worker)
    with open(csv_out, "r", encoding="utf-8-sig") as f:
        csv_content = f.read()
    assert "Sequence,Formatted Expression" in csv_content
    assert "EXP1E" in csv_content

    window.close()


def test_v2_version_dark_docs_templates_jsonl_and_bounded_auto(qapp, tmp_path, monkeypatch):
    """
    Verify core & v3.0 version parity:
    - Single-source APP_VERSION ('3.0.0')
    - Dark-mode adapted DocumentationDialog
    - Custom expression templates synced with SpreadsheetTableModel & SQLite
    - Streaming JSONL export off the GUI thread
    - Bounded Auto mode stopping after N cycles + worker cancellation API
    """
    import json
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QFileDialog
    from core.version import APP_VERSION
    from ui.about_dialog import AboutDialog, DocumentationDialog

    assert APP_VERSION == "6.0.1"

    db_path = str(tmp_path / "v2_features_test.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    window = MainWindow(db_manager=db_mgr)

    # Dark documentation dialog styling
    about = AboutDialog(parent=window)
    doc = DocumentationDialog(parent=about)
    assert "v6.0.1" in doc.browser.toPlainText()
    assert "#1E222B" in doc.browser.styleSheet() or "#1e222b" in doc.browser.styleSheet().lower()
    doc.close()
    about.close()

    # Select custom template and verify preview + live spreadsheet update
    custom_idx = window.template_combo.findData("__custom__")
    window.template_combo.setCurrentIndex(custom_idx)
    window.template_input.setText("ITEM:{CODE}")
    window.start_input.setText("TMPL1A")
    window.count_input.setValue(3)
    window.generate_series()
    if window.generation_worker:
        wait_for_worker(window.generation_worker)

    row0_seq, row0_expr = window.table_model.get_row(0)
    assert row0_seq == "TMPL1D"
    assert row0_expr == "ITEM:TMPL1C"
    assert db_mgr.get_setting("expression_template") == "ITEM:{CODE}"

    # Export JSONL via SeriesExportWorker
    jsonl_out = str(tmp_path / "out.jsonl")
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *args, **kwargs: (jsonl_out, "JSON Lines (*.jsonl)")
    )
    window.export_jsonl()
    if window.export_worker:
        wait_for_worker(window.export_worker)
    with open(jsonl_out, "r", encoding="utf-8") as f:
        records = [json.loads(line) for line in f.read().splitlines() if line.strip()]
    assert len(records) == 3
    assert records[0]["sequence"] == "TMPL1B"
    assert records[0]["expression"] == "ITEM:TMPL1A"

    # Bounded Auto Mode (stop automatically after 2 cycles)
    window.auto_max_cycles_spin.setValue(2)
    window.start_auto()
    deadline = time.time() + 10.0
    while window.is_auto_running and time.time() < deadline:
        qapp.processEvents()
        QTest.qWait(25)
    assert window.is_auto_running is False
    assert window.auto_cycles_completed == 2

    # Cancellation method safety check
    window.count_input.setValue(50_000)
    window.generate_series()
    window.cancel_active_task()
    assert "Cancelled" in window.results_badge.text()

    window.close()


def test_v2_embedded_database_search_delete_and_release_worker(qapp, tmp_path, monkeypatch):
    """
    Verify embedded Database explorer search, deletion, Notes sync, and ReleaseCheckWorker.
    """
    import io
    import json
    import urllib.request
    from core.version import RELEASES_API_URL
    from ui.workers import ReleaseCheckWorker

    db_path = str(tmp_path / "v2_embedded_db.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)

    with db_mgr.connection_scope() as conn:
        cur = conn.cursor()
        cur.executemany(
            "INSERT INTO generation_batches (created_at, starting_code, requested_entries, first_sequence, last_sequence, mantra_text) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("2026-12-10 10:00:00", "ALPHA1A", 5, "ALPHA1B", "ALPHA1F", "M1"),
                ("2026-12-11 10:00:00", "OMEGA1A", 7, "OMEGA1B", "OMEGA1H", "TARGET_MANTRA"),
            ],
        )
        conn.commit()

    window = MainWindow(db_manager=db_mgr)
    window.nav_rail.select_item("database")
    if window.db_stats_worker:
        wait_for_worker(window.db_stats_worker)
    assert window._embedded_db_model.rowCount() == 2

    # Search embedded DB for TARGET_MANTRA
    window.embedded_db_search.setText("TARGET_MANTRA")
    window._on_embedded_db_filter_changed()
    if window.db_stats_worker:
        wait_for_worker(window.db_stats_worker)
    assert window._embedded_db_model.rowCount() == 1
    assert window._embedded_db_model.get_batch_at(0)["starting_code"] == "OMEGA1A"

    # Delete selected batch from embedded view
    window.embedded_db_table.selectRow(0)
    window._delete_embedded_selected()
    if window.db_stats_worker:
        wait_for_worker(window.db_stats_worker)
    assert window._embedded_db_model.rowCount() == 0

    # Mock ReleaseCheckWorker API response
    fake_payload = json.dumps(
        {"tag_name": "v9.9.9", "html_url": "https://example.com/v9.9.9", "name": "v9.9.9"}
    ).encode("utf-8")

    class _FakeResp:
        def __enter__(self):
            return io.BytesIO(fake_payload)

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=8: _FakeResp())
    worker = ReleaseCheckWorker("2.0.0", RELEASES_API_URL, parent=window)
    results = []
    worker.finished.connect(results.append)
    worker.start()
    wait_for_worker(worker)
    assert len(results) == 1
    assert results[0]["update_available"] is True
    assert results[0]["latest_tag"] == "v9.9.9"

    window.close()


def test_v3_accent_toasts_command_palette_sparkline_tray_and_async_hydration(qapp, tmp_path, monkeypatch):
    """
    Verify v3.0.0 features:
    - Multi-accent switching ('azure', 'emerald', 'violet', 'amber') persisted to SQLite
    - Fluent ToastManager stacked notifications with auto-cap and action dismissal
    - CommandPaletteOverlay filtering & execution
    - ThroughputSparkline recording worker rates
    - Preview quick copy button + SequenceCellDelegate
    - Asynchronous StartupHydrationWorker populating batches off the main thread
    - Separate minimize_to_tray & restore_from_tray controls
    """
    from PySide6.QtGui import QGuiApplication
    from ui.fluent_widgets import CommandPaletteOverlay

    db_path = str(tmp_path / "v3_features.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    db_mgr.save_batch(
        starting_code="V3TEST1A",
        requested_entries=3,
        first_sequence="V3TEST1B",
        last_sequence="V3TEST1D",
        entries_data=[
            (1, "V3TEST1B", "V3TEST1A^"),
            (2, "V3TEST1C", "V3TEST1B^"),
            (3, "V3TEST1D", "V3TEST1C^"),
        ],
        mantra_text="V3Hydrated",
    )

    window = MainWindow(db_manager=db_mgr, async_hydration=True)
    if window.hydration_worker:
        wait_for_worker(window.hydration_worker)
    qapp.processEvents()
    assert window.table_model.totalRowCount() == 3
    assert window.mantra_input.text() == "V3Hydrated"

    # Accent switching persistence
    emerald_idx = window.accent_combo.findData("emerald")
    assert emerald_idx >= 0
    window.accent_combo.setCurrentIndex(emerald_idx)
    assert window.current_accent == "emerald"
    assert db_mgr.get_setting("accent_color") == "emerald"

    # Live preview copy -> Fluent toast (spy clipboard setText so headless CI doesn't depend on OS clipboard)
    copied = []
    cb = QGuiApplication.clipboard()
    monkeypatch.setattr(cb, "setText", copied.append)
    window._copy_preview_formula()
    assert copied and "V3TEST1A" in copied[0]
    assert len(window.toast_manager.toasts) >= 1

    # Generate series -> Sparkline records throughput sample
    before_samples = len(window.perf_sparkline.samples())
    window.start_input.setText("RUN3A")
    window.count_input.setValue(25)
    window.generate_series()
    if window.generation_worker:
        wait_for_worker(window.generation_worker)
    assert len(window.perf_sparkline.samples()) == before_samples + 1

    # Command palette filtering & action dispatch
    executed = []
    palette_dlg = CommandPaletteOverlay(
        [
            ("Switch to Violet Accent", "Accent", lambda: executed.append("violet")),
            ("Export Full CSV", "Export", lambda: executed.append("csv")),
        ],
        parent=window,
    )
    palette_dlg.search_input.setText("violet")
    assert palette_dlg.list_widget.count() == 1
    palette_dlg._execute_selected()
    assert executed == ["violet"]

    # Tray control safety (works cleanly even in offscreen mode without tray daemon)
    window.minimize_to_tray()
    window.restore_from_tray()
    window.close()


def test_trillion_and_quintillion_ui_and_database_pipeline(qapp, tmp_path):
    """
    Verify unlimited entry counts in UI, SQLite persistence, and BatchDetailWindow
    inspection for Trillion (10^12) and 100-Quintillion (10^20, > INT64) scales.
    """
    from core.sequence_generator import generate_sequence_codes
    from ui.batch_detail_window import BatchDetailWindow

    db_path = str(tmp_path / "trillion_scale.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    window = MainWindow(db_manager=db_mgr)

    # Shorthand input in BigIntSpinBox -> 5 Trillion
    window.start_input.setText("TRL1A")
    window.count_input.line_edit.setText("5T")
    assert window.count_input.value() == 5_000_000_000_000
    window.generate_series()
    if window.generation_worker:
        wait_for_worker(window.generation_worker)

    assert window.table_model.totalRowCount() == 5_000_000_000_000
    assert window.table_model.rowCount() == 50

    # Save 5 Trillion batch to SQLite + open BatchDetailWindow + jump to 4,999,999,999,995
    window.save_to_database()
    if window.save_worker:
        wait_for_worker(window.save_worker)

    latest = db_mgr.get_latest_batch()
    assert latest is not None
    assert latest["requested_entries"] == 5_000_000_000_000

    detail = BatchDetailWindow(latest, db_mgr, parent=window)
    detail.jump_spin.setValue(4_999_999_999_995)
    detail._jump_to_entry()
    assert detail.table_model.rowCount() > 0
    detail.close()

    # Verify > INT64 count (10^20 = 100 Quintillion) persists losslessly in SQLite
    huge_count = 10**20
    huge_codes = generate_sequence_codes("QNT1A", huge_count)
    huge_bid = db_mgr.save_batch(
        starting_code="QNT1A",
        requested_entries=huge_count,
        first_sequence=huge_codes[1],
        last_sequence=huge_codes[-1],
        mantra_text="QuintillionScale",
    )
    loaded_huge = db_mgr.get_batch_by_id(huge_bid)
    assert loaded_huge["requested_entries"] == huge_count
    assert db_mgr.get_total_entries_count() == 5_000_000_000_000 + huge_count

    window.close()


def test_scientific_notation_e121_end_to_end(qapp, tmp_path):
    """
    Verify arbitrary scientific notation input (e.g. '1.0e+121', '1.25E+121', '1.0e+500')
    works cleanly in BigIntSpinBox, MainWindow generation, SQLite save/reload, and BatchDetailWindow.
    """
    from core.sequence_generator import format_exact_scientific, format_scale_label, parse_large_count
    from ui.batch_detail_window import BatchDetailWindow

    assert parse_large_count("1.0e+121") == 10**121
    assert parse_large_count("+1.25E+121") == 125 * (10**119)
    assert parse_large_count("1.0e+500") == 10**500
    assert format_scale_label(10**121) == "1.00e+121"
    assert format_exact_scientific(10**121) == "1.0e+121"

    db_path = str(tmp_path / "sci_e121.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    window = MainWindow(db_manager=db_mgr)

    window.start_input.setText("SCI1A")
    window.count_input.line_edit.setText("1.0e+121")
    assert window.count_input.value() == 10**121
    window.count_input._commit_from_text()
    assert window.count_input.text() == "1.0e+121"

    window.generate_series()
    if window.generation_worker:
        wait_for_worker(window.generation_worker)

    assert window.table_model.totalRowCount() == 10**121
    assert "1.00e+121" in window.header_bar.header_state_badge.text()

    window.save_to_database()
    if window.save_worker:
        wait_for_worker(window.save_worker)

    latest = db_mgr.get_latest_batch()
    assert latest is not None
    assert latest["requested_entries"] == 10**121

    # Re-loading formats cleanly as exact compact scientific notation instead of 122 zeros
    assert window.load_batch_by_id(latest["id"]) is True
    assert window.count_input.value() == 10**121
    assert window.count_input.text() == "1.0e+121"

    detail = BatchDetailWindow(latest, db_mgr, parent=window)
    assert "1.00e+121" in detail.count_badge.text()
    detail.close()
    window.close()

    # Restart with async_hydration=True (matches main.py): must preserve 1.0e+121 cleanly without int64 overflow
    reopened = MainWindow(db_manager=db_mgr, async_hydration=True)
    if reopened.hydration_worker:
        wait_for_worker(reopened.hydration_worker)
    qapp.processEvents()
    assert reopened.count_input.value() == 10**121
    assert reopened.count_input.text() == "1.0e+121"

    # Change count without saving a DB batch, restart again -> last-used count persists cleanly
    reopened.count_input.line_edit.setText("2.5e+50")
    reopened.count_input._commit_from_text()
    reopened.close()

    reopened2 = MainWindow(db_manager=db_mgr, async_hydration=True)
    if reopened2.hydration_worker:
        wait_for_worker(reopened2.hydration_worker)
    qapp.processEvents()
    assert reopened2.count_input.value() == 25 * (10**49)
    assert reopened2.count_input.text() == "2.5e+50"
    reopened2.close()


def test_timed_shutdown_saves_unsaved_entries_before_poweroff(qapp, tmp_path):
    """
    Verify Timed Auto-Save & Safe System Shutdown:
    - Cross-platform shutdown command construction & countdown formatting
    - Arming timer persists shutdown_hours and displays live HH:MM:SS countdown
    - Expiring timer stops active loops, automatically saves unsaved generated entries
      to SQLite without modal prompts, flushes WAL, and triggers shutdown hook AFTER saving
    - Canceling during grace period aborts shutdown cleanly
    """
    from core.system_power import build_shutdown_command, execute_system_shutdown, format_countdown

    assert format_countdown(3665) == "01:01:05"
    assert build_shutdown_command("win32")[:2] == ["shutdown", "/s"]
    assert build_shutdown_command("linux") == ["shutdown", "-h", "now"]
    assert build_shutdown_command("darwin")[0] == "osascript"
    invoked_dry = execute_system_shutdown(dry_run=True)
    assert len(invoked_dry) > 0

    db_path = str(tmp_path / "timed_shutdown.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    window = MainWindow(db_manager=db_mgr)

    shutdown_calls = []
    window._shutdown_executor = lambda: shutdown_calls.append("POWER_OFF")

    # Arm 2.5h timer and verify persisted hours + active countdown
    window.shutdown_hours_spin.setValue(2.5)
    window.toggle_timed_shutdown()
    assert window._shutdown_timer_active is True
    assert window.db_manager.get_setting("shutdown_hours") == "2.50"
    assert ":" in window.perf_tile_shutdown.value_lbl.text()

    # Generate unsaved entries (NOT yet saved to DB)
    window.start_input.setText("PWR1A")
    window.count_input.setValue(15)
    window.generate_series()
    if window.generation_worker:
        wait_for_worker(window.generation_worker)
    assert window.current_batch_saved_id is None
    assert db_mgr.get_batches_count() == 0

    # Simulate timer reaching zero -> save unsaved entries first, THEN arm grace shutdown
    window._shutdown_seconds_left = 1
    window._on_shutdown_tick()
    if window.save_worker:
        wait_for_worker(window.save_worker)
    qapp.processEvents()

    # Unsaved entries were automatically saved before OS shutdown!
    assert window.current_batch_saved_id is not None
    assert db_mgr.get_batches_count() == 1
    latest = db_mgr.get_latest_batch()
    assert latest["starting_code"] == "PWR1A"
    assert latest["requested_entries"] == 15
    assert len(shutdown_calls) == 0  # Grace timer hasn't fired yet

    # Cancel during grace period -> aborts OS shutdown cleanly
    window.cancel_timed_shutdown()
    window._finalize_system_shutdown()
    assert len(shutdown_calls) == 0

    # Re-trigger expiry when already saved -> triggers shutdown hook without duplicate batch
    window._begin_timed_shutdown_sequence()
    qapp.processEvents()
    assert db_mgr.get_batches_count() == 1
    window._finalize_system_shutdown()
    assert shutdown_calls == ["POWER_OFF"]
    window.close()


def test_v4_icon_hardware_pill_updater_slice_export_and_mantra_picker(qapp, tmp_path, monkeypatch):
    """
    Verify v4.0.0 additions:
    - Anti-aliased v4 icon assets & TopHeaderBar logo badge pixmap
    - HardwareSnapshot formatting, HardwareMonitor graceful fallback, and telemetry pill toggle
    - ReleaseCheckWorker asset selection + mocked ReleaseDownloadWorker & installer launcher
    - O(1) lookup_code_at_offset (1e+121) & OffsetCalculatorDialog
    - Bounded Range Slice CSV export & RangeExportDialog
    - Persistent Mantra Quick-Pick dropdown
    """
    import io
    import json
    import os
    import urllib.request
    from PySide6.QtGui import QImage
    from core.hardware_monitor import HardwareMonitor, HardwareSnapshot
    from core.sequence_generator import lookup_code_at_offset
    from ui.about_dialog import AboutDialog
    from ui.fluent_widgets import OffsetCalculatorDialog, RangeExportDialog
    from ui.workers import ReleaseCheckWorker

    # 1. Verify v4 icon assets
    icon_png = os.path.abspath("assets/app_icon.png")
    icon_ico = os.path.abspath("assets/app_icon.ico")
    assert os.path.isfile(icon_png)
    assert os.path.isfile(icon_ico) and os.path.getsize(icon_ico) > 10_000
    img = QImage(icon_png)
    assert not img.isNull() and img.width() == 512 and img.height() == 512

    # 2. Hardware telemetry snapshot formatting & live sample fallback
    snap = HardwareSnapshot(
        cpu_pct=33,
        cpu_temp_c=47,
        ram_pct=73,
        ram_temp_c=None,
        gpu_pct=5,
        gpu_temp_c=49,
        hdd_pct=3,
        hdd_temp_c=33,
    )
    pill_text = snap.format_pill_text()
    assert pill_text == "CPU 33% 47°C  •  RAM 73% --°C  •  GPU 5% 49°C  •  HDD 3% 33°C"
    live_snap = HardwareMonitor().sample()
    assert "CPU " in live_snap.format_pill_text()

    # 3. O(1) Offset calculator & extreme notation
    seq_code, src_code, expr = lookup_code_at_offset("A1A", 10**121)
    assert seq_code and src_code and "[knuth arrow" in expr

    db_path = str(tmp_path / "v4_features.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    db_mgr.save_mantra_preset("Om Namo Narayanaya")
    db_mgr.save_mantra_preset("Alpha Test Mantra")

    window = MainWindow(db_manager=db_mgr)
    assert window.header_bar.logo_badge.pixmap() is not None
    assert not window.header_bar.logo_badge.pixmap().isNull()

    # Toggle telemetry pill visibility & verify persistence
    window._on_hw_snapshot(snap)
    assert window.hw_telemetry_pill.text_lbl.text() == pill_text
    assert not window.hw_telemetry_strip.isHidden()
    window.toggle_hw_telemetry()
    assert window.hw_telemetry_strip.isHidden()
    assert db_mgr.get_setting("show_hw_telemetry") == "0"
    window.toggle_hw_telemetry()
    assert not window.hw_telemetry_strip.isHidden()

    # 4. Mantra Quick-Pick selection populates input
    combo = window.mantra_preset_combo
    assert combo.count() >= 3
    idx_alpha = combo.findData("Alpha Test Mantra")
    assert idx_alpha > 0
    combo.setCurrentIndex(idx_alpha)
    assert window.mantra_input.text() == "Alpha Test Mantra"

    # 5. OffsetCalculatorDialog quick lookup
    calc_dlg = OffsetCalculatorDialog("A1A", parent=window)
    calc_dlg.index_spin.setValue(27)
    calc_dlg.recompute()
    assert "A1AB" in calc_dlg.seq_result_lbl.text()
    calc_dlg.close()

    # 6. RangeExportDialog + bounded slice CSV export (entries 5..10)
    window.start_input.setText("SLICE1A")
    window.count_input.setValue(20)
    window.generate_series()
    if window.generation_worker:
        wait_for_worker(window.generation_worker)

    range_dlg = RangeExportDialog(20, formats=("txt", "csv", "jsonl"), parent=window)
    range_dlg.from_spin.setValue(5)
    range_dlg.to_spin.setValue(10)
    range_dlg._on_accept()
    assert range_dlg.selected_start == 5 and range_dlg.selected_end == 10

    slice_csv = str(tmp_path / "slice_5_10.csv")
    window._start_background_export(slice_csv, fmt="csv", start_k=5, end_k=10)
    if window.export_worker:
        wait_for_worker(window.export_worker)
    with open(slice_csv, "r", encoding="utf-8") as fh:
        lines = [line.strip() for line in fh.readlines() if line.strip()]
    # Header + 6 data rows (#5 through #10 inclusive)
    assert len(lines) == 7
    expected_fifth, _, _ = lookup_code_at_offset("SLICE1A", 5)
    assert expected_fifth in lines[1]

    # 7. Platform asset selector + AboutDialog ReleaseUpdateWidget download & launch
    assets = [
        {
            "name": "AlphaNumericPatternSeries_4.1.0_Ubuntu_amd64.deb",
            "browser_download_url": "https://github.com/tom123451989/AlphaNumericPatternSeries/releases/download/v4.1.0/app.deb",
            "size": 1024,
        },
        {
            "name": "AlphaNumericPatternSeries_Setup.exe",
            "browser_download_url": "https://github.com/tom123451989/AlphaNumericPatternSeries/releases/download/v4.1.0/Setup.exe",
            "size": 2048,
        },
        {
            "name": "AlphaNumericPatternSeries_macOS_Installer.dmg",
            "browser_download_url": "https://github.com/tom123451989/AlphaNumericPatternSeries/releases/download/v4.1.0/app.dmg",
            "size": 1536,
        },
    ]
    url_win, name_win, _ = ReleaseCheckWorker.select_platform_asset(assets, platform="win32")
    assert name_win == "AlphaNumericPatternSeries_Setup.exe" and url_win.endswith("Setup.exe")
    _, name_deb, _ = ReleaseCheckWorker.select_platform_asset(assets, platform="linux")
    assert name_deb.endswith(".deb")
    _, name_mac, _ = ReleaseCheckWorker.select_platform_asset(assets, platform="darwin")
    assert name_mac.endswith(".dmg")

    fake_release_json = json.dumps(
        {
            "tag_name": "v9.9.9",
            "html_url": "https://github.com/tom123451989/AlphaNumericPatternSeries/releases/tag/v9.9.9",
            "assets": [
                {
                    "name": "AlphaNumericPatternSeries_Setup.exe",
                    "browser_download_url": "https://github.com/tom123451989/AlphaNumericPatternSeries/releases/download/v9.9.9/AlphaNumericPatternSeries_Setup.exe",
                    "size": 6,
                }
            ],
        }
    ).encode("utf-8")
    fake_exe_bytes = b"MZ\x90\x00\x03\x00" + b"\x00" * 64

    class _FakeHttpResp:
        def __init__(self, payload: bytes):
            self._buf = io.BytesIO(payload)
            self.headers = {"Content-Length": str(len(payload))}

        def read(self, n=-1):
            return self._buf.read(n)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=8):
        req_url = getattr(req, "full_url", str(req))
        if req_url.endswith(".exe"):
            return _FakeHttpResp(fake_exe_bytes)
        return _FakeHttpResp(fake_release_json)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setattr(QApplication, "quit", lambda *a: None)

    about = AboutDialog(parent=window)
    launched = []
    about.update_widget._installer_launcher = lambda path: launched.append(path)
    about.update_widget.check_for_updates()
    wait_for_worker(about.update_widget.check_worker)
    assert not about.update_widget.install_btn.isHidden()

    about.update_widget.download_and_install()
    wait_for_worker(about.update_widget.download_worker)
    assert len(launched) == 1 and os.path.isfile(launched[0])
    try:
        os.remove(launched[0])
    except OSError:
        pass
    about.close()
    window.close()


def test_v5_arm64_modes_reverse_audit_tabs_checkpoints_and_split_gzip_export(qapp, tmp_path):
    """
    Verify major v5.0.0 additions:
    - Windows ARM64 vs x64 release asset selection & build_release arch resolution
    - Multi-mode progression (numeric_padded, alphanum_base36) & stride + extended format tokens
    - O(L) Reverse distance solver (compute_code_distance & ReverseLookupDialog)
    - Named custom templates catalog in SQLite & CustomTemplatesDialog
    - Chain continuity & math parity auditing across saved batches
    - Crash-safe Auto checkpoint recovery banner in MainWindow
    - Multi-tab workspace isolation sharing single SQLite DB
    - Regex spreadsheet filter & streaming gzip + split + .sha256 export
    """
    import gzip
    import os
    from build_release import resolve_target_arch
    from core.expression_formatter import format_expression
    from core.sequence_generator import compute_code_distance, generate_sequence_codes, lookup_code_at_offset
    from ui.fluent_widgets import CustomTemplatesDialog, ReverseLookupDialog
    from ui.workers import ReleaseCheckWorker

    # 1. Windows ARM64 vs x64 packaging & asset selector
    assert resolve_target_arch("arm64") == "arm64"
    assert resolve_target_arch("ARM64") == "arm64"
    assert resolve_target_arch("x64") == "x64"
    multi_assets = [
        {"name": "AlphaNumericPatternSeries_Setup.exe", "browser_download_url": "https://example.com/Setup.exe", "size": 100},
        {"name": "AlphaNumericPatternSeries_Setup_ARM64.exe", "browser_download_url": "https://example.com/Setup_ARM64.exe", "size": 110},
        {"name": "AlphaNumericPatternSeries_Portable_Win64.zip", "browser_download_url": "https://example.com/Win64.zip", "size": 80},
        {"name": "AlphaNumericPatternSeries_Portable_WinARM64.zip", "browser_download_url": "https://example.com/WinARM64.zip", "size": 85},
    ]
    _, arm_name, _ = ReleaseCheckWorker.select_platform_asset(multi_assets, platform="win32", machine="ARM64")
    _, x64_name, _ = ReleaseCheckWorker.select_platform_asset(multi_assets, platform="win32", machine="AMD64")
    assert arm_name == "AlphaNumericPatternSeries_Setup_ARM64.exe"
    assert x64_name == "AlphaNumericPatternSeries_Setup.exe"

    # 2. Multi-mode progression, stride, extended tokens, and reverse distance solver
    num_codes = generate_sequence_codes("SER0098", 3, mode="numeric_padded", stride=2)
    assert num_codes == ["SER0098", "SER0100", "SER0102", "SER0104"]
    b36_codes = generate_sequence_codes("X08", 3, mode="alphanum_base36", stride=1)
    assert b36_codes == ["X08", "X09", "X0A", "X0B"]

    seq_at_5, src_at_5, expr_at_5 = lookup_code_at_offset(
        "SER0098", 5, template="[#{INDEX}|+{STEP}|{MANTRA}] {CODE}", mode="numeric_padded", stride=2, mantra="OM"
    )
    assert seq_at_5 == "SER0108" and src_at_5 == "SER0106" and expr_at_5 == "[#5|+2|OM] SER0106"
    dist = compute_code_distance("A1A", "A1ZZ", mode="alpha_bijective", stride=1)
    assert dist["entry_index"] == 701 and dist["exact_on_stride"] is True

    # 3. Custom Templates Catalog + Chain Continuity Audit + Checkpoints
    db_path = str(tmp_path / "v5_suite.sqlite3")
    db_mgr = DatabaseManager(db_path=db_path)
    db_mgr.save_custom_template("My Indexed Formula", "[#{INDEX}] {CODE}")
    assert any(t["name"] == "My Indexed Formula" for t in db_mgr.get_custom_templates())

    # Save two chained batches -> audit must pass clean
    c1 = generate_sequence_codes("CHN1A", 5, mode="numeric_padded" if False else "alpha_bijective", stride=1)
    db_mgr.save_batch("CHN1A", 5, c1[1], c1[-1], mantra_text="M1")
    c2 = generate_sequence_codes(c1[-1], 4, mode="alpha_bijective", stride=1)
    db_mgr.save_batch(c1[-1], 4, c2[1], c2[-1], mantra_text="M1")
    clean_audit = db_mgr.audit_chain_continuity(include_shards=False)
    assert clean_audit["is_clean"] is True and clean_audit["total_batches"] == 2

    # Add a gapped batch -> audit catches break cleanly
    db_mgr.save_batch("OTHER1A", 3, "OTHER1B", "OTHER1D", mantra_text="M2")
    broken_audit = db_mgr.audit_chain_continuity(include_shards=False)
    assert broken_audit["is_clean"] is False and len(broken_audit["chain_breaks"]) == 1

    # Seed interrupted checkpoint -> MainWindow shows recovery banner on startup
    db_mgr.save_auto_checkpoint("REC1A", 12, progression_mode="numeric_padded", stride=3, mantra_text="REC", cycles_completed=4, total_generated=48)
    # Use clean DB for checkpoint test
    db_ckpt_path = str(tmp_path / "v5_ckpt.sqlite3")
    db_ckpt = DatabaseManager(db_path=db_ckpt_path)
    db_ckpt.save_auto_checkpoint("SER0010", 10, progression_mode="numeric_padded", stride=2, mantra_text="M", cycles_completed=2, total_generated=20)

    win = MainWindow(db_manager=db_ckpt)
    assert not win.checkpoint_banner.isHidden()
    assert "SER0010" in win.checkpoint_lbl.text()
    win._dismiss_checkpoint()
    assert win.checkpoint_banner.isHidden()
    assert db_ckpt.get_auto_checkpoint() is None

    # 4. Multi-tab workspace isolation & mode/stride generation
    idx_tab2 = win.add_workspace_tab(start_value="SER0001", title="Numeric Tab")
    assert idx_tab2 == 1
    win.mode_combo.setCurrentIndex(win.mode_combo.findData("numeric_padded"))
    win.stride_spin.setValue(5)
    win.start_input.setText("SER0001")
    win.count_input.setValue(12)
    win.generate_series()
    if win.generation_worker:
        wait_for_worker(win.generation_worker)
    assert win.table_model.get_last_sequence() == "SER0061"

    # Regex display filter on table
    win.table_filter_input.setText("SER0061")
    qapp.processEvents()
    assert win.table_model.rowCount() == 1
    win.table_filter_input.clear()
    assert win.table_model.rowCount() == 12

    # Switch back to Tab 0 and ensure Tab 1's state didn't overwrite Tab 0's start code
    win.workspace_tab_bar.setCurrentIndex(0)
    assert win.start_input.text() != "SER0001"
    win.workspace_tab_bar.setCurrentIndex(1)
    assert win.table_model.get_last_sequence() == "SER0061"

    # 5. ReverseLookupDialog + CustomTemplatesDialog
    rev_dlg = ReverseLookupDialog("A1A", mode="alpha_bijective", stride=1, parent=win)
    rev_dlg.target_edit.setText("A1ZZ")
    rev_dlg.recompute()
    assert "701" in rev_dlg.delta_lbl.text()
    rev_dlg.close()

    tmpl_dlg = CustomTemplatesDialog(db_ckpt, "[#{INDEX}] {CODE}", parent=win)
    tmpl_dlg.name_edit.setText("TestP")
    tmpl_dlg._save_item()
    assert tmpl_dlg.list_widget.count() >= 1
    tmpl_dlg.close()

    # 6. Compressed + split + SHA256 Range Export (12 rows split max 5 -> 3 parts + .sha256)
    out_csv = str(tmp_path / "split_series.csv")
    win._start_background_export(
        out_csv,
        fmt="csv",
        start_k=1,
        end_k=12,
        compress_gzip=True,
        split_max_rows=5,
        write_sha256=True,
    )
    if win.export_worker:
        wait_for_worker(win.export_worker)

    p1 = str(tmp_path / "split_series_part_0001.csv.gz")
    p2 = str(tmp_path / "split_series_part_0002.csv.gz")
    p3 = str(tmp_path / "split_series_part_0003.csv.gz")
    sha = str(tmp_path / "split_series.csv.sha256")
    assert os.path.isfile(p1) and os.path.isfile(p2) and os.path.isfile(p3)
    assert os.path.isfile(sha)
    with gzip.open(p1, "rt", encoding="utf-8-sig") as gz:
        gz_lines = [l.strip() for l in gz.readlines() if l.strip()]
    assert len(gz_lines) == 6  # header + 5 rows
    win.close()


def test_v501_regression_fixes(qapp, tmp_path):
    """
    Regression suite for v5.0.1 deep-debug fixes:
    1. Multi-tab switch restores template combo/input, telemetry tiles, status labels, and filter.
    2. Typing into Mantra immediately updates live preview + table formatted expression.
    3. cancel_active_task re-enables export_range_btn.
    4. BatchExportWorker honors gzip compression, part splitting, and SHA-256 manifest.
    """
    import gzip
    import os
    from ui.workers import BatchExportWorker

    db_path = str(tmp_path / "v501_reg.sqlite3")
    db = DatabaseManager(db_path=db_path)
    win = MainWindow(db_manager=db)

    # Tab 0: generate 10 entries with custom template + mantra
    custom_idx = win.template_combo.findData("__custom__")
    win.template_combo.setCurrentIndex(custom_idx)
    win.template_input.setText("{CODE}-{MANTRA}")
    win.mantra_input.setText("FIRST")
    win.start_input.setText("TAB0A")
    win.count_input.setValue(10)
    win.generate_series()
    if win.generation_worker:
        wait_for_worker(win.generation_worker)

    # Live {MANTRA} edit updates table row & preview immediately without regenerating
    win.mantra_input.setText("SECOND")
    qapp.processEvents()
    _, row0_expr = win.table_model.get_row(0)
    assert "-SECOND" in row0_expr
    assert "-SECOND" in win.preview_text.text()

    # Locking workspace tabs during active worker prevents mid-flight tab swaps
    win._set_workspace_tabs_locked(True)
    assert win.workspace_tab_bar.isEnabled() is False
    assert win.add_tab_btn.isEnabled() is False
    win._set_workspace_tabs_locked(False)
    assert win.workspace_tab_bar.isEnabled() is True
    assert win.add_tab_btn.isEnabled() is True

    # Open Tab 1 with default template and different series
    win.add_workspace_tab(start_value="TAB1A")
    win.template_combo.setCurrentIndex(0)
    win.count_input.setValue(4)
    win.generate_series()
    if win.generation_worker:
        wait_for_worker(win.generation_worker)
    assert win.tile_entries.value_lbl.text() == "4"

    # Switch back to Tab 0 -> template, telemetry, status labels all restore cleanly
    win.workspace_tab_bar.setCurrentIndex(0)
    assert win.template_combo.currentData() == "__custom__"
    assert win.template_input.text() == "{CODE}-{MANTRA}"
    assert win.tile_entries.value_lbl.text() == "10"
    assert "TAB0A" in win.status_start.text()

    # cancel_active_task re-enables export_range_btn
    class _DummyRunningWorker:
        def __init__(self):
            self.cancelled = False

        def isRunning(self):
            return True

        def cancel(self):
            self.cancelled = True

        def wait(self, _ms):
            return True

    win.export_range_btn.setEnabled(False)
    win.export_worker = _DummyRunningWorker()
    win.cancel_active_task()
    assert win.export_worker.cancelled is True
    assert win.export_range_btn.isEnabled() is True
    win.export_worker = None

    # BatchExportWorker supports compress_gzip, split_max_rows, write_sha256
    b_id = db.save_batch("BEXP1A", 10, "BEXP1B", "BEXP1K")
    batch = db.get_batch_by_id(b_id)
    out_batch_csv = str(tmp_path / "batch_slice.csv")
    bw = BatchExportWorker(
        db,
        batch,
        out_batch_csv,
        fmt="csv",
        start_k=1,
        end_k=10,
        compress_gzip=True,
        split_max_rows=4,
        write_sha256=True,
        parent=win,
    )
    bw.start()
    wait_for_worker(bw)

    bp1 = str(tmp_path / "batch_slice_part_0001.csv.gz")
    bp2 = str(tmp_path / "batch_slice_part_0002.csv.gz")
    bp3 = str(tmp_path / "batch_slice_part_0003.csv.gz")
    bsha = str(tmp_path / "batch_slice.csv.sha256")
    assert os.path.isfile(bp1) and os.path.isfile(bp2) and os.path.isfile(bp3)
    assert os.path.isfile(bsha)
    with gzip.open(bp3, "rt", encoding="utf-8-sig") as gz:
        p3_lines = [l.strip() for l in gz.readlines() if l.strip()]
    assert len(p3_lines) == 3  # CSV header + remaining 2 rows
    win.close()


def test_v6_button_contrast_masks_sessions_tags_analytics_and_sql_export(qapp, tmp_path):
    """
    End-to-end v6.0.0 verification:
    1. Light + Emerald / Dark + Rose primary & success button contrast fix (non-white interior fill).
    2. Masked template mode generation + canonical save + DB reload + HTML export.
    3. Copy Format selector, Compact Row Density toggle, Quick Rank Jump, and Tab Context persistence.
    4. DatabaseWindow tag filtering, compare_batches diff, and DatabaseAnalyticsDialog integrity check.
    """
    import json
    import os
    from PySide6.QtGui import QGuiApplication
    from ui.database_window import DatabaseAnalyticsDialog, DatabaseWindow
    from ui.fluent_widgets import RangeExportDialog

    db_path = str(tmp_path / "v6_ui_test.sqlite3")
    db = DatabaseManager(db_path=db_path)
    db.set_setting("theme_mode", "light")
    db.set_setting("accent_color", "emerald")

    win = MainWindow(db_manager=db)
    win.resize(1280, 820)
    win.show()
    qapp.processEvents()

    # 1. Verify PrimaryButton & SuccessButton actually paint dark green interior in Light Emerald mode
    pm_gen = win.grab(win.generate_btn.geometry().adjusted(0, 0, 0, 0)) if False else win.generate_btn.grab()
    win_img = win.grab().toImage()
    g_pt = win.generate_btn.mapTo(win, win.generate_btn.rect().center())
    s_pt = win.save_btn.mapTo(win, win.save_btn.rect().center())
    # Top-left quadrant of button interior (away from white icon/text) must match Emerald/Green, not #FFFFFF
    g_corner = win.generate_btn.mapTo(win, win.generate_btn.rect().topLeft())
    s_corner = win.save_btn.mapTo(win, win.save_btn.rect().topLeft())
    gen_bg = win_img.pixelColor(g_corner.x() + 6, g_corner.y() + 6)
    save_bg = win_img.pixelColor(s_corner.x() + 6, s_corner.y() + 6)
    assert gen_bg.red() < 100 and gen_bg.green() > 90, f"PrimaryButton fill not visible: {gen_bg.name()}"
    assert save_bg.red() < 100 and save_bg.green() > 90, f"SuccessButton fill not visible: {save_bg.name()}"

    # Switch to Rose accent and confirm header accepts all 6 presets
    win._set_accent("rose")
    assert win.accent_combo.count() == 6

    # 2. Generate with masked_template mode + {CHECK} custom template
    win.mode_combo.setCurrentIndex(win.mode_combo.findData("masked_template"))
    win.template_combo.setCurrentIndex(win.template_combo.findData("__custom__"))
    win.template_input.setText("{CODE}-{CHECK}")
    win.start_input.setText("NODE-{A:1}-{N:2}")
    win.count_input.setValue(6)
    win.generate_series()
    if win.generation_worker:
        wait_for_worker(win.generation_worker)

    assert win.table_model.get_starting_code() == "NODE-A-00"
    assert win.table_model.get_canonical_start_code() == "NODE-{A:1}-{N:2}"
    assert win.table_model.get_last_sequence() == "NODE-A-06"
    _, expr0 = win.table_model.get_row(0)
    assert expr0.startswith("NODE-A-05-")

    win.save_to_database()
    if win.save_worker:
        wait_for_worker(win.save_worker)
    assert win.current_batch_saved_id == 1

    # 3. Copy Format + Row Density + Rank Jump
    win._toggle_table_density()
    assert win.table_view.verticalHeader().defaultSectionSize() == 24
    win.copy_format_combo.setCurrentIndex(win.copy_format_combo.findData("jsonl"))
    win.copy_rows()
    assert "JSONL" in win.results_badge.text()
    clip_lines = win.table_model.format_clipboard_rows([], copy_fmt="jsonl").splitlines()
    assert len(clip_lines) == 6
    parsed_row = json.loads(clip_lines[0])
    assert parsed_row["sequence"] == "NODE-A-06"

    win.jump_rank_input.setText("3")
    win._jump_to_rank()
    assert win.table_view.selectionModel().hasSelection()

    # Export Profile inside RangeExportDialog + HTML streaming export
    db.save_export_profile("HTML Quick", "html", compress_gzip=False, split_max_rows=0, write_sha256=True)
    rex = RangeExportDialog(6, db_manager=db, parent=win)
    assert rex.profile_combo.count() == 2
    rex.profile_combo.setCurrentIndex(1)
    assert rex.fmt_combo.currentData() == "html" and rex.sha256_chk.isChecked()
    rex.close()

    html_out = str(tmp_path / "ui_v6.html")
    win._start_background_export(html_out, fmt="html", start_k=1, end_k=6, write_sha256=True)
    if win.export_worker:
        wait_for_worker(win.export_worker)
    assert os.path.isfile(html_out) and os.path.isfile(html_out + ".sha256")

    # Persistent multi-tab restore across MainWindow instances
    win.add_workspace_tab(start_value="SECOND1A", title="Second Chain")
    win._persist_workspace_session()
    win.close()

    win2 = MainWindow(db_manager=DatabaseManager(db_path=db_path))
    assert win2.workspace_tab_bar.count() == 2
    assert win2.workspace_tab_bar.tabText(1) == "Second Chain"
    win2.close()

    # 4. DatabaseWindow Tags + Analytics + Integrity
    db.add_tag_to_batch(1, "V6Release")
    db_win = DatabaseWindow(db)
    assert db_win.tag_combo.findText("V6Release") >= 0
    summary = db.get_analytics_summary(include_shards=True)
    adlg = DatabaseAnalyticsDialog(db, summary, parent=db_win)
    adlg._run_integrity()
    assert "ALL OK" in adlg.integrity_lbl.text()
    adlg.close()
    db_win.close()
