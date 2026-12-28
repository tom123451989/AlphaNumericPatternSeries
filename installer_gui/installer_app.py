"""
Premium Frameless Windows 11 Hybrid Installer for AlphaNumeric Pattern Series Generator.

Architecture:
- Frameless modern dark Fluent PySide6 frontend (rounded corners, subtle drop shadow,
  custom draggable title bar, 3-step animated Welcome -> Progress -> Completion flow)
- Silent Inno Setup payload engine executed cleanly in a background QThread so the UI
  stays 60fps responsive while providing genuine Windows Installed Apps registration,
  unins000.exe support, and AppUserModelID-pinned Start Menu & Desktop shortcuts.
"""

import os
import shlex
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QSize,
    Qt,
    QThread,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

# Ensure root package imports work in both source runs and PyInstaller onefile bundles
_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

try:
    from core.version import APP_DEVELOPER, APP_NAME, APP_VERSION
except ImportError:
    APP_NAME = "AlphaNumeric Pattern Series Generator"
    APP_VERSION = "2.0.0"
    APP_DEVELOPER = "Chotu TPP"


INSTALLER_QSS = """
QWidget#RootTransparent {
    background: transparent;
}

QFrame#InstallerShell {
    background-color: #11141B;
    border: 1px solid #2B3345;
    border-radius: 14px;
    font-family: 'Segoe UI Variable', 'Segoe UI Variable Text', 'Segoe UI', sans-serif;
    color: #F3F5F8;
}

QFrame#InstallerShell QLabel {
    background: transparent;
    color: #F3F5F8;
}

QFrame#TitleBar {
    background-color: #151922;
    border-top-left-radius: 14px;
    border-top-right-radius: 14px;
    border-bottom: 1px solid #222938;
}

QPushButton#TitleMinBtn, QPushButton#TitleCloseBtn {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #9CA6B8;
    font-size: 13px;
    font-weight: 600;
}

QPushButton#TitleMinBtn:hover {
    background-color: #252C3B;
    color: #F3F5F8;
}

QPushButton#TitleCloseBtn:hover {
    background-color: #C42B1C;
    color: #FFFFFF;
}

QLabel#VersionPill {
    background-color: #173047;
    color: #4CC2FF;
    border: 1px solid #244869;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#HeroTitle {
    font-family: 'Segoe UI Variable Display', 'Segoe UI Variable', 'Segoe UI', sans-serif;
    font-size: 21px;
    font-weight: 600;
    color: #F8FAFC;
}

QLabel#SubtleText {
    font-size: 13px;
    color: #9CA6B8;
}

QLabel#PercentReadout {
    font-family: 'Cascadia Mono', 'Consolas', monospace;
    font-size: 15px;
    font-weight: 600;
    color: #4CC2FF;
}

QFrame#CustomizeDrawer {
    background-color: #171C26;
    border: 1px solid #293142;
    border-radius: 10px;
}

QLineEdit {
    background-color: #11141B;
    border: 1px solid #354055;
    border-radius: 7px;
    padding: 6px 10px;
    color: #F3F5F8;
    font-size: 12px;
}

QLineEdit:focus {
    border: 1.5px solid #4CC2FF;
}

QCheckBox {
    color: #DCE2EC;
    font-size: 12px;
    spacing: 8px;
    background: transparent;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #45526B;
    background-color: #11141B;
}

QCheckBox::indicator:checked {
    background-color: #0078D4;
    border-color: #4CC2FF;
}

QPushButton#PrimaryCTA {
    background-color: #0078D4;
    border: 1px solid #2292EC;
    border-radius: 8px;
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 600;
    padding: 10px 28px;
}

QPushButton#PrimaryCTA:hover {
    background-color: #1886DF;
}

QPushButton#PrimaryCTA:pressed {
    background-color: #0066B8;
}

QPushButton#SecondaryBtn {
    background-color: #1E2430;
    border: 1px solid #354055;
    border-radius: 7px;
    color: #DCE2EC;
    font-size: 12px;
    font-weight: 500;
    padding: 6px 12px;
}

QPushButton#SecondaryBtn:hover {
    background-color: #283040;
    border-color: #4CC2FF;
}

QPushButton#LinkBtn {
    background: transparent;
    border: none;
    color: #4CC2FF;
    font-size: 12px;
    font-weight: 500;
    padding: 4px 8px;
}

QPushButton#LinkBtn:hover {
    color: #82D6FF;
    text-decoration: underline;
}

QProgressBar#InstallProgressBar {
    background-color: #1D2330;
    border: 1px solid #2C3548;
    border-radius: 5px;
    height: 10px;
    text-align: center;
}

QProgressBar#InstallProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0078D4, stop:1 #4CC2FF);
    border-radius: 4px;
}
"""


