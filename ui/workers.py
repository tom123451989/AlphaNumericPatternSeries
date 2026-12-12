"""
Background Worker Threads for AlphaNumeric Pattern Series Generator.

Ensures zero UI freezing during large generations (up to 10,000,000 items)
and bulk database read/write transactions.
"""

from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
from PySide6.QtCore import QThread, Signal
from core.sequence_generator import generate_sequence_codes, split_start_code, letters_to_number, number_to_letters
from database.database_manager import DatabaseManager


class GenerationWorker(QThread):
    """
    Worker thread for generating sequence codes in the background.
    """

    progress = Signal(int, int)  # (current, total)
    finished = Signal(object)    # codes sequence (list or VirtualCodesSequence)
    error = Signal(str)

    def __init__(self, start_value: str, count: int, num_cores: int = 1, parent=None):
        super().__init__(parent)
        self.start_value = start_value
        self.count = count
        self.num_cores = max(1, num_cores)
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        try:
            prefix, suffix = split_start_code(self.start_value)
            start_num = letters_to_number(suffix)
            total = self.count

            # Massive datasets (> 250,000 up to 1,000,000,000):
            # Instant virtual representation with zero memory overhead
            if total > 250_000:
                from core.sequence_generator import VirtualCodesSequence
                steps = 20
                for s in range(1, steps + 1):
                    if self._is_cancelled:
                        return
                    cur = (total * s) // steps
                    self.progress.emit(cur, total)
                    self.msleep(8)

                if not self._is_cancelled:
                    self.finished.emit(VirtualCodesSequence(self.start_value, total))
                return

            # Multi-core parallel processing across dedicated CPU cores (20,000 to 250,000)
            if self.num_cores > 1 and total >= 20_000 and not self._is_cancelled:
                from concurrent.futures import ProcessPoolExecutor, as_completed
                from core.sequence_generator import generate_chunk_worker

                num_chunks = min(total, self.num_cores * 2)
                chunk_size = (total + num_chunks - 1) // num_chunks

                tasks = []
                for i in range(num_chunks):
                    start_k = i * chunk_size + 1
                    end_k = min((i + 1) * chunk_size, total)
                    if start_k <= total:
                        tasks.append((i, (prefix, start_num, start_k, end_k)))

                results_dict = {}
                completed_items = 0

                with ProcessPoolExecutor(max_workers=self.num_cores) as executor:
                    fmap = {executor.submit(generate_chunk_worker, t[1]): t[0] for t in tasks}
                    for future in as_completed(fmap):
                        if self._is_cancelled:
                            executor.shutdown(wait=False, cancel_futures=True)
                            return
                        chunk_idx = fmap[future]
                        chunk_data = future.result()
                        results_dict[chunk_idx] = chunk_data
                        completed_items += len(chunk_data)
                        self.progress.emit(completed_items, total)

                if self._is_cancelled:
                    return

                # Assemble in deterministic sequential order
                codes = [f"{prefix}{suffix}"]
                for chunk_idx in range(len(tasks)):
                    codes.extend(results_dict[chunk_idx])

                self.finished.emit(codes)
                return

            # Single-core generation
            codes = [f"{prefix}{suffix}"]
            report_interval = max(1000, total // 50)

            for i in range(1, total + 1):
                if self._is_cancelled:
                    return

                next_letters = number_to_letters(start_num + i)
                codes.append(f"{prefix}{next_letters}")

                if i % report_interval == 0 or i == total:
                    self.progress.emit(i, total)

            if not self._is_cancelled:
                self.finished.emit(codes)

        except Exception as exc:
            self.error.emit(str(exc))


class DatabaseSaveWorker(QThread):
    """
    Worker thread for saving generation batches to SQLite without freezing the GUI.
    """

    progress = Signal(int, int)  # (saved, total)
    finished = Signal(int)       # batch_id
    error = Signal(str)

    def __init__(
        self,
        db_manager: DatabaseManager,
        starting_code: str,
        requested_entries: int,
        first_sequence: str,
        last_sequence: str,
        entries_data: Iterable[Tuple[int, str, str]],
        mantra_text: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.db_manager = db_manager
        self.starting_code = starting_code
        self.requested_entries = requested_entries
        self.first_sequence = first_sequence
        self.last_sequence = last_sequence
        self.entries_data = entries_data
        self.mantra_text = mantra_text

    def run(self):
        try:
            def on_progress(saved: int, total: int):
                self.progress.emit(saved, total)

            batch_id = self.db_manager.save_batch(
                starting_code=self.starting_code,
                requested_entries=self.requested_entries,
                first_sequence=self.first_sequence,
                last_sequence=self.last_sequence,
                entries_data=self.entries_data,
                mantra_text=self.mantra_text,
                progress_callback=on_progress,
            )
            self.finished.emit(batch_id)
        except Exception as exc:
            self.error.emit(str(exc))


class DatabaseLoadWorker(QThread):
    """
    Worker thread for loading/searching batch entries in the background with bounded results.
    """

    finished = Signal(list)  # entries list
    error = Signal(str)

    def __init__(
        self,
        db_manager: DatabaseManager,
        batch_id: int,
        search_term: Optional[str] = None,
        limit: Optional[int] = 5_000,
        offset: int = 0,
        parent=None,
    ):
        super().__init__(parent)
        self.db_manager = db_manager
        self.batch_id = batch_id
        self.search_term = search_term
        self.limit = limit
        self.offset = offset
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        try:
            if self._is_cancelled:
                return
            entries = self.db_manager.get_batch_entries(
                batch_id=self.batch_id,
                search_term=self.search_term,
                limit=self.limit,
                offset=self.offset,
            )
            if not self._is_cancelled:
                self.finished.emit(entries)
        except Exception as exc:
            if not self._is_cancelled:
                self.error.emit(str(exc))


class BatchExportWorker(QThread):
    """
    Background worker for streaming large batch exports to CSV or TXT without blocking the GUI.
    """

    progress = Signal(int, int)  # (written, total)
    finished = Signal(int, str)  # (written, file_path)
    error = Signal(str)

    def __init__(
        self,
        db_manager: DatabaseManager,
        batch: Dict[str, Any],
        file_path: str,
        fmt: str = "csv",
        parent=None,
    ):
        super().__init__(parent)
        self.db_manager = db_manager
        self.batch = batch
        self.file_path = file_path
        self.fmt = fmt
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        import csv

        try:
            batch_id = self.batch["id"]
            total = self.batch.get("requested_entries", 0)
            written = 0
            report_step = max(2_000, min(50_000, total // 100 or 1))

            if self.fmt == "csv":
                with open(self.file_path, "w", encoding="utf-8-sig", newline="") as f:
                    writer = csv.writer(f)
                    writer.writerow(["Sequence", "Formatted Expression"])
                    for k, seq, expr in self.db_manager.iter_batch_entries(batch_id):
                        if self._is_cancelled:
                            break
                        writer.writerow([seq, expr])
                        written = k
                        if k % report_step == 0 or k == total:
                            self.progress.emit(k, total)
            else:
                with open(self.file_path, "w", encoding="utf-8") as f:
                    f.write(
                        f"Batch #{batch_id} - Starting Value: {self.batch.get('starting_code', '')}\n"
                    )
                    f.write("Sequence\tFormatted Expression\n")
                    f.write("=" * 100 + "\n")
                    for k, seq, expr in self.db_manager.iter_batch_entries(batch_id):
                        if self._is_cancelled:
                            break
                        f.write(f"{seq}\t{expr}\n")
                        written = k
                        if k % report_step == 0 or k == total:
                            self.progress.emit(k, total)

            self.finished.emit(written, self.file_path)
        except Exception as exc:
            self.error.emit(str(exc))


class DatabaseSplitWorker(QThread):
    """
    Background worker for splitting an active SQLite database into smaller chunk files
    and compacting the active database without blocking the GUI.
    """

    progress = Signal(int, int, str)  # (current, total, message)
    finished = Signal(dict)           # summary result dict
    error = Signal(str)

    def __init__(
        self,
        db_manager: DatabaseManager,
        max_batches: int,
        max_mb: int,
        vacuum_after: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.db_manager = db_manager
        self.max_batches = max_batches
        self.max_mb = max_mb
        self.vacuum_after = vacuum_after

    def run(self):
        try:
            def on_progress(cur: int, tot: int, msg: str):
                self.progress.emit(cur, tot, msg)

            result = self.db_manager.split_database_into_chunks(
                max_batches_per_chunk=self.max_batches,
                max_mb_per_chunk=self.max_mb,
                vacuum_after=self.vacuum_after,
                progress_callback=on_progress,
            )
            self.finished.emit(result)
        except Exception as exc:
            self.error.emit(str(exc))


class SeriesExportWorker(QThread):
    """
    Background worker for streaming current spreadsheet series to UTF-8 TXT or CSV
    without blocking the GUI thread on large/virtual sequences.
    """

    progress = Signal(int, int)  # (written, total)
    finished = Signal(int, str, str)  # (written, file_path, fmt)
    error = Signal(str)

    def __init__(
        self,
        entries_iter: Iterable[Tuple[int, str, str]],
        total: int,
        start_val: str,
        mantra: str,
        file_path: str,
        fmt: str = "txt",
        parent=None,
    ):
        super().__init__(parent)
        self.entries_iter = entries_iter
        self.total = max(0, int(total))
        self.start_val = start_val
        self.mantra = mantra
        self.file_path = file_path
        self.fmt = fmt
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        import csv
        import json

        try:
            written = 0
            step = max(2_000, min(50_000, (self.total // 100) or 1))
            if self.fmt == "csv":
                with open(self.file_path, "w", encoding="utf-8-sig", newline="") as f:
                    writer = csv.writer(f)
                    writer.writerow(["Sequence", "Formatted Expression"])
                    for entry_num, seq, expr in self.entries_iter:
                        if self._is_cancelled:
                            break
                        writer.writerow([seq, expr])
                        written = entry_num
                        if entry_num % step == 0 or entry_num == self.total:
                            self.progress.emit(entry_num, self.total)
            elif self.fmt == "jsonl":
                with open(self.file_path, "w", encoding="utf-8") as f:
                    for entry_num, seq, expr in self.entries_iter:
                        if self._is_cancelled:
                            break
                        f.write(
                            json.dumps(
                                {
                                    "entry": entry_num,
                                    "sequence": seq,
                                    "expression": expr,
                                },
                                ensure_ascii=False,
                            )
                            + "\n"
                        )
                        written = entry_num
                        if entry_num % step == 0 or entry_num == self.total:
                            self.progress.emit(entry_num, self.total)
            else:
                with open(self.file_path, "w", encoding="utf-8") as f:
                    f.write(f"AlphaNumeric Pattern Series - Starting Value: {self.start_val}\n")
                    if self.mantra:
                        f.write(f"Mantra or Doc Text: {self.mantra}\n")
                    f.write(f"Total Generated Entries: {self.total:,}\n")
                    f.write("Sequence\tFormatted Expression\n")
                    f.write("=" * 100 + "\n")
                    for entry_num, seq, expr in self.entries_iter:
                        if self._is_cancelled:
                            break
                        f.write(f"{seq}\t{expr}\n")
                        written = entry_num
                        if entry_num % step == 0 or entry_num == self.total:
                            self.progress.emit(entry_num, self.total)

            if not self._is_cancelled:
                self.finished.emit(written, self.file_path, self.fmt)
        except Exception as exc:
            self.error.emit(str(exc))


class DatabaseStatsWorker(QThread):
    """
    Background worker that collects active/shard database statistics and
    paginated, searchable batch metadata without freezing the UI thread.
    """

    finished = Signal(dict)
    error = Signal(str)

    def __init__(
        self,
        db_manager: DatabaseManager,
        target_db_path: Optional[str] = None,
        search_term: Optional[str] = None,
        sort_by: str = "date_desc",
        limit: int = 50,
        offset: int = 0,
        parent=None,
    ):
        super().__init__(parent)
        self.db_manager = db_manager
        self.target_db_path = target_db_path
        self.search_term = search_term
        self.sort_by = sort_by
        self.limit = limit
        self.offset = offset

    def run(self):
        import os

        try:
            root_path = self.db_manager.db_path
            active_size = os.path.getsize(root_path) if os.path.isfile(root_path) else 0
            active_batches = self.db_manager.get_batches_count()
            shards = self.db_manager.get_shards()
            active_entries = self.db_manager.get_total_entries_count()
            split_cfg = self.db_manager.get_split_settings()

            query_mgr = (
                DatabaseManager(db_path=self.target_db_path, is_shard=True)
                if self.target_db_path and self.target_db_path != root_path
                else self.db_manager
            )
            term = self.search_term.strip() if self.search_term and self.search_term.strip() else None
            filtered_count = query_mgr.get_batches_count(search_term=term)
            recent = query_mgr.get_batches(
                search_term=term,
                sort_by=self.sort_by,
                limit=self.limit,
                offset=self.offset,
            )
            self.finished.emit({
                "stats": {
                    "active_size_bytes": active_size,
                    "active_batches": active_batches,
                    "chunk_count": len(shards),
                    "active_entries": active_entries,
                    "shards": shards,
                    "split_cfg": split_cfg,
                },
                "filtered_count": filtered_count,
                "recent_batches": recent,
            })
        except Exception as exc:
            self.error.emit(str(exc))


class ReleaseCheckWorker(QThread):
    """
    Non-blocking worker that checks GitHub Releases for newer app versions.
    """

    finished = Signal(dict)
    error = Signal(str)

    def __init__(self, current_version: str, api_url: str, parent=None):
        super().__init__(parent)
        self.current_version = current_version
        self.api_url = api_url

    @staticmethod
    def _parse_semver(tag: str) -> Tuple[int, ...]:
        cleaned = str(tag or "").lstrip("vV").split("-")[0]
        parts = []
        for piece in cleaned.split("."):
            try:
                parts.append(int(piece))
            except ValueError:
                parts.append(0)
        return tuple(parts)

    def run(self):
        import json
        import urllib.request

        try:
            req = urllib.request.Request(
                self.api_url,
                headers={"User-Agent": "AlphaNumericPatternSeries/2.0", "Accept": "application/vnd.github+json"},
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            latest_tag = data.get("tag_name", "")
            latest_ver = self._parse_semver(latest_tag)
            current_ver = self._parse_semver(self.current_version)
            self.finished.emit({
                "latest_tag": latest_tag,
                "current_version": self.current_version,
                "update_available": latest_ver > current_ver,
                "html_url": data.get("html_url", ""),
                "name": data.get("name", latest_tag),
                "published_at": data.get("published_at", ""),
            })
        except Exception as exc:
            self.error.emit(str(exc))

