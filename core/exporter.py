"""
Pure-Python Streaming Series Exporter for AlphaNumeric Pattern Series Generator.

Shared by both headless CLI commands (`cli/runner.py`) and GUI QThread workers
(`ui/workers.py`) to guarantee identical output across TXT, CSV, JSONL, SQL,
and self-contained HTML reports with optional gzip compression, fixed-row part
splitting, and SHA-256 checksum manifests.
"""

import csv
import gzip
import hashlib
import html
import json
import os
from typing import Callable, Iterable, List, Optional, Tuple


SUPPORTED_EXPORT_FORMATS: Tuple[str, ...] = ("txt", "csv", "jsonl", "sql", "html")


def compute_export_part_path(
    file_path: str, part_idx: int, compress_gzip: bool, split_max_rows: int
) -> str:
    is_gz = bool(compress_gzip) or file_path.lower().endswith(".gz")
    if split_max_rows <= 0:
        if is_gz and not file_path.lower().endswith(".gz"):
            return f"{file_path}.gz"
        return file_path
    base = file_path[:-3] if file_path.lower().endswith(".gz") else file_path
    stem, ext = os.path.splitext(base)
    gz_sfx = ".gz" if is_gz else ""
    return f"{stem}_part_{part_idx:04d}{ext}{gz_sfx}"


def open_export_stream(path: str, fmt: str, compress_gzip: bool):
    encoding = "utf-8-sig" if fmt == "csv" else "utf-8"
    newline_arg = "" if fmt == "csv" else None
    if compress_gzip or path.lower().endswith(".gz"):
        return gzip.open(path, "wt", encoding=encoding, newline=newline_arg)
    return open(
        path,
        "w",
        encoding=encoding,
        newline=newline_arg,
        buffering=1024 * 1024,
    )


def write_export_sha256_manifest(file_path: str, paths: List[str]) -> Optional[str]:
    if not paths:
        return None
    base = file_path[:-3] if file_path.lower().endswith(".gz") else file_path
    manifest_path = f"{base}.sha256" if len(paths) > 1 else f"{paths[0]}.sha256"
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
    return manifest_path


