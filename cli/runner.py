"""
Headless Command-Line Interface & Pipeline Runner for AlphaNumeric Pattern Series Generator.

Designed with zero Qt/GUI imports so `main.py --cli ...` or `main.py <subcommand>` executes cleanly
in headless servers, CI/CD jobs, Windows Task Scheduler, Linux cron, or macOS Terminal.
"""

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional, Sequence

from core.exporter import SUPPORTED_EXPORT_FORMATS, stream_entries_export
from core.expression_formatter import format_expression, validate_expression_template
from core.sequence_generator import (
    PROGRESSION_MODES,
    compute_code_distance,
    generate_sequence_codes,
    lookup_code_at_offset,
    parse_large_count,
    validate_progression_mode,
)
from core.version import APP_NAME, APP_VERSION


CLI_SUBCOMMANDS = {"generate", "lookup", "export", "audit", "pipeline"}


def build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="AlphaNumericPatternSeries",
        description=f"{APP_NAME} v{APP_VERSION} — Headless CLI & Batch Pipeline Engine",
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Run in headless CLI mode without launching the Qt GUI.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{APP_NAME} v{APP_VERSION}",
    )

    sub = parser.add_subparsers(dest="command", help="Available CLI subcommands")

    # 1. generate
    p_gen = sub.add_parser("generate", help="Generate a series and optionally persist/preview it")
    p_gen.add_argument("--start", required=True, help="Starting code or mask (e.g. A1JAVRIP, NODE-{A:2}-{N:4})")
    p_gen.add_argument("--count", required=True, help="Entry count (digits, 1T, 1.0e+121)")
    p_gen.add_argument("--mode", default="alpha_bijective", choices=[m[0] for m in PROGRESSION_MODES])
    p_gen.add_argument("--stride", type=int, default=1)
    p_gen.add_argument("--alphabet", default=None, help="Optional custom alphabet for custom_alphabet mode")
    p_gen.add_argument("--template", default=None, help="Custom expression template containing {CODE}")
    p_gen.add_argument("--mantra", default="", help="Optional Mantra or document text")
    p_gen.add_argument("--db", default=None, help="SQLite database path (default user AppData DB)")
    p_gen.add_argument("--save", action="store_true", help="Save generated batch into SQLite database")
    p_gen.add_argument("--tag", default="", help="Optional batch tag when --save is set")
    p_gen.add_argument("--preview", type=int, default=5, help="Print up to N trailing entries (default: 5)")
    p_gen.add_argument("--json", action="store_true", help="Emit structured JSON output")

    # 2. lookup
    p_lkp = sub.add_parser("lookup", help="Compute exact offset delta between start and target codes")
    p_lkp.add_argument("--start", required=True, help="Starting code or mask")
    p_lkp.add_argument("--target", required=True, help="Target sequence code")
    p_lkp.add_argument("--mode", default="alpha_bijective", choices=[m[0] for m in PROGRESSION_MODES])
    p_lkp.add_argument("--stride", type=int, default=1)
    p_lkp.add_argument("--alphabet", default=None)
    p_lkp.add_argument("--json", action="store_true")

    # 3. export
    p_exp = sub.add_parser("export", help="Stream a generated series or saved DB batch directly to disk")
    p_exp.add_argument("--db", default=None, help="SQLite database path")
    p_exp.add_argument("--batch-id", type=int, default=None, help="Existing batch ID to export")
    p_exp.add_argument("--start", default=None, help="Starting code/mask when exporting without --batch-id")
    p_exp.add_argument("--count", default="100", help="Entry count when exporting without --batch-id")
    p_exp.add_argument("--mode", default="alpha_bijective", choices=[m[0] for m in PROGRESSION_MODES])
    p_exp.add_argument("--stride", type=int, default=1)
    p_exp.add_argument("--range", dest="slice_range", default="", help="Optional 1-based slice start..end (e.g. 1..5000)")
    p_exp.add_argument("--format", dest="fmt", default="csv", choices=list(SUPPORTED_EXPORT_FORMATS))
    p_exp.add_argument("--out", required=True, help="Destination output file path")
    p_exp.add_argument("--template", default=None)
    p_exp.add_argument("--mantra", default="")
    p_exp.add_argument("--gzip", action="store_true", help="Compress output with .gz")
    p_exp.add_argument("--split", type=int, default=0, help="Split output every N rows (0 = single file)")
    p_exp.add_argument("--sha256", action="store_true", help="Write .sha256 verification manifest")
    p_exp.add_argument("--json", action="store_true")

    # 4. audit
    p_aud = sub.add_parser("audit", help="Run continuity audit and SQLite integrity check on database")
    p_aud.add_argument("--db", default=None)
    p_aud.add_argument("--integrity", action="store_true", help="Also run PRAGMA integrity_check")
    p_aud.add_argument("--json", action="store_true")

    # 5. pipeline
    p_pip = sub.add_parser("pipeline", help="Execute a JSON batch automation pipeline (.apspipeline.json)")
    p_pip.add_argument("config", help="Path to JSON pipeline definition")
    p_pip.add_argument("--db", default=None, help="Override SQLite database path")
    p_pip.add_argument("--json", action="store_true")

    return parser