def resolve_installer_resource(rel_path: str) -> str:
    """Resolve resource path across PyInstaller _MEIPASS and local source tree."""
    if hasattr(sys, "_MEIPASS"):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel_path)


def get_default_install_dir() -> str:
    local_app = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(local_app, "Programs", "AlphaNumericPatternSeries")


def existing_database_exists() -> bool:
    local_app = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    db_file = os.path.join(local_app, "AlphaNumericPatternSeries", "series_database.sqlite3")
    return os.path.isfile(db_file)


UNINSTALL_SUBPATH = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
APP_UNINSTALL_KEY = "{D377A37-9421-4DB3-A500-481E8CA10B1A}_is1"
APP_DISPLAY_PREFIX = "AlphaNumeric Pattern Series Generator"


def _extract_exe_from_uninstall_cmd(raw: str) -> str:
    txt = str(raw or "").strip()
    if not txt:
        return ""
    if txt.startswith('"'):
        end_q = txt.find('"', 1)
        return txt[1:end_q].strip() if end_q > 1 else txt.strip('"')
    exe_idx = txt.lower().find(".exe")
    if exe_idx >= 0:
        return txt[: exe_idx + 4].strip()
    return txt.split()[0]


def find_previous_uninstall_entries(
    target_key: str = APP_UNINSTALL_KEY,
    display_prefix: str = APP_DISPLAY_PREFIX,
) -> List[Dict[str, Any]]:
    """
    Scan ALL 4 Windows registry Uninstall views (HKCU 64/32 + HKLM 64/32) so
    legacy 32-bit/All-Users (e.g. v4.0.0 under HKLM WOW6432Node) and Current-User
    (v5.x/v6.x under HKCU) installations are all detected reliably.
    """
    if sys.platform != "win32":
        return []
    import winreg

    scopes = (
        ("HKCU", 64, winreg.HKEY_CURRENT_USER, winreg.KEY_WOW64_64KEY),
        ("HKCU", 32, winreg.HKEY_CURRENT_USER, winreg.KEY_WOW64_32KEY),
        ("HKLM", 64, winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
        ("HKLM", 32, winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY),
    )
    found: List[Dict[str, Any]] = []
    seen = set()

    for hive_name, wow_bits, hkey_root, wow_flag in scopes:
        try:
            parent = winreg.OpenKey(hkey_root, UNINSTALL_SUBPATH, 0, winreg.KEY_READ | wow_flag)
        except OSError:
            continue
        try:
            idx = 0
            while True:
                try:
                    sub_name = winreg.EnumKey(parent, idx)
                    idx += 1
                except OSError:
                    break
                matches_key = sub_name.lower() == target_key.lower()
                try:
                    sub_key = winreg.OpenKey(parent, sub_name, 0, winreg.KEY_READ | wow_flag)
                except OSError:
                    continue
                try:
                    disp_name = ""
                    disp_ver = ""
                    uninst_cmd = ""
                    try:
                        disp_name = str(winreg.QueryValueEx(sub_key, "DisplayName")[0] or "")
                    except OSError:
                        pass
                    if not matches_key and not disp_name.startswith(display_prefix):
                        continue
                    try:
                        disp_ver = str(winreg.QueryValueEx(sub_key, "DisplayVersion")[0] or "")
                    except OSError:
                        pass
                    try:
                        uninst_cmd = str(winreg.QueryValueEx(sub_key, "UninstallString")[0] or "")
                    except OSError:
                        pass
                    sig = (hive_name, wow_bits, sub_name.lower())
                    if sig in seen:
                        continue
                    seen.add(sig)
                    found.append(
                        {
                            "hive": hive_name,
                            "wow_bits": wow_bits,
                            "subkey": sub_name,
                            "display_name": disp_name,
                            "display_version": disp_ver,
                            "uninstall_exe": _extract_exe_from_uninstall_cmd(uninst_cmd),
                        }
                    )
                finally:
                    winreg.CloseKey(sub_key)
        finally:
            winreg.CloseKey(parent)
    return found


def _run_elevated_cleanup_script(commands: List[str]) -> None:
    """Execute privileged HKLM uninstaller/registry cleanup in a single UAC step if needed."""
    if sys.platform != "win32" or not commands:
        return
    import ctypes
    from ctypes import wintypes

    is_admin = False
    try:
        is_admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        is_admin = False

    fd, cmd_path = tempfile.mkstemp(prefix="anps_clean_", suffix=".cmd")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("@echo off\n")
            for line in commands:
                fh.write(line + "\n")

        if is_admin:
            subprocess.run(
                ["cmd.exe", "/c", cmd_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                check=False,
            )
            return

        class SHELLEXECUTEINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("fMask", ctypes.c_ulong),
                ("hwnd", wintypes.HWND),
                ("lpVerb", wintypes.LPCWSTR),
                ("lpFile", wintypes.LPCWSTR),
                ("lpParameters", wintypes.LPCWSTR),
                ("lpDirectory", wintypes.LPCWSTR),
                ("nShow", ctypes.c_int),
                ("hInstApp", wintypes.HINSTANCE),
                ("lpIDList", ctypes.c_void_p),
                ("lpClass", wintypes.LPCWSTR),
                ("hkeyClass", wintypes.HKEY),
                ("dwHotKey", wintypes.DWORD),
                ("hIcon", wintypes.HANDLE),
                ("hProcess", wintypes.HANDLE),
            ]

        SEE_MASK_NOCLOSEPROCESS = 0x00000040
        sei = SHELLEXECUTEINFO()
        sei.cbSize = ctypes.sizeof(SHELLEXECUTEINFO)
        sei.fMask = SEE_MASK_NOCLOSEPROCESS
        sei.lpVerb = "runas"
        sei.lpFile = "cmd.exe"
        sei.lpParameters = f'/c "{cmd_path}"'
        sei.nShow = 0  # SW_HIDE
        if ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei)) and sei.hProcess:
            ctypes.windll.kernel32.WaitForSingleObject(sei.hProcess, 60_000)
            ctypes.windll.kernel32.CloseHandle(sei.hProcess)
    except Exception:
        pass
    finally:
        try:
            if os.path.isfile(cmd_path):
                os.remove(cmd_path)
        except Exception:
            pass


