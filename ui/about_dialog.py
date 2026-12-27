"""
About & Complete Documentation Dialogs for AlphaNumeric Pattern Series Generator.

Displays:
- Application details, version, and Developer credit ("Chotu TPP")
- Concise How-to-Use quickstart summary
- Clickable documentation link launching the full offline User Guide
"""

import os
import subprocess
import sys
from typing import Any, Dict, Optional
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)


from core.version import (
    APP_DEVELOPER,
    APP_NAME,
    APP_VERSION,
    GITHUB_URL,
    RELEASES_API_URL,
    get_platform_arch_label,
)
from ui.styles import apply_windows_titlebar_theme, detect_active_theme_mode, get_palette
from ui.workers import ReleaseCheckWorker, ReleaseDownloadWorker


def resolve_asset_file(filename: str) -> str:
    """
    Resolve absolute path to an asset file in both PyInstaller bundles and dev mode.
    """
    if hasattr(sys, "_MEIPASS"):
        base_path = sys._MEIPASS
    else:
        base_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, "assets", filename)


class DocumentationDialog(QDialog):
    """
    In-app Complete User Guide viewer displaying the detailed HTML documentation offline.
    Also includes a button to launch the guide in the user's default web browser.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Complete Documentation — {APP_NAME}")
        self.resize(920, 700)
        self.setMinimumSize(700, 500)
        self.doc_path = resolve_asset_file("documentation.html")
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        theme_mode = detect_active_theme_mode(self)
        palette = get_palette(theme_mode)

        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        self.browser.setStyleSheet(
            f"QTextBrowser {{ background-color: {palette['bg_surface']}; "
            f"color: {palette['text_primary']}; "
            f"border: 1px solid {palette['border_subtle']}; "
            "border-radius: 8px; padding: 12px; }"
        )

        if os.path.isfile(self.doc_path):
            with open(self.doc_path, "r", encoding="utf-8") as f:
                html = f.read()
            if palette["mode"] == "dark":
                dark_override = (
                    "<style>"
                    f"body {{ background: {palette['bg_canvas']} !important; color: {palette['text_primary']} !important; }}"
                    f".container {{ background: {palette['bg_surface']} !important; border-color: {palette['border_subtle']} !important; color: {palette['text_primary']} !important; }}"
                    f"h1 {{ color: {palette['text_primary']} !important; border-color: {palette['accent_solid']} !important; }}"
                    f"h2 {{ color: {palette['accent_primary']} !important; border-color: {palette['border_subtle']} !important; }}"
                    f"h3, p, li, td {{ color: {palette['text_primary']} !important; }}"
                    f"th {{ background: {palette['bg_surface_elevated']} !important; color: {palette['text_primary']} !important; border-color: {palette['border_subtle']} !important; }}"
                    f"td {{ border-color: {palette['border_subtle']} !important; }}"
                    f"code {{ background: {palette['bg_surface_elevated']} !important; color: {palette['accent_primary']} !important; }}"
                    f".meta {{ background: {palette['accent_tint']} !important; border-color: {palette['accent_primary']} !important; }}"
                    f".tip {{ background: #132A21 !important; border-color: {palette['status_success']} !important; }}"
                    f".warn {{ background: #2B2210 !important; border-color: {palette['status_warning']} !important; }}"
                    f"a {{ color: {palette['accent_primary']} !important; }}"
                    "</style>"
                )
                html = html.replace("</head>", f"{dark_override}</head>")
            self.browser.setHtml(html)
        else:
            self.browser.setPlainText(
                f"{APP_NAME} (v{APP_VERSION}) by {APP_DEVELOPER}\n\nDocumentation file not found at:\n{self.doc_path}"
            )

        layout.addWidget(self.browser, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.open_browser_btn = QPushButton("Open in Default Browser")
        self.open_browser_btn.clicked.connect(self._open_in_browser)
        btn_row.addWidget(self.open_browser_btn)

        btn_row.addStretch()

        close_btn = QPushButton("Close")
        close_btn.setObjectName("PrimaryButton")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)

        layout.addLayout(btn_row)

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_titlebar_theme(self, detect_active_theme_mode(self))

    def _open_in_browser(self):
        if os.path.isfile(self.doc_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.doc_path))
        else:
            QMessageBox.warning(
                self, "Documentation Missing", f"Documentation file not found:\n{self.doc_path}"
            )


def _launch_installer_file(file_path: str) -> None:
    """Launch a downloaded platform installer cleanly and safely."""
    if not file_path or not os.path.isfile(file_path):
        raise FileNotFoundError(f"Installer file not found: {file_path}")
    if sys.platform.startswith("win"):
        os.startfile(file_path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", file_path])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(file_path))


class ReleaseUpdateWidget(QFrame):
    """
    Reusable Check-for-Updates + One-Click Download & Install card used inside
    both AboutDialog and MainWindow's About & Docs page.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("CardFrame")
        self.check_worker: Optional[ReleaseCheckWorker] = None
        self.download_worker: Optional[ReleaseDownloadWorker] = None
        self._latest_info: Optional[Dict[str, Any]] = None
        self._downloaded_path: Optional[str] = None
        self._installer_launcher = _launch_installer_file

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        hdr = QLabel("SOFTWARE UPDATES")
        hdr.setObjectName("SectionHeader")
        layout.addWidget(hdr)

        row = QHBoxLayout()
        row.setSpacing(8)

        self.check_btn = QPushButton("Check for Updates")
        self.check_btn.setMinimumHeight(34)
        self.check_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.check_btn.clicked.connect(self.check_for_updates)
        row.addWidget(self.check_btn)

        self.install_btn = QPushButton("Download && Install Update")
        self.install_btn.setObjectName("SuccessButton")
        self.install_btn.setMinimumHeight(34)
        self.install_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.install_btn.setVisible(False)
        self.install_btn.clicked.connect(self.download_and_install)
        row.addWidget(self.install_btn)

        row.addStretch()
        layout.addLayout(row)

        self.status_lbl = QLabel(f"Installed version: v{APP_VERSION} (Click 'Check for Updates' to check GitHub Releases)")
        self.status_lbl.setObjectName("HeaderSubtitle")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setOpenExternalLinks(True)
        layout.addWidget(self.status_lbl)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

    def check_for_updates(self) -> None:
        if self.check_worker and self.check_worker.isRunning():
            return
        self.check_btn.setEnabled(False)
        self.install_btn.setVisible(False)
        self.status_lbl.setText("Checking GitHub Releases for latest version...")
        self.check_worker = ReleaseCheckWorker(APP_VERSION, RELEASES_API_URL, parent=self)
        self.check_worker.finished.connect(self._on_check_finished)
        self.check_worker.error.connect(self._on_check_error)
        self.check_worker.start()

    def _on_check_finished(self, info: Dict[str, Any]) -> None:
        self.check_btn.setEnabled(True)
        self._latest_info = info
        latest = info.get("latest_tag") or f"v{APP_VERSION}"
        html_url = info.get("html_url", "")
        inst_url = info.get("installer_url", "")
        inst_name = info.get("installer_name", "installer")
        inst_size = int(info.get("installer_size", 0) or 0)

        if info.get("update_available"):
            size_txt = f" ({inst_size / (1024 * 1024):.1f} MB)" if inst_size > 0 else ""
            link_part = f' — <a href="{html_url}">Release Notes</a>' if html_url else ""
            if inst_url:
                self.status_lbl.setText(
                    f"<b>New update available: {latest}</b> (Installed: v{APP_VERSION}) · Asset: <code>{inst_name}</code>{size_txt}{link_part}"
                )
                self.install_btn.setText(f"Download && Install {latest}")
                self.install_btn.setVisible(True)
            else:
                self.status_lbl.setText(
                    f"<b>New update available: {latest}</b> (Installed: v{APP_VERSION}){link_part}"
                )
        else:
            self.status_lbl.setText(f"You are running the latest version (v{APP_VERSION}).")
            self.install_btn.setVisible(False)

    def _on_check_error(self, err_msg: str) -> None:
        self.check_btn.setEnabled(True)
        self.status_lbl.setText(
            f"Update check unavailable (offline or network unreachable): {err_msg}"
        )

    def download_and_install(self) -> None:
        if not self._latest_info or not self._latest_info.get("installer_url"):
            url = (self._latest_info or {}).get("html_url") or GITHUB_URL
            QDesktopServices.openUrl(QUrl(url))
            return
        if self.download_worker and self.download_worker.isRunning():
            return

        url = self._latest_info["installer_url"]
        fname = self._latest_info.get("installer_name") or "AlphaNumericPatternSeries_Setup.exe"
        self.check_btn.setEnabled(False)
        self.install_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.status_lbl.setText(f"Downloading {fname}...")

        self.download_worker = ReleaseDownloadWorker(url, fname, parent=self)
        self.download_worker.progress.connect(self._on_download_progress)
        self.download_worker.finished.connect(self._on_download_finished)
        self.download_worker.error.connect(self._on_download_error)
        self.download_worker.start()

    def _on_download_progress(self, downloaded: int, total: int) -> None:
        if total > 0:
            pct = min(100, int((downloaded * 100) // total))
            self.progress_bar.setValue(pct)
            self.status_lbl.setText(
                f"Downloading update... {downloaded / (1024 * 1024):.1f} / {total / (1024 * 1024):.1f} MB ({pct}%)"
            )
        else:
            self.progress_bar.setRange(0, 0)
            self.status_lbl.setText(f"Downloading update... {downloaded / (1024 * 1024):.1f} MB")

    def _on_download_finished(self, local_path: str) -> None:
        self._downloaded_path = local_path
        self.check_btn.setEnabled(True)
        self.install_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.status_lbl.setText(f"Downloaded ready to install: <code>{os.path.basename(local_path)}</code>")

        confirm = QMessageBox.question(
            self,
            "Install Update Now?",
            f"The updated installer has been downloaded to:\n{local_path}\n\n"
            "Do you want to launch the installer now? (The running app will close cleanly so setup can upgrade files.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if confirm == QMessageBox.StandardButton.Yes:
            try:
                self._installer_launcher(local_path)
                from PySide6.QtWidgets import QApplication

                app = QApplication.instance()
                if app is not None:
                    app.quit()
            except Exception as exc:
                QMessageBox.critical(
                    self, "Installer Launch Failed", f"Could not start installer:\n{exc}"
                )

    def _on_download_error(self, err_msg: str) -> None:
        self.check_btn.setEnabled(True)
        self.install_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.status_lbl.setText(f"Download failed: {err_msg}")
        QMessageBox.critical(self, "Update Download Failed", f"Could not download installer:\n{err_msg}")

    def stop_workers(self) -> None:
        if self.check_worker and self.check_worker.isRunning():
            self.check_worker.wait(1000)
        if self.download_worker and self.download_worker.isRunning():
            self.download_worker.cancel()
            self.download_worker.wait(1500)


class AboutDialog(QDialog):
    """
    About dialog presenting App Details, Developer ("Chotu TPP"),
    Brief How-to-Use overview, and a clickable link to Complete Documentation.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.doc_dialog: DocumentationDialog | None = None
        self.setWindowTitle(f"About — {APP_NAME}")
        self.doc_dialog = None
        self.resize(670, 660)
        self.setMinimumWidth(580)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        # 1. App Header Card with Icon + Title + Developer
        header_card = QFrame()
        header_card.setObjectName("CardFrame")
        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(16, 14, 16, 14)
        header_layout.setSpacing(16)

        icon_label = QLabel()
        icon_label.setFixedSize(64, 64)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        png_path = resolve_asset_file("app_icon.png")
        if os.path.isfile(png_path):
            pix = QPixmap(png_path).scaled(
                64,
                64,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            icon_label.setPixmap(pix)
        header_layout.addWidget(icon_label)

        title_col = QVBoxLayout()
        title_col.setSpacing(4)
        title_lbl = QLabel(APP_NAME)
        title_lbl.setObjectName("HeaderTitle")
        meta_lbl = QLabel(
            f"<b>Version:</b> {APP_VERSION} &nbsp;|&nbsp; <b>Runtime:</b> {get_platform_arch_label()} &nbsp;|&nbsp; <b>Developer:</b> {APP_DEVELOPER}"
        )
        desc_lbl = QLabel(
            "High-performance Windows desktop tool for alphanumeric sequence generation, "
            "Knuth-arrow formatting, and chunked SQLite management."
        )
        desc_lbl.setObjectName("HeaderSubtitle")
        desc_lbl.setWordWrap(True)

        title_col.addWidget(title_lbl)
        title_col.addWidget(meta_lbl)
        title_col.addWidget(desc_lbl)
        header_layout.addLayout(title_col, stretch=1)

        layout.addWidget(header_card)

        # 2. Technical / App Details Card
        details_card = QFrame()
        details_card.setObjectName("CardFrame")
        details_layout = QVBoxLayout(details_card)
        details_layout.setContentsMargins(16, 12, 16, 12)
        details_layout.setSpacing(6)

        details_hdr = QLabel("APPLICATION DETAILS")
        details_hdr.setObjectName("SectionHeader")
        details_layout.addWidget(details_hdr)

        accent = get_palette(detect_active_theme_mode(self))["accent_primary"]
        details_body = QLabel(
            f"• <b>Developer:</b> {APP_DEVELOPER}<br>"
            "• <b>Capacity:</b> <b>Unlimited</b> entries per batch (Billions, Trillions, Quadrillions+) with O(1) virtual storage<br>"
            "• <b>Engine:</b> Multi-core parallel processing + PySide6 Fluent UI + SQLite3 WAL<br>"
            "• <b>Database Scaling:</b> Mantra deduplication, paginated viewer, and automatic multi-file DB chunking<br>"
            "• <b>Platforms &amp; Mode:</b> Windows (x64 &amp; ARM64), Ubuntu Linux &amp; macOS — 100% Offline standalone application<br>"
            f'• <b>GitHub Repository:</b> <a href="{GITHUB_URL}" '
            f'style="color: {accent};">github.com/tom123451989/AlphaNumericPatternSeries</a>'
        )
        details_body.setOpenExternalLinks(True)
        details_body.setWordWrap(True)
        details_layout.addWidget(details_body)
        layout.addWidget(details_card)

        # 3. Brief How-to-Use Guide Card
        guide_card = QFrame()
        guide_card.setObjectName("CardFrame")
        guide_layout = QVBoxLayout(guide_card)
        guide_layout.setContentsMargins(16, 12, 16, 12)
        guide_layout.setSpacing(6)

        guide_hdr = QLabel("BRIEF ON HOW TO USE")
        guide_hdr.setObjectName("SectionHeader")
        guide_layout.addWidget(guide_hdr)

        guide_body = QLabel(
            "<b>1. Enter Starting Value &amp; Count:</b> Type a starting code ending in letters (e.g. <code>A1JAVRIP</code>) and pick any count (e.g. <code>1000</code>, <code>1T</code>, <code>100T</code>, <code>1Q</code>).<br>"
            "<b>2. Generate Series:</b> Click <b>Generate Series</b> (or select cores with <b>CPU Cores</b>) to view the latest 50 rows descending.<br>"
            "<b>3. Save &amp; Chain:</b> Click <b>Save Generated Entries to Database</b>, use <b>Use Latest Sequence as Start</b>, or run <b>▶ Auto</b> to loop.<br>"
            "<b>4. Manage &amp; Split Database:</b> Use the <b>Database</b> rail page or <b>View Saved Database</b> to inspect trillion-entry+ batches, export TXT/CSV/JSONL, or configure chunks.<br>"
            "<b>5. Notes &amp; Export:</b> Record project notes anytime in <b>Notes</b> or export full sequences via TXT/CSV/JSONL."
        )
        guide_body.setWordWrap(True)
        guide_layout.addWidget(guide_body)
        layout.addWidget(guide_card)

        # 4. Complete Documentation Clickable Link Card
        doc_card = QFrame()
        doc_card.setObjectName("PreviewCard")
        doc_layout = QHBoxLayout(doc_card)
        doc_layout.setContentsMargins(16, 12, 16, 12)

        self.doc_link_lbl = QLabel(
            f'📖 <a href="#open-docs" style="color: {accent}; font-weight: 600; text-decoration: underline;">'
            'Click here to open Complete App Detailed Documentation &amp; New User Guide</a>'
        )
        self.doc_link_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.doc_link_lbl.linkActivated.connect(self.open_documentation)
        doc_layout.addWidget(self.doc_link_lbl)
        doc_layout.addStretch()

        layout.addWidget(doc_card)

        # 5. Check for Updates & Installer Download Card
        self.update_widget = ReleaseUpdateWidget(parent=self)
        layout.addWidget(self.update_widget)

        # Bottom Close Button
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton("Close")
        close_btn.setObjectName("PrimaryButton")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_titlebar_theme(self, detect_active_theme_mode(self))

    def closeEvent(self, event):
        if hasattr(self, "update_widget"):
            self.update_widget.stop_workers()
        super().closeEvent(event)

    def open_documentation(self, _link: str = ""):
        """
        Open the complete detailed documentation viewer dialog.
        """
        self.doc_dialog = DocumentationDialog(parent=self)
        self.doc_dialog.exec()