def _parse_slice_range(spec: str, max_count: int) -> tuple[int, int]:
    cleaned = (spec or "").strip()
    if not cleaned:
        return 1, max_count
    if ".." in cleaned:
        a_str, b_str = cleaned.split("..", 1)
    elif "-" in cleaned:
        a_str, b_str = cleaned.split("-", 1)
    else:
        k = parse_large_count(cleaned)
        return 1, min(max_count, k)
    k1 = max(1, parse_large_count(a_str))
    k2 = min(max_count, parse_large_count(b_str))
    if k2 < k1:
        raise ValueError(f"Invalid slice range '{spec}': end ({k2}) < start ({k1}).")
    return k1, k2


def _iter_generated_slice(
    start_val: str,
    start_k: int,
    end_k: int,
    mode: str,
    stride: int,
    template: Optional[str],
    mantra: str,
    alphabet: Optional[str] = None,
):
    for k in range(start_k, end_k + 1):
        seq, src, expr = lookup_code_at_offset(
            start_val,
            k,
            template=template,
            mode=mode,
            stride=stride,
            mantra=mantra,
            alphabet=alphabet,
        )
        yield k, seq, expr


def _emit(payload: Dict[str, Any], as_json: bool, text_lines: List[str]) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, default=str))
    else:
        for line in text_lines:
            print(line)


def _handle_generate(args) -> int:
    from database.database_manager import DatabaseManager

    count = parse_large_count(args.count)
    mode = validate_progression_mode(args.mode)
    stride = max(1, int(args.stride))
    tmpl = validate_expression_template(args.template) if args.template else None

    codes = generate_sequence_codes(
        args.start,
        count,
        mode=mode,
        stride=stride,
        alphabet=args.alphabet,
    )
    first_seq = codes[1]
    last_seq = codes[-1]
    preview_n = max(0, min(int(args.preview), min(count, 50)))
    preview_rows = []
    start_idx = max(1, count - preview_n + 1)
    for k in range(start_idx, count + 1):
        prev_code = codes[k - 1]
        seq_code = codes[k]
        preview_rows.append(
            {
                "entry": k,
                "sequence": seq_code,
                "expression": format_expression(
                    prev_code, template=tmpl, entry_index=k, stride=stride, mantra=args.mantra
                ),
            }
        )

    batch_id = None
    if args.save:
        db = DatabaseManager(db_path=args.db)
        batch_id = db.save_batch(
            starting_code=args.start,
            requested_entries=count,
            first_sequence=first_seq,
            last_sequence=last_seq,
            mantra_text=args.mantra,
            progression_mode=mode,
            stride=stride,
        )
        if args.tag and hasattr(db, "add_tag_to_batch"):
            db.add_tag_to_batch(batch_id, args.tag)

    payload = {
        "status": "ok",
        "starting_code": args.start,
        "count": count,
        "mode": mode,
        "stride": stride,
        "first_sequence": first_seq,
        "last_sequence": last_seq,
        "batch_id": batch_id,
        "preview": preview_rows,
    }
    lines = [
        f"Start: {args.start} | Count: {count:,} | Mode: {mode} (stride {stride})",
        f"First: {first_seq} | Last: {last_seq}" + (f" | Saved Batch #{batch_id}" if batch_id else ""),
    ]
    for r in preview_rows:
        lines.append(f"  #{r['entry']}: {r['sequence']} -> {r['expression']}")
    _emit(payload, args.json, lines)
    return 0


