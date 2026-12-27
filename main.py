"""
AlphaNumeric Pattern Series Generator
Windows Desktop Application

Main Entry Point.
"""

import os
import sys

from cli.runner import run_cli, should_run_cli
from core.version import APP_NAME, APP_USER_MODEL_ID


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
    # Headless CLI & automation path: runs without importing Qt widgets or requiring a display server
    if should_run_cli(sys.argv[1:]):
        sys.exit(run_cli(sys.argv[1:]))

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from database.database_manager import DatabaseManager
    from ui.main_window import MainWindow

    # Register consistent Windows AppUserModelID matching our Start Menu & Desktop
    # shortcut AppUserModelID so Windows 11 taskbar grouping and icon lookup stay reliable.
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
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
        window = MainWindow(db_manager=db_manager, async_hydration=True)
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
