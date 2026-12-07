"""
AlphaNumeric Pattern Series Generator
Windows Desktop Application

Main Entry Point.
"""

import os
import sys
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from database.database_manager import DatabaseManager
from ui.main_window import MainWindow


def get_asset_path(filename: str) -> str:
    """
    Get absolute path to resource, works for dev and PyInstaller bundle.
    """
    if hasattr(sys, "_MEIPASS"):
        # PyInstaller temporary extraction folder
        base_path = sys._MEIPASS
    else:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, "assets", filename)


def main():
    # Set Windows App ID for taskbar grouping during python development.
    # When packaged as a standalone executable (sys.frozen is True), setting an explicit
    # AppUserModelID that is not registered with an installed Start Menu shortcut causes
    # the Windows Taskbar right-click Jump List header to display a generic blank document icon.
    # Leaving it unset when frozen allows Windows to query AlphaNumericPatternSeries.exe directly
    # and extract its embedded PE icon resource for the Jump List and taskbar pinning.
    if not getattr(sys, "frozen", False):
        try:
            import ctypes
            myappid = "alphanumeric.pattern.series.generator.v1"
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName("AlphaNumeric Pattern Series Generator")
    app.setApplicationDisplayName("AlphaNumeric Pattern Series Generator")
    app.setOrganizationName("AlphaNumericPatternSeries")

    # Load application icon
    icon_path = get_asset_path("app_icon.ico")
    app_icon = None
    if os.path.exists(icon_path):
        app_icon = QIcon(icon_path)
    else:
        png_path = get_asset_path("app_icon.png")
        if os.path.exists(png_path):
            app_icon = QIcon(png_path)

    if app_icon:
        app.setWindowIcon(app_icon)

    # Initialize SQLite database and launch main window
    try:
        db_manager = DatabaseManager()
        window = MainWindow(db_manager=db_manager)
        if app_icon:
            window.setWindowIcon(app_icon)
        window.show()
        sys.exit(app.exec())
    except Exception as exc:
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.critical(
            None,
            "Application Startup Error",
            f"AlphaNumeric Pattern Series Generator encountered an error on launch:\n\n{exc}\n\n"
            "Please ensure the application has write permissions to its database directory.",
        )
        sys.exit(1)


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    main()
