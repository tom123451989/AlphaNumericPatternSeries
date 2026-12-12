"""
Tests for the Frameless Windows 11 Hybrid Installer UI (installer_gui/installer_app.py).
"""

import time
import pytest
from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtWidgets import QApplication

from installer_gui.installer_app import InstallerWindow


@pytest.fixture(scope="session")
def installer_qapp():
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


def test_installer_welcome_customize_progress_and_complete(installer_qapp, tmp_path):
    win = InstallerWindow()

    # Frameless translucent window shell
    assert bool(win.windowFlags() & Qt.WindowType.FramelessWindowHint)
    assert win.stack.currentIndex() == 0
    assert win.install_btn.text() == "Install"
    assert win.customize_drawer.isHidden() is True

    # Customize toggle expands options cleanly
    win.toggle_customize()
    assert win._customize_open is True
    assert win.customize_drawer.isHidden() is False
    assert win.desktop_chk.isChecked() is True
    assert win.startmenu_chk.isChecked() is True

    # Simulate progress updates and completion screen
    win._on_install_progress(45, "Extracting files...")
    assert win.progress_pct_lbl.text() == "45%"
    assert win.progress_status_lbl.text() == "Extracting files..."

    fake_exe = tmp_path / "AlphaNumericPatternSeries.exe"
    fake_exe.write_text("", encoding="utf-8")
    win._on_install_succeeded(str(fake_exe))
    assert win.stack.currentIndex() == 2
    assert win.launch_btn.text() == "Launch App"
    assert str(tmp_path) in win.complete_path_lbl.text()

    # Process checkmark animation briefly and close cleanly
    for _ in range(5):
        QCoreApplication.processEvents()
        time.sleep(0.01)
    win.close()
    win.deleteLater()