def cleanup_previous_installations(entries: Optional[List[Dict[str, Any]]] = None) -> int:
    """
    Silently uninstall and remove ALL prior registry/binary instances (HKCU64, HKCU32,
    HKLM64, HKLM32) without touching user SQLite databases in %LOCALAPPDATA%.
    Returns the number of prior registry entries targeted for cleanup.
    """
    if sys.platform != "win32":
        return 0
    import winreg

    targets = find_previous_uninstall_entries() if entries is None else entries
    if not targets:
        return 0

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(
        ["taskkill.exe", "/f", "/im", "AlphaNumericPatternSeries.exe"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
        check=False,
    )

    seen_exes = set()
    hklm_commands: List[str] = []

    for item in targets:
        exe = str(item.get("uninstall_exe") or "").strip()
        hive = item.get("hive")
        wow_bits = int(item.get("wow_bits") or 64)
        subkey = str(item.get("subkey") or "")

        if hive == "HKCU":
            if exe and exe.lower() not in seen_exes and os.path.isfile(exe):
                seen_exes.add(exe.lower())
                subprocess.run(
                    [exe, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=creationflags,
                    check=False,
                )
            wow_flag = winreg.KEY_WOW64_32KEY if wow_bits == 32 else winreg.KEY_WOW64_64KEY
            try:
                winreg.DeleteKeyEx(winreg.HKEY_CURRENT_USER, f"{UNINSTALL_SUBPATH}\\{subkey}", wow_flag, 0)
            except OSError:
                pass
        elif hive == "HKLM":
            if exe and exe.lower() not in seen_exes and os.path.isfile(exe):
                seen_exes.add(exe.lower())
                hklm_commands.append(f'"{exe}" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART')
            full_reg_path = f"HKLM\\{UNINSTALL_SUBPATH}\\{subkey}"
            hklm_commands.append(f'reg delete "{full_reg_path}" /f /reg:{wow_bits} >nul 2>&1')

    if hklm_commands:
        _run_elevated_cleanup_script(hklm_commands)

    return len(targets)


class AnimatedCheckmarkWidget(QWidget):
    """Custom vector checkmark circle with smooth stroke reveal animation."""

    def __init__(self, size: int = 72, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._progress = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(460)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_tick)

    def start_animation(self) -> None:
        self._progress = 0.0
        self._anim.stop()
        self._anim.start()

    def _on_tick(self, value) -> None:
        self._progress = float(value)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h / 2.0
        radius = min(w, h) * 0.42

        # Outer emerald circle
        painter.setBrush(QColor("#10362B"))
        painter.setPen(QPen(QColor("#34D399"), 2.2))
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        if self._progress <= 0.0:
            painter.end()
            return

        # Checkmark polyline points relative to center
        p1 = QPointF(cx - radius * 0.36, cy + radius * 0.02)
        p2 = QPointF(cx - radius * 0.08, cy + radius * 0.30)
        p3 = QPointF(cx + radius * 0.40, cy - radius * 0.28)

        path = QPainterPath(p1)
        if self._progress < 0.45:
            t = self._progress / 0.45
            mid = QPointF(p1.x() + (p2.x() - p1.x()) * t, p1.y() + (p2.y() - p1.y()) * t)
            path.lineTo(mid)
        else:
            path.lineTo(p2)
            t = (self._progress - 0.45) / 0.55
            end = QPointF(p2.x() + (p3.x() - p2.x()) * t, p2.y() + (p3.y() - p2.y()) * t)
            path.lineTo(end)

        pen = QPen(QColor("#34D399"), 3.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.end()


class InstallerBackendWorker(QThread):
    """
    Runs the embedded silent Inno Setup payload off the GUI thread while
    monitoring installation progress and translating stages into clean UX status.
    """

    progress_changed = Signal(int, str)  # (percent, status_message)
    succeeded = Signal(str)             # installed_exe_path
    failed = Signal(str)                # error_message

    def __init__(
        self,
        install_dir: str,
        create_desktop: bool,
        create_startmenu: bool,
        retain_db: bool,
        payload_path: Optional[str] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.install_dir = install_dir
        self.create_desktop = create_desktop
        self.create_startmenu = create_startmenu
        self.retain_db = retain_db
        self.payload_path = payload_path or self._locate_payload()

    @staticmethod
    def _locate_payload() -> str:
        candidates = [
            resolve_installer_resource("payload_setup.exe"),
            resolve_installer_resource(os.path.join("build_release", "payload_setup.exe")),
        ]
        for path in candidates:
            if os.path.isfile(path):
                return path
        return candidates[0]

    def run(self) -> None:
        if not os.path.isfile(self.payload_path):
            self.failed.emit(
                f"Embedded installer payload was not found:\n{self.payload_path}"
            )
            return

        log_fd, log_path = tempfile.mkstemp(prefix="anps_setup_", suffix=".log")
        os.close(log_fd)

        try:
            self.progress_changed.emit(4, "Checking for previous versions...")
            cleanup_previous_installations()
            self.progress_changed.emit(8, "Preparing installation...")

            tasks: List[str] = []
            if self.create_startmenu:
                tasks.append("startmenuicon")
            if self.create_desktop:
                tasks.append("desktopicon")
            tasks_arg = ",".join(tasks)

            cmd = [
                self.payload_path,
                "/VERYSILENT",
                "/SUPPRESSMSGBOXES",
                "/NORESTART",
                f"/DIR={self.install_dir}",
                f"/TASKS={tasks_arg}",
                f"/LOG={log_path}",
                f"/RETAINDB={'1' if self.retain_db else '0'}",
            ]

            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )

            pct = 10
            stage = "Extracting files..."
            self.progress_changed.emit(pct, stage)
            started_at = time.monotonic()

            while proc.poll() is None:
                log_text = ""
                try:
                    if os.path.isfile(log_path):
                        with open(log_path, "r", encoding="utf-8", errors="ignore") as lf:
                            log_text = lf.read()
                except Exception:
                    pass

                lower_log = log_text.lower()
                if "creating icons" in lower_log or "shortcut" in lower_log or "uninstaller" in lower_log:
                    pct = max(pct, 84)
                    stage = "Configuring shortcuts..."
                elif "extracting" in lower_log or "copying" in lower_log or "dest filename" in lower_log:
                    file_hits = lower_log.count("dest filename")
                    pct = max(pct, min(78, 18 + file_hits * 2))
                    stage = "Extracting files..."
                else:
                    elapsed = time.monotonic() - started_at
                    pct = max(pct, min(68, 12 + int(elapsed * 8)))

                self.progress_changed.emit(pct, stage)
                self.msleep(150)

            ret = proc.returncode
            if ret != 0:
                self.failed.emit(
                    f"Windows installer exited with code {ret}. Please check permissions for:\n{self.install_dir}"
                )
                return

            self.progress_changed.emit(94, "Finishing up...")
            self.msleep(220)
            self.progress_changed.emit(100, "Installation complete!")

            exe_path = os.path.join(self.install_dir, "AlphaNumericPatternSeries.exe")
            self.succeeded.emit(exe_path)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            try:
                if os.path.isfile(log_path):
                    os.remove(log_path)
            except Exception:
                pass


class InstallerWindow(QMainWindow):
    """
    Frameless Windows 11-style setup window managing Welcome, Progress, and Completion views.
    """

    COLLAPSED_HEIGHT = 476
    EXPANDED_HEIGHT = 590

    def __init__(self, payload_path: Optional[str] = None):
        super().__init__()
        self.payload_path = payload_path
        self.installed_exe_path: str = os.path.join(
            get_default_install_dir(), "AlphaNumericPatternSeries.exe"
        )
        self.worker: Optional[InstallerBackendWorker] = None
        self._drag_offset: Optional[QPoint] = None
        self._customize_open = False

        self.setWindowTitle(f"{APP_NAME} Setup")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(616, self.COLLAPSED_HEIGHT)

        self._load_brand_pixmap()
        self._init_ui()
        self.setStyleSheet(INSTALLER_QSS)

    def _load_brand_pixmap(self) -> None:
        png_path = resolve_installer_resource(os.path.join("assets", "app_icon.png"))
        if os.path.isfile(png_path):
            self._brand_pixmap = QPixmap(png_path)
        else:
            # Clean programmatic placeholder brand icon if PNG is absent
            pm = QPixmap(128, 128)
            pm.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pm)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setBrush(QColor("#0078D4"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(8, 8, 112, 112, 24, 24)
            painter.setPen(QColor("#FFFFFF"))
            painter.setFont(QFont("Segoe UI", 36, QFont.Weight.Bold))
            painter.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, "A1")
            painter.end()
            self._brand_pixmap = pm

    def _init_ui(self) -> None:
        root = QWidget()
        root.setObjectName("RootTransparent")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(18, 18, 18, 18)

        self.shell = QFrame()
        self.shell.setObjectName("InstallerShell")
        shadow = QGraphicsDropShadowEffect(self.shell)
        shadow.setBlurRadius(32)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 150))
        self.shell.setGraphicsEffect(shadow)

        shell_layout = QVBoxLayout(self.shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        # 1. Custom Draggable Title Bar
        self.title_bar = QFrame()
        self.title_bar.setObjectName("TitleBar")
        self.title_bar.setFixedHeight(40)
        tb_layout = QHBoxLayout(self.title_bar)
        tb_layout.setContentsMargins(14, 4, 8, 4)
        tb_layout.setSpacing(10)

        mini_icon = QLabel()
        mini_icon.setFixedSize(20, 20)
        mini_icon.setPixmap(
            self._brand_pixmap.scaled(
                20, 20, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        )
        tb_layout.addWidget(mini_icon)

        tb_title = QLabel(f"{APP_NAME} Setup")
        tb_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #DCE2EC;")
        tb_layout.addWidget(tb_title)
        tb_layout.addStretch()

        self.min_btn = QPushButton("—")
        self.min_btn.setObjectName("TitleMinBtn")
        self.min_btn.setFixedSize(36, 28)
        self.min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.min_btn.clicked.connect(self.showMinimized)
        tb_layout.addWidget(self.min_btn)

        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("TitleCloseBtn")
        self.close_btn.setFixedSize(36, 28)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.close)
        tb_layout.addWidget(self.close_btn)

        shell_layout.addWidget(self.title_bar)

        # 2. Stacked 3-Step Flow
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_welcome_step())   # 0
        self.stack.addWidget(self._build_progress_step())  # 1
        self.stack.addWidget(self._build_complete_step())  # 2
        shell_layout.addWidget(self.stack, stretch=1)

        outer.addWidget(self.shell)

    # ------------------------------------------------------------------
    # Step 1: Hero Welcome + Collapsible Customize Options
    # ------------------------------------------------------------------

    def _build_welcome_step(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(12)

        layout.addStretch(1)

        icon_lbl = QLabel()
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setPixmap(
            self._brand_pixmap.scaled(
                76, 76, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        )
        layout.addWidget(icon_lbl)

        title_lbl = QLabel(APP_NAME)
        title_lbl.setObjectName("HeroTitle")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_lbl)

        ver_row = QHBoxLayout()
        ver_row.addStretch()
        ver_pill = QLabel(f"v{APP_VERSION}  ·  {APP_DEVELOPER}")
        ver_pill.setObjectName("VersionPill")
        ver_row.addWidget(ver_pill)
        ver_row.addStretch()
        layout.addLayout(ver_row)

        tagline = QLabel(
            "Fast startup, Windows 11 Fluent desktop UI, and local SQLite persistence."
        )
        tagline.setObjectName("SubtleText")
        tagline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(tagline)

        # Collapsible Customize Drawer
        self.customize_drawer = QFrame()
        self.customize_drawer.setObjectName("CustomizeDrawer")
        self.customize_drawer.setVisible(False)
        drawer_layout = QVBoxLayout(self.customize_drawer)
        drawer_layout.setContentsMargins(14, 12, 14, 12)
        drawer_layout.setSpacing(8)

        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        dir_lbl = QLabel("Install Folder:")
        dir_lbl.setStyleSheet("font-size: 12px; color: #9CA6B8;")
        dir_row.addWidget(dir_lbl)

        self.install_dir_input = QLineEdit(get_default_install_dir())
        self.install_dir_input.setMinimumHeight(30)
        dir_row.addWidget(self.install_dir_input, stretch=1)

        browse_btn = QPushButton("Browse")
        browse_btn.setObjectName("SecondaryBtn")
        browse_btn.setMinimumHeight(30)
        browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        browse_btn.clicked.connect(self._browse_install_dir)
        dir_row.addWidget(browse_btn)
        drawer_layout.addLayout(dir_row)

        chk_row = QHBoxLayout()
        chk_row.setSpacing(16)
        self.desktop_chk = QCheckBox("Desktop Shortcut")
        self.desktop_chk.setChecked(True)
        self.desktop_chk.setMinimumHeight(22)
        chk_row.addWidget(self.desktop_chk)

        self.startmenu_chk = QCheckBox("Start Menu Shortcut")
        self.startmenu_chk.setChecked(True)
        self.startmenu_chk.setMinimumHeight(22)
        chk_row.addWidget(self.startmenu_chk)
        chk_row.addStretch()
        drawer_layout.addLayout(chk_row)

        self.retain_db_chk = QCheckBox("Retain existing database and saved batches (Recommended)")
        self.retain_db_chk.setChecked(True)
        self.retain_db_chk.setMinimumHeight(22)
        self.retain_db_chk.setVisible(existing_database_exists())
        drawer_layout.addWidget(self.retain_db_chk)

        layout.addWidget(self.customize_drawer)

        layout.addSpacing(4)

        cta_row = QHBoxLayout()
        cta_row.addStretch()
        self.install_btn = QPushButton("Install")
        self.install_btn.setObjectName("PrimaryCTA")
        self.install_btn.setMinimumSize(220, 44)
        self.install_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.install_btn.clicked.connect(self.start_installation)
        cta_row.addWidget(self.install_btn)
        cta_row.addStretch()
        layout.addLayout(cta_row)

        link_row = QHBoxLayout()
        link_row.addStretch()
        self.customize_btn = QPushButton("Customize ▾")
        self.customize_btn.setObjectName("LinkBtn")
        self.customize_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.customize_btn.clicked.connect(self.toggle_customize)
        link_row.addWidget(self.customize_btn)
        link_row.addStretch()
        layout.addLayout(link_row)

        layout.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # Step 2: Smooth Animated Progress
    # ------------------------------------------------------------------

    def _build_progress_step(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(40, 32, 40, 32)
        layout.setSpacing(14)

        layout.addStretch(1)

        icon_lbl = QLabel()
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setPixmap(
            self._brand_pixmap.scaled(
                56, 56, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        )
        layout.addWidget(icon_lbl)

        installing_lbl = QLabel(f"Installing {APP_NAME}")
        installing_lbl.setObjectName("HeroTitle")
        installing_lbl.setStyleSheet("font-size: 18px;")
        installing_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(installing_lbl)

        status_row = QHBoxLayout()
        self.progress_status_lbl = QLabel("Extracting files...")
        self.progress_status_lbl.setObjectName("SubtleText")
        status_row.addWidget(self.progress_status_lbl)
        status_row.addStretch()
        self.progress_pct_lbl = QLabel("0%")
        self.progress_pct_lbl.setObjectName("PercentReadout")
        status_row.addWidget(self.progress_pct_lbl)
        layout.addLayout(status_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("InstallProgressBar")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(10)
        layout.addWidget(self.progress_bar)

        self._bar_anim = QPropertyAnimation(self.progress_bar, b"value", self)
        self._bar_anim.setDuration(220)
        self._bar_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        hint_lbl = QLabel("Please keep this window open while setup completes.")
        hint_lbl.setStyleSheet("font-size: 11px; color: #697386;")
        hint_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint_lbl)

        layout.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # Step 3: Completion Checkmark + Launch CTA
    # ------------------------------------------------------------------

    def _build_complete_step(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(36, 28, 36, 28)
        layout.setSpacing(14)

        layout.addStretch(1)

        chk_row = QHBoxLayout()
        chk_row.addStretch()
        self.checkmark_widget = AnimatedCheckmarkWidget(size=72, parent=page)
        chk_row.addWidget(self.checkmark_widget)
        chk_row.addStretch()
        layout.addLayout(chk_row)

        done_lbl = QLabel("Installation Complete")
        done_lbl.setObjectName("HeroTitle")
        done_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(done_lbl)

        self.complete_path_lbl = QLabel("")
        self.complete_path_lbl.setObjectName("SubtleText")
        self.complete_path_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.complete_path_lbl.setWordWrap(True)
        layout.addWidget(self.complete_path_lbl)

        layout.addSpacing(6)

        cta_row = QHBoxLayout()
        cta_row.addStretch()
        self.launch_btn = QPushButton("Launch App")
        self.launch_btn.setObjectName("PrimaryCTA")
        self.launch_btn.setMinimumSize(220, 44)
        self.launch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.launch_btn.clicked.connect(self.launch_installed_app)
        cta_row.addWidget(self.launch_btn)
        cta_row.addStretch()
        layout.addLayout(cta_row)

        close_row = QHBoxLayout()
        close_row.addStretch()
        finish_close_btn = QPushButton("Close Setup")
        finish_close_btn.setObjectName("LinkBtn")
        finish_close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        finish_close_btn.clicked.connect(self.close)
        close_row.addWidget(finish_close_btn)
        close_row.addStretch()
        layout.addLayout(close_row)

        layout.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # Interactions & Worker Wiring
    # ------------------------------------------------------------------

    def toggle_customize(self) -> None:
        self._customize_open = not self._customize_open
        self.customize_drawer.setVisible(self._customize_open)
        self.customize_btn.setText("Hide Options ▴" if self._customize_open else "Customize ▾")
        target_h = self.EXPANDED_HEIGHT if self._customize_open else self.COLLAPSED_HEIGHT
        self.setFixedSize(616, target_h)

    def _browse_install_dir(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Choose Installation Directory",
            self.install_dir_input.text().strip() or get_default_install_dir(),
        )
        if selected:
            if os.path.basename(selected.rstrip("\\/")) != "AlphaNumericPatternSeries":
                selected = os.path.join(selected, "AlphaNumericPatternSeries")
            self.install_dir_input.setText(selected)

    def start_installation(self) -> None:
        target_dir = self.install_dir_input.text().strip() or get_default_install_dir()
        self.setFixedSize(616, self.COLLAPSED_HEIGHT)
        self.stack.setCurrentIndex(1)
        self.close_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_pct_lbl.setText("0%")
        self.progress_status_lbl.setText("Preparing installation...")

        self.worker = InstallerBackendWorker(
            install_dir=target_dir,
            create_desktop=self.desktop_chk.isChecked(),
            create_startmenu=self.startmenu_chk.isChecked(),
            retain_db=self.retain_db_chk.isChecked(),
            payload_path=self.payload_path,
            parent=self,
        )
        self.worker.progress_changed.connect(self._on_install_progress)
        self.worker.succeeded.connect(self._on_install_succeeded)
        self.worker.failed.connect(self._on_install_failed)
        self.worker.start()

    def _on_install_progress(self, pct: int, message: str) -> None:
        self.progress_status_lbl.setText(message)
        self.progress_pct_lbl.setText(f"{pct}%")
        self._bar_anim.stop()
        self._bar_anim.setStartValue(self.progress_bar.value())
        self._bar_anim.setEndValue(pct)
        self._bar_anim.start()

    def _on_install_succeeded(self, exe_path: str) -> None:
        self.installed_exe_path = exe_path
        self.close_btn.setEnabled(True)
        self.complete_path_lbl.setText(f"Installed to {os.path.dirname(exe_path)}")
        self.stack.setCurrentIndex(2)
        self.checkmark_widget.start_animation()

    def _on_install_failed(self, err_msg: str) -> None:
        self.close_btn.setEnabled(True)
        self.stack.setCurrentIndex(0)
        QMessageBox.critical(self, "Installation Failed", err_msg)

    def launch_installed_app(self) -> None:
        if os.path.isfile(self.installed_exe_path):
            creationflags = subprocess.DETACHED_PROCESS if sys.platform == "win32" else 0
            subprocess.Popen(
                [self.installed_exe_path],
                cwd=os.path.dirname(self.installed_exe_path),
                creationflags=creationflags,
            )
            self.close()
        else:
            QMessageBox.warning(
                self,
                "Executable Not Found",
                f"Could not locate application binary:\n{self.installed_exe_path}",
            )

    # ------------------------------------------------------------------
    # Frameless Window Dragging
    # ------------------------------------------------------------------

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 46:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(f"{APP_NAME} Setup")
    ico_path = resolve_installer_resource(os.path.join("assets", "app_icon.ico"))
    if os.path.isfile(ico_path):
        app.setWindowIcon(QIcon(ico_path))
    win = InstallerWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