def _sql_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def stream_entries_export(
    entries_iter: Iterable[Tuple[int, str, str]],
    total: int,
    file_path: str,
    fmt: str,
    txt_header_lines: List[str],
    compress_gzip: bool = False,
    split_max_rows: int = 0,
    write_sha256: bool = False,
    is_cancelled: Optional[Callable[[], bool]] = None,
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> Tuple[int, str, List[str], bool]:
    """
    Stream `(entry_num, seq, expr)` tuples to disk in TXT, CSV, JSONL, SQL, or HTML.
    Returns `(written_count, primary_output_path, all_part_paths, was_cancelled)`.
    """
    fmt_clean = (fmt or "txt").strip().lower()
    if fmt_clean not in SUPPORTED_EXPORT_FORMATS:
        raise ValueError(f"Unsupported export format: '{fmt}'")

    total = max(0, int(total))
    use_gz = bool(compress_gzip) or file_path.lower().endswith(".gz")
    max_rows = max(0, int(split_max_rows or 0))
    step = max(2_000, min(50_000, (total // 100) or 1))
    dumps = json.dumps
    esc = html.escape

    written = 0
    part_idx = 1
    part_rows = 0
    part_paths: List[str] = []
    was_cancelled = False

    def _open_new_part():
        nonlocal part_rows
        p = compute_export_part_path(file_path, part_idx, use_gz, max_rows)
        parent_dir = os.path.dirname(os.path.abspath(p))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        part_paths.append(p)
        part_rows = 0
        fh = open_export_stream(p, fmt_clean, use_gz)
        writer = None
        if fmt_clean == "csv":
            writer = csv.writer(fh)
            writer.writerow(["Sequence", "Formatted Expression"])
        elif fmt_clean == "sql":
            fh.write("-- AlphaNumeric Pattern Series Generator SQL Export\n")
            for hdr_line in txt_header_lines:
                fh.write(f"-- {hdr_line}\n")
            fh.write(
                "CREATE TABLE IF NOT EXISTS exported_series (\n"
                "    entry_number INTEGER PRIMARY KEY,\n"
                "    sequence_code TEXT NOT NULL,\n"
                "    formatted_expression TEXT NOT NULL\n"
                ");\nBEGIN TRANSACTION;\n"
            )
        elif fmt_clean == "html":
            meta_html = "<br>".join(esc(line) for line in txt_header_lines)
            fh.write(
                "<!DOCTYPE html>\n<html lang='en'>\n<head>\n<meta charset='utf-8'>\n"
                "<title>AlphaNumeric Pattern Series Report</title>\n"
                "<style>\n"
                "body { font-family: 'Segoe UI', sans-serif; background: #111318; color: #F3F5F8; margin: 24px; }\n"
                ".meta { background: #1E222B; border: 1px solid #2C3240; border-radius: 8px; padding: 14px; margin-bottom: 18px; line-height: 1.5; }\n"
                "table { width: 100%; border-collapse: collapse; background: #171A21; }\n"
                "th, td { padding: 8px 10px; border-bottom: 1px solid #262C38; text-align: left; font-size: 13px; }\n"
                "th { background: #252A36; color: #9CA6B8; }\n"
                ".code { font-family: Consolas, monospace; color: #4CC2FF; font-weight: 600; }\n"
                "</style>\n</head>\n<body>\n"
                "<h2>AlphaNumeric Pattern Series Export</h2>\n"
                f"<div class='meta'>{meta_html}</div>\n"
                "<table>\n<thead><tr><th>#</th><th>Sequence</th><th>Formatted Expression</th></tr></thead>\n<tbody>\n"
            )
        elif fmt_clean == "txt":
            for hdr_line in txt_header_lines:
                fh.write(hdr_line + "\n")
            fh.write("Sequence\tFormatted Expression\n")
            fh.write("=" * 100 + "\n")
        return fh, writer

    def _close_part(fh):
        if fmt_clean == "sql":
            fh.write("COMMIT;\n")
        elif fmt_clean == "html":
            fh.write("</tbody>\n</table>\n</body>\n</html>\n")
        fh.close()

    fh, writer = _open_new_part()
    buf_rows: List[Tuple[str, str]] = []
    buf_lines: List[str] = []

    def _flush_buffers():
        if fmt_clean == "csv" and buf_rows and writer is not None:
            writer.writerows(buf_rows)
            buf_rows.clear()
        elif buf_lines:
            fh.write("\n".join(buf_lines) + "\n")
            buf_lines.clear()

    try:
        for entry_num, seq, expr in entries_iter:
            if is_cancelled and is_cancelled():
                was_cancelled = True
                break
            if fmt_clean == "csv":
                buf_rows.append((seq, expr))
                if len(buf_rows) >= 4096:
                    _flush_buffers()
            elif fmt_clean == "jsonl":
                buf_lines.append(
                    dumps({"entry": entry_num, "sequence": seq, "expression": expr}, ensure_ascii=False)
                )
                if len(buf_lines) >= 4096:
                    _flush_buffers()
            elif fmt_clean == "sql":
                buf_lines.append(
                    f"INSERT INTO exported_series (entry_number, sequence_code, formatted_expression) "
                    f"VALUES ({int(entry_num)}, {_sql_quote(seq)}, {_sql_quote(expr)});"
                )
                if len(buf_lines) >= 4096:
                    _flush_buffers()
            elif fmt_clean == "html":
                buf_lines.append(
                    f"<tr><td>{int(entry_num):,}</td><td class='code'>{esc(str(seq))}</td><td>{esc(str(expr))}</td></tr>"
                )
                if len(buf_lines) >= 2048:
                    _flush_buffers()
            else:
                buf_lines.append(f"{seq}\t{expr}")
                if len(buf_lines) >= 4096:
                    _flush_buffers()

            written += 1
            part_rows += 1
            if progress_cb and (written % step == 0 or written == total):
                progress_cb(written, total)

            if max_rows > 0 and part_rows >= max_rows and written < total:
                if is_cancelled and is_cancelled():
                    was_cancelled = True
                    break
                _flush_buffers()
                _close_part(fh)
                part_idx += 1
                fh, writer = _open_new_part()

        if not was_cancelled:
            _flush_buffers()
    finally:
        try:
            _close_part(fh)
        except Exception:
            pass

    if not was_cancelled and write_sha256:
        write_export_sha256_manifest(file_path, part_paths)

    primary_path = part_paths[0] if part_paths else file_path
    return written, primary_path, part_paths, was_cancelled
