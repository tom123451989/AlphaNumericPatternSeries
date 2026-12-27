"""
Background Worker Threads for AlphaNumeric Pattern Series Generator.

Ensures zero UI freezing during large generations (up to 10,000,000 items)
and bulk database read/write transactions.
"""

from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
from PySide6.QtCore import QThread, Signal
from core.sequence_generator import (
    _odometer_next,
    generate_sequence_codes,
    letters_to_number,
    number_to_letters,
    split_start_code,
)
from database.database_manager import DatabaseManager


class GenerationWorker(QThread):
    """
    Worker thread for generating sequence codes in the background.
    """

    progress = Signal(object, object)  # (current, total) - arbitrary-precision Python int
    finished = Signal(object)          # codes sequence (list or VirtualCodesSequence)
    error = Signal(str)

    def __init__(
        self,
        start_value: str,
        count: int,
        num_cores: int = 1,
        mode: str = "alpha_bijective",
        stride: int = 1,
        parent=None,
    ):
        super().__init__(parent)
        self.start_value = start_value
        self.count = int(count)
        self.num_cores = max(1, num_cores)
        self.mode = (mode or "alpha_bijective").strip().lower()
        self.stride = max(1, int(stride or 1))
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        try:
            from core.sequence_generator import (
                VirtualCodesSequence,
                split_code_for_mode,
            )

            prefix, suffix = split_code_for_mode(self.start_value, self.mode)
            total = self.count

            # Massive datasets (> 250,000) or non-classic modes/strides:
            # use VirtualCodesSequence (or direct fast list <= 250k for non-classic modes)
            if total > 250_000:
                steps = 5
                for s in range(1, steps + 1):
                    if self._is_cancelled:
                        return
                    cur = (total * s) // steps
                    self.progress.emit(cur, total)
                    self.msleep(2)

                if not self._is_cancelled:
                    self.finished.emit(
                        VirtualCodesSequence(self.start_value, total, mode=self.mode, stride=self.stride)
                    )
                return

            if self.mode != "alpha_bijective" or self.stride != 1:
                codes = generate_sequence_codes(
                    self.start_value,
                    total,
                    mode=self.mode,
                    stride=self.stride,
                )
                if not self._is_cancelled:
                    self.progress.emit(total, total)
                    self.finished.emit(codes)
                return

            start_num = letters_to_number(suffix)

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

            # Single-core fast in-place odometer generation
            buf = bytearray(suffix, "ascii")
            codes = [f"{prefix}{suffix}"]
            append = codes.append
            report_interval = max(1000, total // 50)

            for i in range(1, total + 1):
                if self._is_cancelled:
                    return

                _odometer_next(buf)
                append(f"{prefix}{buf.decode('ascii')}")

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

    progress = Signal(object, object)  # (saved, total)
    finished = Signal(int)             # batch_id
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
        progression_mode: str = "alpha_bijective",
        stride: int = 1,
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
        self.progression_mode = progression_mode
        self.stride = max(1, int(stride or 1))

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
                progression_mode=self.progression_mode,
                stride=self.stride,
            )
            self.finished.emit(batch_id)
        except Exception as exc:
            self.error.emit(str(exc))


