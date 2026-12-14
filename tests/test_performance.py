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


def test_limit_supports_up_to_1_billion():
    """
    Verify sequence generator limit supports up to 1,000,000,000 entries (1 billion).
    """
    import pytest
    from core.sequence_generator import MAX_ENTRIES_LIMIT, number_to_letters, letters_to_number

    assert MAX_ENTRIES_LIMIT == 1_000_000_000

    # Over 1 Billion raises ValueError immediately
    with pytest.raises(ValueError, match="cannot exceed 1,000,000,000"):
        generate_sequence_codes("A1A", 1_000_000_001)

    # Bijective base-26 calculation at 1 billionth position
    start_num = letters_to_number("A")
    billionth_letters = number_to_letters(start_num + 1_000_000_000)
    assert billionth_letters == "CFDGSXM"
    assert letters_to_number(billionth_letters) == start_num + 1_000_000_000

    # Virtual sequence instant generation test
    t0 = time.perf_counter()
    codes = generate_sequence_codes("A1A", 1_000_000_000)
    t_elapsed = time.perf_counter() - t0
    assert len(codes) == 1_000_000_001
    assert codes[0] == "A1A"
    assert codes[1] == "A1B"
    assert codes[-1] == "A1CFDGSXM"
    assert t_elapsed < 0.1, f"1 billion virtual generation took {t_elapsed:.4f}s"

    # Virtual table model display test
    model = SpreadsheetTableModel()
    model.set_codes(codes)
    assert model.totalRowCount() == 1_000_000_000
    assert model.rowCount() == 50  # Latest 50 entries
    seq0, expr0 = model.get_row(0)
    assert seq0 == "A1CFDGSXM"
    assert "A1CFDGSXL" in expr0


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