def _handle_lookup(args) -> int:
    res = compute_code_distance(
        args.start,
        args.target,
        mode=args.mode,
        stride=args.stride,
        alphabet=args.alphabet,
    )
    lines = [
        f"Start: {args.start} -> Target: {args.target} ({res['mode']}, stride={res['stride']})",
        f"Raw Step Delta: {res['raw_delta']:,} | Entry Index: #{res['entry_index']:,} | Stride Aligned: {res['exact_on_stride']}",
    ]
    _emit({"status": "ok", **res}, args.json, lines)
    return 0


def _handle_export(args) -> int:
    from database.database_manager import DatabaseManager

    tmpl = validate_expression_template(args.template) if args.template else None
    if args.batch_id is not None:
        db = DatabaseManager(db_path=args.db)
        batch = db.get_batch_by_id(args.batch_id)
        if not batch:
            raise ValueError(f"Batch #{args.batch_id} not found in database.")
        total = int(batch["requested_entries"])
        k1, k2 = _parse_slice_range(args.slice_range, total)
        entries_iter = db.iter_batch_entries(args.batch_id, start_k=k1, end_k=k2, template=tmpl)
        hdr = [f"Batch #{args.batch_id} - Starting Value: {batch.get('starting_code', '')} (Range {k1:,}..{k2:,})"]
    else:
        if not args.start:
            raise ValueError("Either --batch-id or --start is required for export.")
        total = parse_large_count(args.count)
        mode = validate_progression_mode(args.mode)
        stride = max(1, int(args.stride))
        k1, k2 = _parse_slice_range(args.slice_range, total)
        entries_iter = _iter_generated_slice(
            args.start, k1, k2, mode=mode, stride=stride, template=tmpl, mantra=args.mantra
        )
        hdr = [
            f"AlphaNumeric Pattern Series - Starting Value: {args.start}",
            f"Range: {k1:,}..{k2:,} ({mode}, stride={stride})",
        ]

    slice_total = max(0, k2 - k1 + 1)
    written, primary_path, part_paths, _ = stream_entries_export(
        entries_iter=entries_iter,
        total=slice_total,
        file_path=args.out,
        fmt=args.fmt,
        txt_header_lines=hdr,
        compress_gzip=args.gzip,
        split_max_rows=args.split,
        write_sha256=args.sha256,
    )
    payload = {
        "status": "ok",
        "written": written,
        "format": args.fmt,
        "primary_path": primary_path,
        "files": part_paths,
    }
    _emit(payload, args.json, [f"Exported {written:,} entries ({args.fmt}) -> {primary_path}"])
    return 0


