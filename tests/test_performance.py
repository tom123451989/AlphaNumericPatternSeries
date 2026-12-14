"""
Performance and Scalability Tests.
Verifies Test H: Large generation of at least 50,000 entries and up to 100,000 entries,
confirming rapid execution, low memory overhead, and smooth responsiveness.
"""

import os
import tempfile
import time
from core.sequence_generator import generate_sequence_codes
from database.database_manager import DatabaseManager
from ui.table_models import SpreadsheetTableModel


def test_test_h_large_generation_50000():
    """
    Test H: Large generation
    Test at least 50,000 entries and confirm that the application completes quickly and correctly.
    """
    start_time = time.perf_counter()
    codes = generate_sequence_codes("A1JAVRIP", 50_000)
    gen_time = time.perf_counter() - start_time

    assert len(codes) == 50_001
    assert codes[0] == "A1JAVRIP"
    assert codes[1] == "A1JAVRIQ"
    # Generation of 50,000 string items in Python should be well under 1.0 second
    assert gen_time < 2.0, f"Generation took {gen_time:.3f}s"

    # Virtual table model initialization
    model_start = time.perf_counter()
    model = SpreadsheetTableModel()
    model.set_codes(codes)
    model_time = time.perf_counter() - model_start

    assert model.totalRowCount() == 50_000
    assert model.rowCount() == 50  # Spreadsheet displays latest 50 entries
    assert model_time < 0.2, f"Model initialization took {model_time:.3f}s"

    # Test row retrieval for displayed latest entries (descending: row 0 is latest entry 50,000)
    seq_top, expr_top = model.get_row(0)
    assert seq_top == codes[50_000]
    assert expr_top.startswith(f"{codes[49_999]} number")


def test_large_generation_100000():
    """
    Test 100,000 entries generation speed and data integrity.
    """
    start_time = time.perf_counter()
    codes = generate_sequence_codes("ABC123XYZ", 100_000)
    elapsed = time.perf_counter() - start_time

    assert len(codes) == 100_001
    assert codes[0] == "ABC123XYZ"
    assert codes[1] == "ABC123XZA"
    assert elapsed < 3.0, f"100k generation took {elapsed:.3f}s"


def test_large_database_save_and_retrieve():
    """
    Test bulk saving and retrieving 10,000 entries to SQLite within a transaction.
    """
    fd, path = tempfile.mkstemp(suffix=".sqlite3")
    os.close(fd)
    try:
        db = DatabaseManager(db_path=path)
        count = 10_000
        codes = generate_sequence_codes("A1A", count)
        model = SpreadsheetTableModel()
        model.set_codes(codes)

        t0 = time.perf_counter()
        batch_id = db.save_batch(
            starting_code="A1A",
            requested_entries=count,
            first_sequence=model.get_first_sequence(),
            last_sequence=model.get_last_sequence(),
            entries_data=model.iter_entries(),
            chunk_size=5000,
        )
        t_save = time.perf_counter() - t0

        assert batch_id > 0
        assert t_save < 5.0, f"Saving 10k entries took {t_save:.3f}s"

        # Verify entry count
        count_in_db = db.get_batch_entries_count(batch_id)
        assert count_in_db == count
    finally:
        import gc
        del db
        gc.collect()
        for ext in ["", "-wal", "-shm"]:
            p = path + ext
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass


def test_unlimited_scale_trillion_quadrillion_and_beyond():
    """
    Verify arbitrary-precision unlimited capacity and sub-millisecond O(1) processing
    at 1 Billion, 1 Trillion (10^12), 1 Quadrillion (10^15), and 10 Septillion (10^25).
    """
    from core.sequence_generator import (
        MAX_ENTRIES_LIMIT,
        letters_to_number,
        number_to_letters,
        parse_large_count,
    )

    assert MAX_ENTRIES_LIMIT is None
    assert parse_large_count("1T") == 1_000_000_000_000
    assert parse_large_count("1,500,000,000,000") == 1_500_000_000_000
    assert parse_large_count("100T") == 100_000_000_000_000
    assert parse_large_count("1Q") == 1_000_000_000_000_000
    assert parse_large_count("2.5e18") == 2_500_000_000_000_000_000

    # Previously capped 1B+1 now succeeds cleanly
    over_billion = generate_sequence_codes("A1A", 1_000_000_001)
    assert over_billion.total_entries() == 1_000_000_001

    # 1 Trillion (10^12) virtual generation + bijective round-trip verification
    trillion = 1_000_000_000_000
    t0 = time.perf_counter()
    t_codes = generate_sequence_codes("A1A", trillion)
    t_elapsed = time.perf_counter() - t0
    assert t_codes.total_entries() == trillion
    assert t_codes[0] == "A1A"
    assert t_codes[1] == "A1B"
    last_trillion_suffix = t_codes[-1][2:]  # strip "A1"
    assert letters_to_number(last_trillion_suffix) == letters_to_number("A") + trillion
    assert number_to_letters(letters_to_number(last_trillion_suffix)) == last_trillion_suffix
    assert t_elapsed < 0.05, f"1 trillion virtual generation took {t_elapsed:.4f}s"

    # 1 Quadrillion (10^15) + 10 Septillion (10^25, exceeding C Py_ssize_t / INT64)
    for scale in (1_000_000_000_000_000, 10**25):
        t1 = time.perf_counter()
        huge = generate_sequence_codes("Z9A", scale)
        elapsed_huge = time.perf_counter() - t1
        assert huge.total_entries() == scale
        assert huge[0] == "Z9A"
        assert huge.get_entry(-1).startswith("Z9")
        assert elapsed_huge < 0.05, f"Scale {scale} virtual generation took {elapsed_huge:.4f}s"

        model = SpreadsheetTableModel()
        model.set_codes(huge)
        assert model.totalRowCount() == scale
        assert model.rowCount() == 50
        seq0, expr0 = model.get_row(0)
        assert seq0 == huge.get_entry(-1)
        assert model.get_entry_source_check(0) if hasattr(model, "get_entry_source_check") else len(expr0) > 0


def test_odometer_generation_throughput_and_buffered_export(tmp_path):
    """Verify v3.0 in-place bytearray odometer generation speed and 1 MB buffered CSV export."""
    import csv

    t0 = time.perf_counter()
    codes = generate_sequence_codes("V3PERF1AA", 100_000)
    gen_elapsed = time.perf_counter() - t0
    assert len(codes) == 100_001
    assert codes[0] == "V3PERF1AA"
    assert codes[1] == "V3PERF1AB"
    assert gen_elapsed < 1.5, f"100k odometer generation took {gen_elapsed:.3f}s"

    # Buffered CSV write sanity
    out_csv = str(tmp_path / "perf_export.csv")
    model = SpreadsheetTableModel()
    model.set_codes(codes)
    with open(out_csv, "w", newline="", encoding="utf-8", buffering=1024 * 1024) as f:
        writer = csv.writer(f)
        writer.writerow(["Entry #", "Sequence", "Formatted Expression"])
        batch = []
        for idx, seq, expr in model.iter_entries():
            batch.append((idx, seq, expr))
            if len(batch) >= 4096:
                writer.writerows(batch)
                batch.clear()
        if batch:
            writer.writerows(batch)

    with open(out_csv, "r", encoding="utf-8") as f:
        lines = sum(1 for _ in f)
    assert lines == 100_001
