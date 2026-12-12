"""
Notes / Notepad Window for AlphaNumeric Pattern Series Generator.

A medium/small standalone notepad window where the user can enter and edit notes,
documentation, or reminders, with:
- Save to permanent SQLite database option.
- Persistent save & auto-load across application restarts.
- Auto-save on window close to guarantee zero data loss.
- Character and word count live statistics.
- Export to plain text file (.txt).
- Windows 11 Fluent design matching the active theme.
"""

import os
from datetime import datetime
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from database.database_manager import DatabaseManager
from ui.styles import apply_windows_titlebar_theme, detect_active_theme_mode


class NotesWindow(QDialog):
    """
    Dedicated notepad window with database persistence.
    """

    notes_saved = Signal(str)

    def __init__(self, db_manager: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self._initial_text = ""
        self._is_modified = False

        self.setWindowTitle("Notes — AlphaNumeric Pattern Series Generator")
        self.resize(560, 460)
        self.setMinimumSize(420, 320)
        # Window flag to allow floating alongside main window
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )

        self._init_ui()
        self._load_saved_notes()

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_titlebar_theme(self, detect_active_theme_mode(self))

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        # 1. Header Card
        header_card = QFrame()
        header_card.setObjectName("CardFrame")
        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(14, 10, 14, 10)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_lbl = QLabel("Workspace Notepad")
        title_lbl.setObjectName("HeaderTitle")
        sub_lbl = QLabel("Permanent notes, formulas & documentation saved to database.")
        sub_lbl.setObjectName("HeaderSubtitle")
        title_col.addWidget(title_lbl)
        title_col.addWidget(sub_lbl)
        header_layout.addLayout(title_col)

        header_layout.addStretch()

        self.status_badge = QLabel("Saved")
        self.status_badge.setObjectName("BadgeLabel")
        header_layout.addWidget(self.status_badge)

        main_layout.addWidget(header_card)

        # 2. Notepad Text Editor
        self.editor = QPlainTextEdit()
        self.editor.setObjectName("NotesEditor")
        self.editor.setPlaceholderText(
            "Type your project notes, formulas, instructions, or documentation here...\n\n"
            "• Click 'Save to Database' to save anytime.\n"
            "• Notes are also auto-saved to permanent storage when closing."
        )
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        editor_font = QFont("Segoe UI", 11)
        self.editor.setFont(editor_font)
        self.editor.textChanged.connect(self._on_text_changed)
        main_layout.addWidget(self.editor, stretch=1)

        # 3. Stats & Info Bar
        info_row = QHBoxLayout()
        info_row.setSpacing(12)

        self.stats_lbl = QLabel("0 characters | 0 words")
        self.stats_lbl.setObjectName("HeaderSubtitle")
        info_row.addWidget(self.stats_lbl)

        info_row.addStretch()

        self.last_saved_lbl = QLabel("Not saved yet")
        self.last_saved_lbl.setObjectName("HeaderSubtitle")
        info_row.addWidget(self.last_saved_lbl)

        main_layout.addLayout(info_row)

        # 4. Action Buttons Toolbar
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)

        self.save_btn = QPushButton("Save to Database")
        self.save_btn.setObjectName("SuccessButton")
        self.save_btn.setMinimumHeight(36)
        self.save_btn.setToolTip("Save current notes permanently to the SQLite database")
        self.save_btn.clicked.connect(self.save_notes_to_database)
        btn_layout.addWidget(self.save_btn)

        self.export_btn = QPushButton("Export TXT")
        self.export_btn.setMinimumHeight(36)
        self.export_btn.setToolTip("Export notes to a plain text file")
        self.export_btn.clicked.connect(self.export_notes_txt)
        btn_layout.addWidget(self.export_btn)

        self.clear_btn = QPushButton("Clear Notes")
        self.clear_btn.setMinimumHeight(36)
        self.clear_btn.setToolTip("Clear the notepad text")
        self.clear_btn.clicked.connect(self.clear_notes)
        btn_layout.addWidget(self.clear_btn)

        btn_layout.addStretch()

        close_btn = QPushButton("Close")
        close_btn.setMinimumHeight(36)
        close_btn.clicked.connect(self.close)
        btn_layout.addWidget(close_btn)

        main_layout.addLayout(btn_layout)

    def _load_saved_notes(self):
        """
        Load notes from the SQLite database.
        """
        try:
            saved_content = self.db_manager.get_notes()
            last_saved = self.db_manager.get_notes_updated_at()

            self.editor.blockSignals(True)
            self.editor.setPlainText(saved_content)
            self.editor.blockSignals(False)

            self._initial_text = saved_content
            self._is_modified = False

            self._update_stats()
            if last_saved:
                self.last_saved_lbl.setText(f"Last saved: {last_saved}")
                self.status_badge.setText("Saved to DB")
            else:
                self.last_saved_lbl.setText("No saved notes yet")
                self.status_badge.setText("Ready")
        except Exception as exc:
            self.last_saved_lbl.setText(f"Load error: {exc}")

    def _on_text_changed(self):
        """
        Track modification and update live stats.
        """
        current_text = self.editor.toPlainText()
        self._is_modified = (current_text != self._initial_text)

        if self._is_modified:
            self.status_badge.setText("Unsaved changes")
        else:
            self.status_badge.setText("Saved to DB")

        self._update_stats()

    def _update_stats(self):
        """
        Update character and word counts.
        """
        text = self.editor.toPlainText()
        char_count = len(text)
        word_count = len(text.split()) if text.strip() else 0
        self.stats_lbl.setText(f"{char_count:,} characters | {word_count:,} words")

    def save_notes_to_database(self, show_dialog: bool = True) -> bool:
        """
        Permanently save notes to SQLite database.
        """
        content = self.editor.toPlainText()
        try:
            updated_at = self.db_manager.save_notes(content)
            self._initial_text = content
            self._is_modified = False

            self.status_badge.setText("Saved to DB")
            self.last_saved_lbl.setText(f"Last saved: {updated_at}")
            self.notes_saved.emit(content)

            if show_dialog:
                QMessageBox.information(
                    self,
                    "Notes Saved",
                    f"Your notes have been permanently saved to the database.\n\n"
                    f"Timestamp: {updated_at}\n"
                    f"Length: {len(content):,} characters",
                )
            return True
        except Exception as exc:
            if show_dialog:
                QMessageBox.critical(
                    self, "Save Failed", f"Could not save notes to database:\n{exc}"
                )
            return False

    def export_notes_txt(self):
        """
        Export notes to a user-specified text file.
        """
        content = self.editor.toPlainText()
        if not content.strip():
            QMessageBox.information(
                self, "Empty Notes", "There are no notes to export."
            )
            return

        default_name = f"series_notes_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Notes as TXT",
            default_name,
            "Text Files (*.txt);;All Files (*.*)",
        )
        if not file_path:
            return

        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)
            QMessageBox.information(
                self, "Export Complete", f"Notes successfully exported to:\n{file_path}"
            )
        except Exception as exc:
            QMessageBox.critical(
                self, "Export Failed", f"Could not export notes:\n{exc}"
            )

    def clear_notes(self):
        """
        Clear notes editor with confirmation.
        """
        if not self.editor.toPlainText().strip():
            return

        confirm = QMessageBox.question(
            self,
            "Clear Notes",
            "Are you sure you want to clear all notes?\n\n"
            "This will clear the current text. You can save the empty state to the database or cancel.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self.editor.clear()
            self._on_text_changed()

    def closeEvent(self, event):
        """
        Auto-save on close if modified to prevent any data loss.
        """
        if self._is_modified:
            self.save_notes_to_database(show_dialog=False)
        event.accept()