def _handle_audit(args) -> int:
    from database.database_manager import DatabaseManager

    db = DatabaseManager(db_path=args.db)
    audit_res = db.audit_chain_continuity()
    integrity_msg = None
    if args.integrity:
        with db.connection_scope() as conn:
            row = conn.execute("PRAGMA integrity_check;").fetchone()
            integrity_msg = row[0] if row else "ok"
    payload = {
        "status": "ok",
        "audit": audit_res,
        "integrity_check": integrity_msg,
    }
    lines = [
        f"Chain Continuity Audit: {audit_res.get('total_batches', 0)} batches, "
        f"{len(audit_res.get('chain_breaks', []))} discontinuity(ies), "
        f"{len(audit_res.get('math_errors', []))} math error(s)",
    ]
    if integrity_msg is not None:
        lines.append(f"SQLite PRAGMA integrity_check: {integrity_msg}")
    _emit(payload, args.json, lines)
    return 0


def _handle_pipeline(args) -> int:
    with open(args.config, "r", encoding="utf-8") as fh:
        spec = json.load(fh)
    jobs = spec.get("jobs") or []
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("Pipeline JSON must contain a non-empty 'jobs' list.")
    results: List[Dict[str, Any]] = []
    for idx, job in enumerate(jobs, start=1):
        start_val = str(job["start"])
        count = parse_large_count(str(job["count"]))
        mode = validate_progression_mode(job.get("mode", "alpha_bijective"))
        stride = max(1, int(job.get("stride", 1)))
        mantra = str(job.get("mantra", ""))
        tmpl = validate_expression_template(job["template"]) if job.get("template") else None
        codes = generate_sequence_codes(start_val, count, mode=mode, stride=stride)
        saved_id = None
        if job.get("save"):
            from database.database_manager import DatabaseManager

            db = DatabaseManager(db_path=args.db or spec.get("db_path"))
            saved_id = db.save_batch(
                starting_code=start_val,
                requested_entries=count,
                first_sequence=codes[1],
                last_sequence=codes[-1],
                mantra_text=mantra,
                progression_mode=mode,
                stride=stride,
            )
            if job.get("tag") and hasattr(db, "add_tag_to_batch"):
                db.add_tag_to_batch(saved_id, str(job["tag"]))
        exported_path = None
        if job.get("export_path"):
            fmt = str(job.get("export_format", "csv")).lower()
            entries_iter = _iter_generated_slice(
                start_val, 1, count, mode=mode, stride=stride, template=tmpl, mantra=mantra
            )
            _, exported_path, _, _ = stream_entries_export(
                entries_iter=entries_iter,
                total=count,
                file_path=str(job["export_path"]),
                fmt=fmt,
                txt_header_lines=[f"Pipeline Job #{idx} - {start_val} ({count:,})"],
                compress_gzip=bool(job.get("gzip", False)),
                split_max_rows=int(job.get("split", 0) or 0),
                write_sha256=bool(job.get("sha256", False)),
            )
        results.append(
            {
                "job_index": idx,
                "start": start_val,
                "count": count,
                "last_sequence": codes[-1],
                "saved_batch_id": saved_id,
                "exported_path": exported_path,
            }
        )
    lines = [
        f"Pipeline completed {len(results)} job(s): "
        + ", ".join(f"#{r['job_index']}->{r['last_sequence']}" for r in results)
    ]
    _emit({"status": "ok", "jobs": results}, args.json, lines)
    return 0


def should_run_cli(argv: Sequence[str]) -> bool:
    if not argv:
        return False
    first = argv[0].strip()
    if "--cli" in argv or "-h" in argv or "--help" in argv or "--version" in argv:
        return True
    return first in CLI_SUBCOMMANDS


def run_cli(argv: Optional[Sequence[str]] = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    cleaned = [tok for tok in raw_argv if tok != "--cli"]
    parser = build_cli_parser()
    args = parser.parse_args(cleaned)
    if not args.command:
        parser.print_help()
        return 0
    handlers = {
        "generate": _handle_generate,
        "lookup": _handle_lookup,
        "export": _handle_export,
        "audit": _handle_audit,
        "pipeline": _handle_pipeline,
    }
    try:
        return handlers[args.command](args)
    except Exception as exc:
        if getattr(args, "json", False):
            print(json.dumps({"status": "error", "error": str(exc)}, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1
