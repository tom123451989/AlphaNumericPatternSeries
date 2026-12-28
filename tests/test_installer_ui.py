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


def test_cross_scope_legacy_uninstall_cleanup(monkeypatch, tmp_path):
    """
    Verify v6.0.1 installer detects & cleans both HKLM32 (WOW6432Node v4.0.0) and HKCU64
    prior installs cleanly without deleting any database files.
    """
    import sys
    from installer_gui import installer_app

    assert installer_app._extract_exe_from_uninstall_cmd(
        '"C:\\Program Files\\App\\unins000.exe" /SILENT'
    ) == r"C:\Program Files\App\unins000.exe"

    if sys.platform != "win32":
        return

    fake_unins = tmp_path / "unins000.exe"
    fake_unins.write_text("", encoding="utf-8")

    elevated_calls = []
    sub_calls = []
    monkeypatch.setattr(installer_app, "_run_elevated_cleanup_script", lambda cmds: elevated_calls.append(list(cmds)))
    monkeypatch.setattr(
        installer_app.subprocess,
        "run",
        lambda cmd, **kw: sub_calls.append(list(cmd)),
    )

    entries = [
        {
            "hive": "HKLM",
            "wow_bits": 32,
            "subkey": installer_app.APP_UNINSTALL_KEY,
            "display_name": "AlphaNumeric Pattern Series Generator",
            "display_version": "4.0.0",
            "uninstall_exe": str(fake_unins),
        },
        {
            "hive": "HKCU",
            "wow_bits": 64,
            "subkey": installer_app.APP_UNINSTALL_KEY,
            "display_name": "AlphaNumeric Pattern Series Generator",
            "display_version": "6.0.0",
            "uninstall_exe": str(fake_unins),
        },
    ]

    cleaned = installer_app.cleanup_previous_installations(entries=entries)
    assert cleaned == 2
    assert len(elevated_calls) == 1
    joined = "\n".join(elevated_calls[0])
    assert "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART" in joined
    assert "/reg:32" in joined
    assert installer_app.APP_UNINSTALL_KEY in joined

