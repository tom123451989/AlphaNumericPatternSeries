"""
Table Models for AlphaNumeric Pattern Series Generator.

Implements high-performance virtual table models using PySide6's QAbstractTableModel.
Supports instant scrolling, zero-freeze rendering for up to 10,000,000 items,
latest 50 entries display in descending order (latest at top),
copy-to-clipboard formatting, and batch inspection.
"""

from typing import Any, Dict, Generator, List, Optional, Tuple
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRect, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QStyledItemDelegate, QStyleOptionViewItem
from core.expression_formatter import format_expression
from core.sequence_generator import format_scale_label, format_scientific
from ui.styles import DEFAULT_ACCENT, get_palette


def _format_vertical_row_num(num: int) -> str:
    """Keep row gutter compact for astronomical indices (e.g. 1.0e+121) while preserving uniqueness."""
    if num < 10**15:
        return str(num)
    s = str(num)
    return f"{format_scientific(num)} (…{s[-4:]})"


class SequenceCellDelegate(QStyledItemDelegate):
    """
    Renders Sequence code cells (col 0) in monospace with a crisp Windows 11 pill frame
    and preserves full contrast during hover/selection.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._palette = get_palette("dark", DEFAULT_ACCENT)
        self._mono_font = QFont("Cascadia Mono", 10)
        self._mono_font.setStyleHint(QFont.StyleHint.Monospace)
        self._mono_font.setBold(True)

    def apply_theme(self, theme_mode: str, accent_key: str = DEFAULT_ACCENT) -> None:
        self._palette = get_palette(theme_mode, accent_key)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        if index.column() != 0:
            super().paint(painter, option, index)
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        from PySide6.QtWidgets import QStyle
        is_selected = bool(option.state & QStyle.StateFlag.State_Selected)
        if is_selected:
            painter.fillRect(option.rect, QColor(self._palette["table_select_bg"]))

        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        fm = QFontMetrics(self._mono_font)
        max_pill_w = max(40, option.rect.width() - 12)
        desired_w = fm.horizontalAdvance(text) + 22
        pill_w = min(max_pill_w, max(44, desired_w))
        pill_rect = QRect(
            option.rect.x() + 6,
            option.rect.y() + 4,
            pill_w,
            max(18, option.rect.height() - 8),
        )
        pill_bg = (
            QColor(self._palette["accent_solid"])
            if is_selected
            else QColor(self._palette["bg_surface_elevated"])
        )
        pill_border = (
            QColor(self._palette["accent_primary"])
            if is_selected
            else QColor(self._palette["border_subtle"])
        )
        painter.setBrush(pill_bg)
        painter.setPen(QPen(pill_border, 1))
        painter.drawRoundedRect(pill_rect, 6, 6)

        painter.setFont(self._mono_font)
        painter.setPen(
            QColor("#FFFFFF") if is_selected else QColor(self._palette["accent_primary"])
        )
        elided = fm.elidedText(text, Qt.TextElideMode.ElideMiddle, max(16, pill_w - 12))
        painter.drawText(
            pill_rect,
            Qt.AlignmentFlag.AlignCenter,
            elided,
        )
        painter.restore()


class SpreadsheetTableModel(QAbstractTableModel):
    """
    Virtual spreadsheet table model for the main sequence generator.
    Displays only the latest 50 entries in DESCENDING order so the user
    sees the latest entry at the top, followed downwards by earlier ones.
    
    Columns:
    0: Sequence (NEXT sequence value)
    1: Formatted Expression (Expression generated using PREVIOUS sequence value)
    """

    HEADERS = ["Sequence", "Formatted Expression"]
    MAX_DISPLAY_ROWS = 50

    def __init__(self, parent=None):
        super().__init__(parent)
        self.codes: List[str] = []
        self._total_entries: int = 0
        self._display_count: int = 0
        self._template: Optional[str] = None
        self._mantra: str = ""
        self._stride: int = 1
        self._mode: str = "alpha_bijective"
        self._filter_query: str = ""
        self._filtered_indices: Optional[List[int]] = None
        self._source_start_code: Optional[str] = None

    def set_template(self, template: Optional[str]) -> None:
        self.beginResetModel()
        self._template = template or None
        self.endResetModel()

    def set_format_context(
        self,
        template: Optional[str] = None,
        mantra: str = "",
        stride: int = 1,
        mode: str = "alpha_bijective",
    ) -> None:
        self.beginResetModel()
        self._template = template or None
        self._mantra = mantra or ""
        self._stride = max(1, int(stride or 1))
        self._mode = mode or "alpha_bijective"
        self._recompute_filter()
        self.endResetModel()

    def get_template(self) -> Optional[str]:
        return self._template

    def set_display_filter(self, query: str) -> None:
        cleaned = (query or "").strip()
        if cleaned == self._filter_query:
            return
        self.beginResetModel()
        self._filter_query = cleaned
        self._recompute_filter()
        self.endResetModel()

    def _entry_idx_for_row(self, row: int) -> int:
        if self._filtered_indices is not None:
            return self._filtered_indices[row]
        return self._total_entries - row

    def _format_row_expr(self, entry_idx: int) -> str:
        return format_expression(
            self.codes[entry_idx - 1],
            template=self._template,
            entry_index=entry_idx,
            stride=self._stride,
            mantra=self._mantra,
        )

    def _recompute_filter(self) -> None:
        import re

        base_count = min(self._total_entries, self.MAX_DISPLAY_ROWS)
        if not self._filter_query or base_count == 0:
            self._filtered_indices = None
            self._display_count = base_count
            return

        pat = None
        try:
            pat = re.compile(self._filter_query, re.IGNORECASE)
        except re.error:
            pat = None
        q_low = self._filter_query.lower()
        matched: List[int] = []
        for r in range(base_count):
            entry_idx = self._total_entries - r
            seq = self.codes[entry_idx]
            expr = self._format_row_expr(entry_idx)
            if pat is not None:
                ok = bool(pat.search(seq) or pat.search(expr))
            else:
                ok = q_low in seq.lower() or q_low in expr.lower()
            if ok:
                matched.append(entry_idx)
        self._filtered_indices = matched
        self._display_count = len(matched)

    def set_codes(self, codes: List[str], source_start: Optional[str] = None) -> None:
        """
        Set the generated sequence codes.
        Total elements is total_count + 1 (starting code + next codes).
        The view displays up to the latest 50 entries in descending order.
        """
        self.beginResetModel()
        self.codes = codes
        raw_virtual_start = getattr(codes, "raw_start_value", None)
        self._source_start_code = source_start or raw_virtual_start or (codes[0] if codes else None)
        if hasattr(codes, "total_entries"):
            self._total_entries = codes.total_entries()
            self._stride = getattr(codes, "stride", self._stride)
            self._mode = getattr(codes, "mode", self._mode)
        else:
            self._total_entries = max(0, len(codes) - 1)

        self._recompute_filter()
        self.endResetModel()

    def clear(self) -> None:
        """
        Clear all data from the model.
        """
        self.beginResetModel()
        self.codes = []
        self._total_entries = 0
        self._display_count = 0
        self._filtered_indices = None
        self._source_start_code = None
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return self._display_count

    def totalRowCount(self) -> int:
        """
        Returns the total number of entries in the full series.
        """
        return self._total_entries

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self.HEADERS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Horizontal:
                if 0 <= section < len(self.HEADERS):
                    return self.HEADERS[section]
            elif orientation == Qt.Orientation.Vertical:
                entry_num = self._entry_idx_for_row(section) if 0 <= section < self._display_count else (self._total_entries - section)
                return _format_vertical_row_num(entry_num)
        elif role == Qt.ItemDataRole.ToolTipRole and orientation == Qt.Orientation.Vertical:
            entry_num = self._entry_idx_for_row(section) if 0 <= section < self._display_count else (self._total_entries - section)
            return f"{entry_num:,}"
        elif role == Qt.ItemDataRole.TextAlignmentRole:
            if orientation == Qt.Orientation.Horizontal:
                return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            else:
                return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None

        row = index.row()
        col = index.column()

        if row < 0 or row >= self._display_count:
            return None

        entry_idx = self._entry_idx_for_row(row)

        if role == Qt.ItemDataRole.DisplayRole or role == Qt.ItemDataRole.EditRole:
            if col == 0:
                return self.codes[entry_idx]
            elif col == 1:
                return self._format_row_expr(entry_idx)

        elif role == Qt.ItemDataRole.TextAlignmentRole:
            return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter

        elif role == Qt.ItemDataRole.ToolTipRole:
            if col == 0:
                return f"Entry #{entry_idx}: Sequence = {self.codes[entry_idx]}"
            else:
                return f"Entry #{entry_idx}: Expression source = {self.codes[entry_idx - 1]}"

        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlags:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable

    def get_row(self, row: int) -> Tuple[str, str]:
        """
        Return (sequence_code, formatted_expression) for given displayed row index in descending order.
        Row 0 returns the latest entry.
        """
        if 0 <= row < self._display_count:
            entry_idx = self._entry_idx_for_row(row)
            return self.codes[entry_idx], self._format_row_expr(entry_idx)
        raise IndexError(f"Row {row} out of range (0..{self._display_count - 1})")

    def get_first_sequence(self) -> Optional[str]:
        if self._total_entries > 0:
            return self.codes[1]
        return None

    def get_last_sequence(self) -> Optional[str]:
        if self._total_entries > 0:
            return self.codes[-1]
        return None

    def get_starting_code(self) -> Optional[str]:
        if self.codes:
            return self.codes[0]
        return None

    def get_canonical_start_code(self) -> Optional[str]:
        """Return mask specification / inline alphabet string when applicable, else starting code."""
        return self._source_start_code or self.get_starting_code()

    def iter_entries(self) -> Generator[Tuple[int, str, str], None, None]:
        """
        Yields ALL (entry_number, sequence_code, formatted_expression) in the full series in ascending order (1..N).
        Uses in-place bytearray odometer iteration when streaming VirtualCodesSequence for maximum throughput.
        """
        from core.sequence_generator import VirtualCodesSequence, _odometer_next

        tmpl = self._template
        stride = self._stride
        mantra = self._mantra
        if isinstance(self.codes, VirtualCodesSequence) and self.codes.mode == "alpha_bijective" and self.codes.stride == 1:
            prefix = self.codes.prefix
            buf = bytearray(self.codes.suffix, "ascii")
            prev_code = self.codes.start_value
            for idx in range(1, self._total_entries + 1):
                _odometer_next(buf)
                curr_code = f"{prefix}{buf.decode('ascii')}"
                expr = format_expression(prev_code, template=tmpl, entry_index=idx, stride=stride, mantra=mantra)
                yield (idx, curr_code, expr)
                prev_code = curr_code
            return

        if isinstance(self.codes, VirtualCodesSequence):
            prev_code = self.codes.start_value
            for idx in range(1, self._total_entries + 1):
                curr_code = self.codes[idx]
                expr = format_expression(prev_code, template=tmpl, entry_index=idx, stride=stride, mantra=mantra)
                yield (idx, curr_code, expr)
                prev_code = curr_code
            return

        for i in range(self._total_entries):
            seq = self.codes[i + 1]
            expr = format_expression(self.codes[i], template=tmpl, entry_index=i + 1, stride=stride, mantra=mantra)
            yield (i + 1, seq, expr)

    def iter_entries_slice(self, start_k: int, end_k: int) -> Generator[Tuple[int, str, str], None, None]:
        """
        Yield (entry_number, sequence_code, formatted_expression) for an arbitrary inclusive range
        [start_k .. end_k] using O(1) seek + fast iteration across any mode & stride.
        """
        from core.sequence_generator import (
            VirtualCodesSequence,
            _odometer_next,
            letters_to_number,
            lookup_code_at_offset,
            number_to_letters,
            split_start_code,
        )

        if self._total_entries <= 0:
            return
        k1 = max(1, int(start_k))
        k2 = min(self._total_entries, int(end_k))
        if k1 > k2:
            return

        tmpl = self._template
        stride = self._stride
        mantra = self._mantra
        if self._mode != "alpha_bijective" or stride != 1:
            start_val = self.get_canonical_start_code() or ""
            prev_code = None
            for idx in range(k1, k2 + 1):
                if prev_code is None:
                    curr_code, prev_code, expr = lookup_code_at_offset(
                        start_val, idx, template=tmpl, mode=self._mode, stride=stride, mantra=mantra
                    )
                else:
                    curr_code, _, _ = lookup_code_at_offset(
                        start_val, idx, template=tmpl, mode=self._mode, stride=stride, mantra=mantra
                    )
                    expr = format_expression(prev_code, template=tmpl, entry_index=idx, stride=stride, mantra=mantra)
                yield (idx, curr_code, expr)
                prev_code = curr_code
            return

        if isinstance(self.codes, VirtualCodesSequence):
            prefix = self.codes.prefix
            start_num = self.codes.start_num
            suffix = self.codes.suffix
        else:
            start_code = self.codes[0] if self.codes else ""
            prefix, suffix = split_start_code(start_code)
            start_num = letters_to_number(suffix)

        prev_letters = number_to_letters(start_num + k1 - 1) if k1 > 1 else suffix
        buf = bytearray(prev_letters, "ascii")
        prev_code = f"{prefix}{prev_letters}"
        for idx in range(k1, k2 + 1):
            _odometer_next(buf)
            curr_code = f"{prefix}{buf.decode('ascii')}"
            expr = format_expression(prev_code, template=tmpl, entry_index=idx, stride=stride, mantra=mantra)
            yield (idx, curr_code, expr)
            prev_code = curr_code

    def iter_displayed_entries(self) -> Generator[Tuple[int, str, str], None, None]:
        """
        Yields (entry_number, sequence_code, formatted_expression) for displayed latest entries in descending order.
        """
        for r in range(self._display_count):
            entry_idx = self._entry_idx_for_row(r)
            seq = self.codes[entry_idx]
            expr = self._format_row_expr(entry_idx)
            yield (entry_idx, seq, expr)

    def get_tsv_for_selection(self, selected_indexes: List[QModelIndex]) -> str:
        """
        Generate tab-separated text for selected model indexes in descending order.
        If no indexes are passed, returns all currently displayed rows (latest 50, descending).
        """
        if not selected_indexes:
            lines = []
            for r in range(self._display_count):
                entry_idx = self._entry_idx_for_row(r)
                seq = self.codes[entry_idx]
                expr = self._format_row_expr(entry_idx)
                lines.append(f"{seq}\t{expr}")
            return "\n".join(lines)

        rows_dict: Dict[int, Dict[int, str]] = {}
        for idx in selected_indexes:
            r = idx.row()
            c = idx.column()
            if r < 0 or r >= self._display_count:
                continue
            if r not in rows_dict:
                rows_dict[r] = {}
            entry_idx = self._entry_idx_for_row(r)
            val = self.codes[entry_idx] if c == 0 else self._format_row_expr(entry_idx)
            rows_dict[r][c] = val

        sorted_rows = sorted(rows_dict.keys())
        lines = []
        for r in sorted_rows:
            cols = rows_dict[r]
            sorted_cols = sorted(cols.keys())
            lines.append("\t".join(cols[c] for c in sorted_cols))

        return "\n".join(lines)

    def format_clipboard_rows(
        self, selected_indexes: List[QModelIndex], copy_fmt: str = "tsv"
    ) -> str:
        """
        Format selected (or all displayed) rows as 'tsv', 'codes', or 'jsonl'.
        """
        import json

        fmt = (copy_fmt or "tsv").lower()
        if fmt == "tsv":
            return self.get_tsv_for_selection(selected_indexes)

        if selected_indexes:
            row_indices = sorted(
                {idx.row() for idx in selected_indexes if 0 <= idx.row() < self._display_count}
            )
        else:
            row_indices = list(range(self._display_count))

        lines = []
        for r in row_indices:
            entry_idx = self._entry_idx_for_row(r)
            seq = self.codes[entry_idx]
            if fmt == "codes":
                lines.append(seq)
            elif fmt == "jsonl":
                lines.append(
                    json.dumps(
                        {
                            "entry": entry_idx,
                            "sequence": seq,
                            "expression": self._format_row_expr(entry_idx),
                        },
                        ensure_ascii=False,
                    )
                )
        return "\n".join(lines)


class BatchSummaryTableModel(QAbstractTableModel):
    """
    Table model for displaying the list of generation batches in the Database Viewer.
    Includes Mantra / Doc Text column.
    """

    HEADERS = [
        "Batch ID",
        "Created At",
        "Starting Code",
        "Mantra / Doc Text",
        "Total Entries",
        "First Sequence",
        "Last Sequence",
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.batches: List[Dict[str, Any]] = []

    def set_batches(self, batches: List[Dict[str, Any]]) -> None:
        self.beginResetModel()
        self.batches = batches
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self.batches)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self.HEADERS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Horizontal:
                if 0 <= section < len(self.HEADERS):
                    return self.HEADERS[section]
            elif orientation == Qt.Orientation.Vertical:
                return str(section + 1)
        elif role == Qt.ItemDataRole.TextAlignmentRole:
            return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None

        row = index.row()
        col = index.column()

        if row < 0 or row >= len(self.batches):
            return None

        batch = self.batches[row]

        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return f"#{batch['id']}"
            elif col == 1:
                return batch.get("created_at", "")
            elif col == 2:
                return batch.get("starting_code", "")
            elif col == 3:
                return batch.get("mantra_text", "")
            elif col == 4:
                cnt = int(batch.get("requested_entries", 0) or 0)
                return format_scale_label(cnt) if cnt >= 10**15 else f"{cnt:,}"
            elif col == 5:
                return batch.get("first_sequence", "")
            elif col == 6:
                return batch.get("last_sequence", "")

        elif role == Qt.ItemDataRole.ToolTipRole and col == 4:
            cnt = int(batch.get("requested_entries", 0) or 0)
            return f"{cnt:,}"

        elif role == Qt.ItemDataRole.TextAlignmentRole:
            if col in (0, 4):
                return Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter
            return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter

        elif role == Qt.ItemDataRole.UserRole:
            return batch

        return None

    def get_batch_at(self, row: int) -> Optional[Dict[str, Any]]:
        if 0 <= row < len(self.batches):
            return self.batches[row]
        return None


class DatabaseEntriesTableModel(QAbstractTableModel):
    """
    Table model for displaying the entries of a specific saved batch.
    Supports both O(1) virtual paginated mode (for up to 1,000,000,000 entries with zero RAM)
    and explicit entry list mode (for filtered search results).
    Two columns: Sequence, Formatted Expression.
    """

    HEADERS = ["Sequence", "Formatted Expression"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.entries: List[Dict[str, Any]] = []
        self._virtual_mode: bool = False
        self._v_start_code: str = ""
        self._v_mode: str = "alpha_bijective"
        self._v_stride: int = 1
        self._v_mantra: str = ""
        self._v_offset: int = 0
        self._v_count: int = 0

    def set_entries(self, entries: List[Dict[str, Any]]) -> None:
        self.beginResetModel()
        self._virtual_mode = False
        self.entries = entries
        self._v_offset = 0
        self._v_count = len(entries)
        self.endResetModel()

    def set_virtual_page(
        self,
        starting_code: str,
        total_entries: int,
        page_offset: int,
        page_size: int,
        mode: str = "alpha_bijective",
        stride: int = 1,
        mantra: str = "",
    ) -> None:
        """
        Configure O(1) virtual window [page_offset .. page_offset + page_size)
        over a batch of any size up to 1.0e+121+ without allocating a list.
        """
        self.beginResetModel()
        self.entries = []
        self._virtual_mode = True
        self._v_start_code = starting_code
        self._v_mode = mode or "alpha_bijective"
        self._v_stride = max(1, int(stride or 1))
        self._v_mantra = mantra or ""
        self._v_offset = max(0, page_offset)
        remaining = max(0, total_entries - self._v_offset)
        self._v_count = min(page_size, remaining)
        self.endResetModel()

    def _compute_virtual_row(self, row: int) -> Tuple[int, str, str]:
        from core.sequence_generator import lookup_code_at_offset

        k = self._v_offset + row + 1
        curr_code, _, expr = lookup_code_at_offset(
            self._v_start_code,
            k,
            mode=self._v_mode,
            stride=self._v_stride,
            mantra=self._v_mantra,
        )
        return k, curr_code, expr

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return self._v_count if self._virtual_mode else len(self.entries)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self.HEADERS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Horizontal:
                if 0 <= section < len(self.HEADERS):
                    return self.HEADERS[section]
            elif orientation == Qt.Orientation.Vertical:
                if self._virtual_mode:
                    return _format_vertical_row_num(self._v_offset + section + 1)
                if 0 <= section < len(self.entries):
                    return _format_vertical_row_num(int(self.entries[section].get("entry_number", section + 1)))
                return str(section + 1)
        elif role == Qt.ItemDataRole.TextAlignmentRole:
            if orientation == Qt.Orientation.Horizontal:
                return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            else:
                return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None

        row = index.row()
        col = index.column()
        total = self.rowCount()

        if row < 0 or row >= total:
            return None

        if role == Qt.ItemDataRole.DisplayRole:
            if self._virtual_mode:
                _, curr_code, expr = self._compute_virtual_row(row)
                return curr_code if col == 0 else expr
            entry = self.entries[row]
            if col == 0:
                return entry.get("sequence_code", "")
            elif col == 1:
                return entry.get("formatted_expression", "")

        elif role == Qt.ItemDataRole.TextAlignmentRole:
            return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter

        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlags:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable

    def get_row_values(self, row: int) -> Tuple[str, str]:
        if self._virtual_mode:
            _, curr_code, expr = self._compute_virtual_row(row)
            return curr_code, expr
        entry = self.entries[row]
        return entry.get("sequence_code", ""), entry.get("formatted_expression", "")

    def get_tsv_for_selection(self, selected_indexes: List[QModelIndex]) -> str:
        """
        Generate tab-separated text for selected or all currently displayed page entries.
        """
        total = self.rowCount()
        if not selected_indexes:
            lines = []
            for r in range(total):
                seq, expr = self.get_row_values(r)
                lines.append(f"{seq}\t{expr}")
            return "\n".join(lines)

        rows_dict: Dict[int, Dict[int, str]] = {}
        for idx in selected_indexes:
            r = idx.row()
            c = idx.column()
            if r < 0 or r >= total:
                continue
            if r not in rows_dict:
                rows_dict[r] = {}
            seq, expr = self.get_row_values(r)
            rows_dict[r][c] = seq if c == 0 else expr

        sorted_rows = sorted(rows_dict.keys())
        lines = []
        for r in sorted_rows:
            cols = rows_dict[r]
            sorted_cols = sorted(cols.keys())
            lines.append("\t".join(cols[c] for c in sorted_cols))

        return "\n".join(lines)