class DatabaseLoadWorker(QThread):
    """
    Worker thread for loading/searching batch entries in the background with bounded results.
    """

    finished = Signal(object)  # entries list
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

    progress = Signal(object, object)  # (written, total)
    finished = Signal(object, str)     # (written, file_path)
    error = Signal(str)

    def __init__(
        self,
        db_manager: DatabaseManager,
        batch: Dict[str, Any],
        file_path: str,
        fmt: str = "csv",
        start_k: int = 1,
        end_k: Optional[int] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.db_manager = db_manager
        self.batch = batch
        self.file_path = file_path
        self.fmt = fmt
        self.start_k = max(1, int(start_k))
        self.end_k = int(end_k) if end_k is not None else None
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        import csv

        try:
            batch_id = self.batch["id"]
            batch_total = int(self.batch.get("requested_entries", 0))
            k1 = max(1, min(self.start_k, max(1, batch_total)))
            k2 = min(batch_total, self.end_k) if self.end_k is not None else batch_total
            total = max(0, k2 - k1 + 1)
            written = 0
            report_step = max(2_000, min(50_000, total // 100 or 1))
            io_buf_bytes = 1024 * 1024

            if self.fmt == "csv":
                with open(self.file_path, "w", encoding="utf-8-sig", newline="", buffering=io_buf_bytes) as f:
                    writer = csv.writer(f)
                    writer.writerow(["Sequence", "Formatted Expression"])
                    rows_batch = []
                    for k, seq, expr in self.db_manager.iter_batch_entries(batch_id, start_k=k1, end_k=k2):
                        if self._is_cancelled:
                            break
                        rows_batch.append((seq, expr))
                        written += 1
                        if len(rows_batch) >= 4096:
                            writer.writerows(rows_batch)
                            rows_batch.clear()
                        if written % report_step == 0 or k == k2:
                            self.progress.emit(written, total)
                    if rows_batch and not self._is_cancelled:
                        writer.writerows(rows_batch)
            else:
                with open(self.file_path, "w", encoding="utf-8", buffering=io_buf_bytes) as f:
                    f.write(
                        f"Batch #{batch_id} - Starting Value: {self.batch.get('starting_code', '')} (Range {k1:,}..{k2:,})\n"
                    )
                    f.write("Sequence\tFormatted Expression\n")
                    f.write("=" * 100 + "\n")
                    lines_batch = []
                    for k, seq, expr in self.db_manager.iter_batch_entries(batch_id, start_k=k1, end_k=k2):
                        if self._is_cancelled:
                            break
                        lines_batch.append(f"{seq}\t{expr}")
                        written += 1
                        if len(lines_batch) >= 4096:
                            f.write("\n".join(lines_batch) + "\n")
                            lines_batch.clear()
                        if written % report_step == 0 or k == k2:
                            self.progress.emit(written, total)
                    if lines_batch and not self._is_cancelled:
                        f.write("\n".join(lines_batch) + "\n")

            self.finished.emit(written, self.file_path)
        except Exception as exc:
            self.error.emit(str(exc))


class DatabaseSplitWorker(QThread):
    """
    Background worker for splitting an active SQLite database into smaller chunk files
    and compacting the active database without blocking the GUI.
    """

    progress = Signal(int, int, str)  # (current, total, message)
    finished = Signal(object)         # summary result dict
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

    progress = Signal(object, object)    # (written, total)
    finished = Signal(object, str, str)  # (written, file_path, fmt)
    error = Signal(str)

    def __init__(
        self,
        entries_iter: Iterable[Tuple[int, str, str]],
        total: int,
        start_val: str,
        mantra: str,
        file_path: str,
        fmt: str = "txt",
        compress_gzip: bool = False,
        split_max_rows: int = 0,
        write_sha256: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.entries_iter = entries_iter
        self.total = max(0, int(total))
        self.start_val = start_val
        self.mantra = mantra
        self.file_path = file_path
        self.fmt = fmt
        self.compress_gzip = bool(compress_gzip) or file_path.lower().endswith(".gz")
        self.split_max_rows = max(0, int(split_max_rows or 0))
        self.write_sha256 = bool(write_sha256)
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def _open_part_stream(self, path: str):
        import gzip

        if self.compress_gzip or path.lower().endswith(".gz"):
            return gzip.open(path, "wt", encoding="utf-8-sig" if self.fmt == "csv" else "utf-8", newline="")
        io_buf_bytes = 1024 * 1024
        return open(
            path,
            "w",
            encoding="utf-8-sig" if self.fmt == "csv" else "utf-8",
            newline="" if self.fmt == "csv" else None,
            buffering=io_buf_bytes,
        )

    def _part_path(self, part_idx: int) -> str:
        import os

        if self.split_max_rows <= 0:
            if self.compress_gzip and not self.file_path.lower().endswith(".gz"):
                return f"{self.file_path}.gz"
            return self.file_path
        base = self.file_path
        is_gz = base.lower().endswith(".gz") or self.compress_gzip
        if base.lower().endswith(".gz"):
            base = base[:-3]
        stem, ext = os.path.splitext(base)
        gz_sfx = ".gz" if is_gz else ""
        return f"{stem}_part_{part_idx:04d}{ext}{gz_sfx}"

    def _write_sha256_manifest(self, paths: List[str]) -> None:
        import hashlib
        import os

        if not paths:
            return
        manifest_path = f"{self._part_path(1) if len(paths) > 1 else paths[0]}.sha256"
        if len(paths) > 1:
            base = self.file_path[:-3] if self.file_path.lower().endswith(".gz") else self.file_path
            manifest_path = f"{base}.sha256"
        with open(manifest_path, "w", encoding="utf-8") as mf:
            for p in paths:
                if not os.path.isfile(p):
                    continue
                h = hashlib.sha256()
                with open(p, "rb") as rf:
                    while True:
                        blk = rf.read(65_536)
                        if not blk:
                            break
                        h.update(blk)
                mf.write(f"{h.hexdigest()}  {os.path.basename(p)}\n")

    def run(self):
        import csv
        import json

        try:
            written = 0
            step = max(2_000, min(50_000, (self.total // 100) or 1))
            dumps = json.dumps
            part_idx = 1
            part_rows = 0
            part_paths: List[str] = []

            def _open_new_part():
                nonlocal part_rows
                p = self._part_path(part_idx)
                part_paths.append(p)
                part_rows = 0
                fh = self._open_part_stream(p)
                writer = None
                if self.fmt == "csv":
                    writer = csv.writer(fh)
                    writer.writerow(["Sequence", "Formatted Expression"])
                elif self.fmt == "txt":
                    fh.write(f"AlphaNumeric Pattern Series - Starting Value: {self.start_val}\n")
                    if self.mantra:
                        fh.write(f"Mantra or Doc Text: {self.mantra}\n")
                    fh.write(f"Total Exported Entries: {self.total:,}\n")
                    fh.write("Sequence\tFormatted Expression\n")
                    fh.write("=" * 100 + "\n")
                return fh, writer

            fh, writer = _open_new_part()
            buf_rows: List[Tuple[str, str]] = []
            buf_lines: List[str] = []

            def _flush_buffers():
                if self.fmt == "csv" and buf_rows and writer is not None:
                    writer.writerows(buf_rows)
                    buf_rows.clear()
                elif buf_lines:
                    fh.write("\n".join(buf_lines) + "\n")
                    buf_lines.clear()

            try:
                for entry_num, seq, expr in self.entries_iter:
                    if self._is_cancelled:
                        break
                    if self.fmt == "csv":
                        buf_rows.append((seq, expr))
                        if len(buf_rows) >= 4096:
                            _flush_buffers()
                    elif self.fmt == "jsonl":
                        buf_lines.append(
                            dumps({"entry": entry_num, "sequence": seq, "expression": expr}, ensure_ascii=False)
                        )
                        if len(buf_lines) >= 4096:
                            _flush_buffers()
                    else:
                        buf_lines.append(f"{seq}\t{expr}")
                        if len(buf_lines) >= 4096:
                            _flush_buffers()

                    written += 1
                    part_rows += 1
                    if written % step == 0 or written == self.total:
                        self.progress.emit(written, self.total)

                    if (
                        self.split_max_rows > 0
                        and part_rows >= self.split_max_rows
                        and written < self.total
                        and not self._is_cancelled
                    ):
                        _flush_buffers()
                        fh.close()
                        part_idx += 1
                        fh, writer = _open_new_part()

                if not self._is_cancelled:
                    _flush_buffers()
            finally:
                try:
                    fh.close()
                except Exception:
                    pass

            if not self._is_cancelled:
                if self.write_sha256:
                    self._write_sha256_manifest(part_paths)
                self.finished.emit(written, part_paths[0] if part_paths else self.file_path, self.fmt)
        except Exception as exc:
            self.error.emit(str(exc))


class DatabaseStatsWorker(QThread):
    """
    Background worker that collects active/shard database statistics and
    paginated, searchable batch metadata without freezing the UI thread.
    """

    finished = Signal(object)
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

    finished = Signal(object)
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

    @staticmethod
    def select_platform_asset(
        assets: list,
        platform: Optional[str] = None,
        machine: Optional[str] = None,
    ) -> Tuple[str, str, int]:
        """Select best matching installer (url, filename, size_bytes) for OS & CPU architecture."""
        import platform as _plat
        import sys

        plat = (platform or sys.platform).lower()
        mach = (machine if machine is not None else (_plat.machine() or "")).strip().lower()
        is_arm64 = mach in ("arm64", "aarch64")
        items = [a for a in (assets or []) if isinstance(a, dict) and a.get("browser_download_url")]
        if not items:
            return "", "", 0

        if plat.startswith("win"):
            if is_arm64:
                prefs = ("setup_arm64.exe", "arm64.exe", "winarm64.zip", "arm64.zip", "setup.exe", ".exe")
                filtered = items
            else:
                prefs = ("setup.exe", ".exe", "win64.zip")
                non_arm = [a for a in items if "arm64" not in str(a.get("name", "")).lower()]
                filtered = non_arm or items
        elif plat == "darwin":
            prefs = (".dmg", "macos.zip", ".zip")
            filtered = items
        else:
            prefs = (".deb", ".tar.gz", "ubuntu")
            filtered = items

        for pat in prefs:
            for asset in filtered:
                name_low = str(asset.get("name", "")).lower()
                if name_low.endswith(pat) or pat in name_low:
                    return (
                        str(asset.get("browser_download_url", "")),
                        str(asset.get("name", "")),
                        int(asset.get("size", 0) or 0),
                    )
        first = filtered[0]
        return (
            str(first.get("browser_download_url", "")),
            str(first.get("name", "")),
            int(first.get("size", 0) or 0),
        )

    def run(self):
        import json
        import platform as _plat
        import urllib.request

        try:
            req = urllib.request.Request(
                self.api_url,
                headers={"User-Agent": "AlphaNumericPatternSeries/5.0", "Accept": "application/vnd.github+json"},
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            latest_tag = data.get("tag_name", "")
            latest_ver = self._parse_semver(latest_tag)
            current_ver = self._parse_semver(self.current_version)
            inst_url, inst_name, inst_size = self.select_platform_asset(
                data.get("assets", []),
                machine=_plat.machine(),
            )
            self.finished.emit({
                "latest_tag": latest_tag,
                "current_version": self.current_version,
                "update_available": latest_ver > current_ver,
                "html_url": data.get("html_url", ""),
                "name": data.get("name", latest_tag),
                "published_at": data.get("published_at", ""),
                "installer_url": inst_url,
                "installer_name": inst_name,
                "installer_size": inst_size,
            })
        except Exception as exc:
            self.error.emit(str(exc))


class ReleaseDownloadWorker(QThread):
    """
    Background worker that streams an installer asset from GitHub Releases into a local
    updates directory with real-time progress and cancellation support.
    """

    progress = Signal(int, int)  # (downloaded_bytes, total_bytes)
    finished = Signal(str)       # saved local installer path
    error = Signal(str)

    def __init__(self, download_url: str, filename: str = "installer.exe", parent=None):
        super().__init__(parent)
        self.download_url = download_url
        self.filename = filename or "AlphaNumericPatternSeries_Setup.exe"
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        import os
        import tempfile
        import urllib.request

        out_path = ""
        try:
            if not self.download_url.lower().startswith("https://"):
                raise ValueError("Installer download URL must use HTTPS.")

            safe_name = os.path.basename(self.filename) or "AlphaNumericPatternSeries_Setup.exe"
            updates_dir = os.path.join(tempfile.gettempdir(), "AlphaNumericPatternSeries_Updates")
            os.makedirs(updates_dir, exist_ok=True)
            out_path = os.path.join(updates_dir, safe_name)

            req = urllib.request.Request(
                self.download_url,
                headers={"User-Agent": "AlphaNumericPatternSeries/4.0"},
            )
            downloaded = 0
            with urllib.request.urlopen(req, timeout=30) as resp:
                hdr_len = resp.headers.get("Content-Length")
                total_bytes = int(hdr_len) if hdr_len and hdr_len.isdigit() else 0
                first = resp.read(65_536)
                if not first:
                    raise ValueError("Downloaded installer file was empty (0 bytes).")
                if safe_name.lower().endswith(".exe") and not first.startswith(b"MZ"):
                    raise ValueError("Downloaded file is not a valid Windows executable.")

                with open(out_path, "wb") as f:
                    f.write(first)
                    downloaded += len(first)
                    self.progress.emit(downloaded, total_bytes)
                    while not self._is_cancelled:
                        chunk = resp.read(65_536)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        self.progress.emit(downloaded, total_bytes)

            if self._is_cancelled:
                if out_path and os.path.isfile(out_path):
                    os.remove(out_path)
                return

            self.finished.emit(out_path)
        except Exception as exc:
            try:
                if out_path and os.path.isfile(out_path):
                    os.remove(out_path)
            except Exception:
                pass
            self.error.emit(str(exc))


class HardwareMonitorWorker(QThread):
    """
    Lightweight asynchronous background poller sampling CPU, RAM, GPU, and Disk
    telemetry off the GUI thread at a bounded interval.
    """

    sample_ready = Signal(object)  # HardwareSnapshot

    def __init__(self, interval_ms: int = 2000, parent=None):
        super().__init__(parent)
        self.interval_ms = max(500, int(interval_ms))
        self._stop_requested = False

    def stop(self) -> None:
        self._stop_requested = True

    def run(self) -> None:
        from core.hardware_monitor import HardwareMonitor

        monitor = HardwareMonitor()
        try:
            # Initial sample (seeds baseline CPU delta cleanly)
            snap = monitor.sample()
            self.sample_ready.emit(snap)
            self.msleep(220)
            if not self._stop_requested:
                snap = monitor.sample()
                self.sample_ready.emit(snap)

            step_ms = 100
            elapsed = 0
            while not self._stop_requested:
                self.msleep(step_ms)
                elapsed += step_ms
                if elapsed >= self.interval_ms and not self._stop_requested:
                    elapsed = 0
                    snap = monitor.sample()
                    self.sample_ready.emit(snap)
        finally:
            monitor.close()


class CloudBackupWorker(QThread):
    """
    Background worker that writes a consistent SQLite backup (and optional chunks/ shards)
    into a synced cloud folder (OneDrive, Google Drive, Dropbox, iCloud, Box, etc.).
    """

    progress = Signal(int, str)
    finished = Signal(object)  # {"dest_file": str, "size_bytes": int, "chunks_copied": int}
    error = Signal(str)

    def __init__(
        self,
        db_manager: DatabaseManager,
        dest_file: str,
        include_chunks: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.db_manager = db_manager
        self.dest_file = dest_file
        self.include_chunks = include_chunks

    def run(self):
        import os

        try:
            self.progress.emit(10, "Creating transactional SQLite backup in cloud folder...")
            self.db_manager.backup_database(self.dest_file)
            size_bytes = os.path.getsize(self.dest_file) if os.path.isfile(self.dest_file) else 0
            chunks_copied = 0

            if self.include_chunks:
                shards = self.db_manager.get_shards()
                existing_shards = [s for s in shards if s.get("exists")]
                if existing_shards:
                    cloud_chunks_dir = os.path.join(os.path.dirname(self.dest_file), "chunks")
                    os.makedirs(cloud_chunks_dir, exist_ok=True)
                    total_s = len(existing_shards)
                    for idx, shard in enumerate(existing_shards, 1):
                        src_path = shard["resolved_path"]
                        dest_chunk = os.path.join(cloud_chunks_dir, os.path.basename(src_path))
                        shard_mgr = DatabaseManager(db_path=src_path, is_shard=True)
                        shard_mgr.backup_database(dest_chunk)
                        chunks_copied += 1
                        pct = 35 + int((idx / total_s) * 60)
                        self.progress.emit(pct, f"Backing up chunk {idx}/{total_s} to cloud...")

            self.progress.emit(100, "Cloud backup complete!")
            self.finished.emit({
                "dest_file": self.dest_file,
                "size_bytes": size_bytes,
                "chunks_copied": chunks_copied,
            })
        except Exception as exc:
            self.error.emit(str(exc))


class CloudDownloadWorker(QThread):
    """
    Background worker that downloads a cloud-shared database backup
    (Dropbox, Google Drive, OneDrive, or direct HTTPS URL) and validates its SQLite schema.
    """

    progress = Signal(int, int)       # (downloaded_bytes, total_bytes_or_0)
    finished = Signal(str, object)    # (temp_file_path, validation_info)
    error = Signal(str)

    def __init__(self, share_url: str, parent=None):
        super().__init__(parent)
        self.share_url = share_url
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        import os
        import tempfile
        import urllib.request
        from core.cloud_sync import normalize_cloud_download_url

        temp_path = ""
        try:
            download_url = normalize_cloud_download_url(self.share_url)
            req = urllib.request.Request(
                download_url,
                headers={"User-Agent": "AlphaNumericPatternSeries/2.0"},
            )
            fd, temp_path = tempfile.mkstemp(prefix="anps_cloud_import_", suffix=".sqlite3")
            os.close(fd)

            downloaded = 0
            with urllib.request.urlopen(req, timeout=20) as resp:
                total_hdr = resp.headers.get("Content-Length")
                total_bytes = int(total_hdr) if total_hdr and total_hdr.isdigit() else 0
                first_chunk = resp.read(65_536)
                if not first_chunk:
                    raise ValueError("Downloaded file was empty (0 bytes).")
                if not first_chunk.startswith(b"SQLite format 3\x00"):
                    raise ValueError(
                        "The URL did not return a direct SQLite database file "
                        "(the link may require sign-in or point to an HTML preview page). "
                        "Make sure the link is shared publicly or import from your synced desktop folder."
                    )

                with open(temp_path, "wb") as out:
                    out.write(first_chunk)
                    downloaded += len(first_chunk)
                    self.progress.emit(downloaded, total_bytes)
                    while not self._is_cancelled:
                        buf = resp.read(65_536)
                        if not buf:
                            break
                        out.write(buf)
                        downloaded += len(buf)
                        self.progress.emit(downloaded, total_bytes)

            if self._is_cancelled:
                if temp_path and os.path.isfile(temp_path):
                    os.remove(temp_path)
                return

            is_valid, err_msg, info = DatabaseManager.validate_database_file(temp_path)
            if not is_valid:
                if temp_path and os.path.isfile(temp_path):
                    os.remove(temp_path)
                raise ValueError(err_msg)

            self.finished.emit(temp_path, info)
        except Exception as exc:
            try:
                if temp_path and os.path.isfile(temp_path):
                    os.remove(temp_path)
            except Exception:
                pass
            self.error.emit(str(exc))


class StartupHydrationWorker(QThread):
    """
    Non-blocking startup worker that loads the most recent database batch
    and saved notes off the GUI thread so MainWindow renders immediately.
    """

    finished = Signal(object)  # {"batch": ..., "codes": ..., "notes": ...}
    error = Signal(str)

    def __init__(self, db_manager: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager

    def run(self):
        try:
            notes = self.db_manager.get_notes()
            checkpoint = self.db_manager.get_auto_checkpoint()
            latest_batch = self.db_manager.get_latest_batch()
            codes = None
            if latest_batch:
                codes = self.db_manager.load_batch_codes(latest_batch["id"])
            self.finished.emit({
                "batch": latest_batch,
                "codes": codes,
                "notes": notes,
                "checkpoint": checkpoint,
            })
        except Exception as exc:
            self.error.emit(str(exc))


class ChainAuditWorker(QThread):
    """
    Background worker that verifies batch sequence parity and consecutive chain
    linkage across active DB + archived chunks.
    """

    progress = Signal(int, int, str)
    finished = Signal(object)
    error = Signal(str)

    def __init__(self, db_manager: DatabaseManager, include_shards: bool = True, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.include_shards = include_shards

    def run(self):
        try:
            res = self.db_manager.audit_chain_continuity(
                include_shards=self.include_shards,
                progress_callback=lambda cur, tot, msg: self.progress.emit(cur, tot, msg),
            )
            self.finished.emit(res)
        except Exception as exc:
            self.error.emit(str(exc))


class BenchmarkWorker(QThread):
    """
    Runs a quick 1-core vs selected-N-cores throughput benchmark (entries/sec) off the GUI thread.
    """

    finished = Signal(object)  # {"single_rate": float, "multi_rate": float, "cores": int}
    error = Signal(str)

    def __init__(self, cores: int, parent=None):
        super().__init__(parent)
        self.cores = max(1, int(cores))

    def run(self):
        import time
        from concurrent.futures import ProcessPoolExecutor
        from core.sequence_generator import generate_chunk_worker, generate_sequence_codes, letters_to_number

        try:
            bench_n = 60_000
            t0 = time.perf_counter()
            generate_sequence_codes("BENCH1A", bench_n)
            dt1 = max(0.001, time.perf_counter() - t0)
            single_rate = bench_n / dt1

            multi_rate = single_rate
            if self.cores > 1:
                t1 = time.perf_counter()
                start_num = letters_to_number("A")
                chunk = bench_n // self.cores
                tasks = [
                    ("BENCH1", start_num, i * chunk + 1, bench_n if i == self.cores - 1 else (i + 1) * chunk)
                    for i in range(self.cores)
                ]
                with ProcessPoolExecutor(max_workers=self.cores) as ex:
                    list(ex.map(generate_chunk_worker, tasks))
                dt2 = max(0.001, time.perf_counter() - t1)
                multi_rate = bench_n / dt2

            self.finished.emit({
                "single_rate": single_rate,
                "multi_rate": multi_rate,
                "cores": self.cores,
            })
        except Exception as exc:
            self.error.emit(str(exc))


