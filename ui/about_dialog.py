"""
About & Complete Documentation Dialogs for AlphaNumeric Pattern Series Generator.

Displays:
- Application details, version, and Developer credit ("Chotu TPP")
- Concise How-to-Use quickstart summary
- Clickable documentation link launching the full offline User Guide
"""

import os
import sys
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)


APP_NAME = "AlphaNumeric Pattern Series Generator"
APP_VERSION = "1.0.0"
APP_DEVELOPER = "Chotu TPP"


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

        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        self.browser.setStyleSheet(
            "QTextBrowser { background-color: #ffffff; color: #1e293b; border: 1px solid #d1d5db; border-radius: 8px; padding: 10px; }"
        )

        if os.path.isfile(self.doc_path):
            with open(self.doc_path, "r", encoding="utf-8") as f:
                self.browser.setHtml(f.read())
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

    def _open_in_browser(self):
        if os.path.isfile(self.doc_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.doc_path))
        else:
            QMessageBox.warning(
                self, "Documentation Missing", f"Documentation file not found:\n{self.doc_path}"
            )


class AboutDialog(QDialog):
    """
    About dialog presenting App Details, Developer ("Chotu TPP"),
    Brief How-to-Use overview, and a clickable link to Complete Documentation.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.doc_dialog: DocumentationDialog | None = None
        self.setWindowTitle(f"About — {APP_NAME}")
        self.resize(650, 560)
        self.setMinimumWidth(560)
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
        meta_lbl = QLabel(f"<b>Version:</b> {APP_VERSION} &nbsp;|&nbsp; <b>Developer:</b> {APP_DEVELOPER}")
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

        details_body = QLabel(
            f"• <b>Developer:</b> {APP_DEVELOPER}<br>"
            "• <b>Capacity:</b> Up to <b>1,000,000,000</b> (1 Billion) entries per batch with O(1) virtual storage<br>"
            "• <b>Engine:</b> Multi-core parallel processing + PySide6 Fluent UI + SQLite3 WAL<br>"
            "• <b>Database Scaling:</b> Mantra deduplication, paginated viewer, and automatic multi-file DB chunking<br>"
            "• <b>Platforms &amp; Mode:</b> Windows, Ubuntu Linux &amp; macOS — 100% Offline standalone application<br>"
            '• <b>GitHub Repository:</b> <a href="https://github.com/tom123451989/AlphaNumericPatternSeries" '
            'style="color: #0078d4;">github.com/tom123451989/AlphaNumericPatternSeries</a>'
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
            "<b>1. Enter Starting Value &amp; Count:</b> Type a starting code ending in letters (e.g. <code>A1JAVRIP</code>) and pick 1–1,000,000,000 entries.<br>"
            "<b>2. Generate Series:</b> Click <b>Generate Series</b> (or select cores with <b>⚡ CPU Cores</b>) to view the latest 50 rows descending.<br>"
            "<b>3. Save &amp; Chain:</b> Click <b>Save Generated Entries to Database</b>, use <b>Use Latest Sequence as Start</b>, or run <b>▶ Auto</b> to loop continuously.<br>"
            "<b>4. Manage &amp; Split Database:</b> Open <b>View Saved Database</b> to inspect billion-entry batches, export TXT/CSV, backup/import, or split large DBs via <b>Split DB / Chunks...</b>.<br>"
            "<b>5. Notes &amp; Export:</b> Record project notes anytime in <b>Notes</b> or export full sequences via TXT/CSV."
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
            '📖 <a href="#open-docs" style="color: #0078d4; font-weight: 600; text-decoration: underline;">'
            'Click here to open Complete App Detailed Documentation &amp; New User Guide</a>'
        )
        self.doc_link_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.doc_link_lbl.linkActivated.connect(self.open_documentation)
        doc_layout.addWidget(self.doc_link_lbl)
        doc_layout.addStretch()

        layout.addWidget(doc_card)

        # Bottom Close Button
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton("Close")
        close_btn.setObjectName("PrimaryButton")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def open_documentation(self, _link: str = ""):
        """
        Open the complete detailed documentation viewer dialog.
        """
        self.doc_dialog = DocumentationDialog(parent=self)
        self.doc_dialog.exec()
