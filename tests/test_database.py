"""
Unit tests for SQLite Database Integration.
Verifies Test F (persistence across reconnects), Test G (independent batches),
transactions, rollback on error, cascade deletion, search, and filtering.
"""

import os
import tempfile
import gc
import pytest
from core.expression_formatter import format_expression
from core.sequence_generator import generate_sequence_codes
from database.database_manager import DatabaseManager
from ui.table_models import SpreadsheetTableModel


@pytest.fixture
def temp_db():
    fd, path = tempfile.mkstemp(suffix=".sqlite3")
    os.close(fd)
    db = DatabaseManager(db_path=path)
    yield db
    del db
    gc.collect()
    for ext in ["", "-wal", "-shm"]:
        p = path + ext
        if os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                pass


def test_test_f_database_persistence_1000_entries(temp_db):
    """
    Test F: Database
    Generate 1,000 entries, save them, close the application, reopen it,
    and verify that all 1,000 entries and expressions are still present.
    """
    start_value = "A1JAVRIP"
    count = 1000
    codes = generate_sequence_codes(start_value, count)

    model = SpreadsheetTableModel()
    model.set_codes(codes)

    first_seq = model.get_first_sequence()
    last_seq = model.get_last_sequence()

    # Save to database
    batch_id = temp_db.save_batch(
        starting_code=start_value,
        requested_entries=count,
        first_sequence=first_seq,
        last_sequence=last_seq,
        entries_data=model.iter_entries(),
    )
    assert batch_id > 0

    # Simulate closing and reopening application by creating a brand-new DatabaseManager instance
    db_path = temp_db.db_path
    reopened_db = DatabaseManager(db_path=db_path)

    # Verify batch record
    batch = reopened_db.get_batch_by_id(batch_id)
    assert batch is not None
    assert batch["id"] == batch_id
    assert batch["starting_code"] == start_value
    assert batch["requested_entries"] == 1000
    assert batch["first_sequence"] == first_seq
    assert batch["last_sequence"] == last_seq

    # Verify all 1,000 entries
    entries = reopened_db.get_batch_entries(batch_id)
    assert len(entries) == 1000

    # Verify first entry
    assert entries[0]["entry_number"] == 1
    assert entries[0]["sequence_code"] == "A1JAVRIQ"
    assert entries[0]["formatted_expression"] == format_expression("A1JAVRIP")

    # Verify last entry
    assert entries[-1]["entry_number"] == 1000
    assert entries[-1]["sequence_code"] == last_seq
    assert entries[-1]["formatted_expression"] == format_expression(codes[-2])


def test_test_g_multiple_batches(temp_db):
    """
    Test G: Multiple batches
    Generate and save two different series. Verify that both batches remain available independently.
    """
    # Series 1
    codes_1 = generate_sequence_codes("A1A", 10)
    model_1 = SpreadsheetTableModel()
    model_1.set_codes(codes_1)
    batch_1_id = temp_db.save_batch(
        starting_code="A1A",
        requested_entries=10,
        first_sequence=model_1.get_first_sequence(),
        last_sequence=model_1.get_last_sequence(),
        entries_data=model_1.iter_entries(),
    )

    # Series 2
    codes_2 = generate_sequence_codes("ABC123XYZ", 20)
    model_2 = SpreadsheetTableModel()
    model_2.set_codes(codes_2)
    batch_2_id = temp_db.save_batch(
        starting_code="ABC123XYZ",
        requested_entries=20,
        first_sequence=model_2.get_first_sequence(),
        last_sequence=model_2.get_last_sequence(),
        entries_data=model_2.iter_entries(),
    )

    assert batch_1_id != batch_2_id

    # Retrieve all batches
    batches = temp_db.get_batches()
    assert len(batches) == 2

    # Verify batch 1 independent data
    b1_entries = temp_db.get_batch_entries(batch_1_id)
    assert len(b1_entries) == 10
    assert b1_entries[0]["sequence_code"] == "A1B"

    # Verify batch 2 independent data
    b2_entries = temp_db.get_batch_entries(batch_2_id)
    assert len(b2_entries) == 20
    assert b2_entries[0]["sequence_code"] == "ABC123XZA"


def test_cascade_delete(temp_db):
    """
    Verify deleting a batch cascades and removes its entries.
    """
    codes = generate_sequence_codes("A1Z", 15)
    model = SpreadsheetTableModel()
    model.set_codes(codes)
    batch_id = temp_db.save_batch(
        starting_code="A1Z",
        requested_entries=15,
        first_sequence=model.get_first_sequence(),
        last_sequence=model.get_last_sequence(),
        entries_data=model.iter_entries(),
    )

    assert temp_db.get_batch_entries_count(batch_id) == 15

    # Delete batch
    deleted = temp_db.delete_batch(batch_id)
    assert deleted is True

    # Batch should no longer exist
    assert temp_db.get_batch_by_id(batch_id) is None
    # Entries should also be completely removed via CASCADE
    assert temp_db.get_batch_entries_count(batch_id) == 0


def test_transaction_rollback(temp_db):
    """
    Verify transaction rollback when entries insertion raises an error.
    """
    def bad_generator():
        yield (1, "A1B", "Expr 1")
        yield (2, "A1C", "Expr 2")
        raise RuntimeError("Simulated database failure during save")

    with pytest.raises(RuntimeError):
        temp_db.save_batch(
            starting_code="FAIL_TEST",
            requested_entries=10,
            first_sequence="A1B",
            last_sequence="A1K",
            entries_data=bad_generator(),
        )

    # Ensure no orphan batches or entries exist
    batches = temp_db.get_batches(search_term="FAIL_TEST")
    assert len(batches) == 0


def test_search_and_filters(temp_db):
    """
    Verify search and starting_code filtering.
    """
    for code, count in [("A1A", 5), ("A1Z", 10), ("B2B", 15)]:
        codes = generate_sequence_codes(code, count)
        model = SpreadsheetTableModel()
        model.set_codes(codes)
        temp_db.save_batch(
            starting_code=code,
            requested_entries=count,
            first_sequence=model.get_first_sequence(),
            last_sequence=model.get_last_sequence(),
            entries_data=model.iter_entries(),
        )

    assert len(temp_db.get_batches()) == 3
    assert len(temp_db.get_batches(starting_code_filter="A1A")) == 1
    assert len(temp_db.get_batches(search_term="B2B")) == 1
    assert len(temp_db.get_distinct_starting_codes()) == 3


def test_backup_and_validation(temp_db):
    """
    Verify full database backup creation and schema/integrity validation.
    """
    # Create sample batch
    codes = generate_sequence_codes("A1JAVRIP", 20)
    model = SpreadsheetTableModel()
    model.set_codes(codes)
    temp_db.save_batch(
        starting_code="A1JAVRIP",
        requested_entries=20,
        first_sequence=model.get_first_sequence(),
        last_sequence=model.get_last_sequence(),
        entries_data=model.iter_entries(),
        mantra_text="Test Mantra Text 123",
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        backup_file = os.path.join(tmpdir, "backup_output.sqlite3")

        # Perform backup
        success = temp_db.backup_database(backup_file)
        assert success is True
        assert os.path.isfile(backup_file)
        assert os.path.getsize(backup_file) > 0

        # Validate the backup file
        is_valid, err_msg, info = DatabaseManager.validate_database_file(backup_file)
        assert is_valid is True
        assert err_msg == ""
        assert info["batches_count"] == 1
        assert info["entries_count"] == 20
        assert "A1JAVRIP" in info["starting_codes"]

        # Validate non-existent file
        is_valid, err_msg, _ = DatabaseManager.validate_database_file("non_existent_file.sqlite3")
        assert is_valid is False
        assert "does not exist" in err_msg

        # Validate empty file
        empty_file = os.path.join(tmpdir, "empty.sqlite3")
        with open(empty_file, "wb") as f:
            pass
        is_valid, err_msg, _ = DatabaseManager.validate_database_file(empty_file)
        assert is_valid is False
        assert "empty" in err_msg


def test_restore_database(temp_db):
    """
    Verify restoring active database from a backup file with automated safety backup.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create DB 1 with Batch A
        db1_path = os.path.join(tmpdir, "db1.sqlite3")
        db1 = DatabaseManager(db1_path)
        codes1 = generate_sequence_codes("RESTORE_A", 15)
        m1 = SpreadsheetTableModel()
        m1.set_codes(codes1)
        db1.save_batch("RESTORE_A", 15, m1.get_first_sequence(), m1.get_last_sequence(), m1.iter_entries())

        backup_file = os.path.join(tmpdir, "db1_backup.sqlite3")
        db1.backup_database(backup_file)

        # Create DB 2 with Batch B
        db2_path = os.path.join(tmpdir, "db2.sqlite3")
        db2 = DatabaseManager(db2_path)
        codes2 = generate_sequence_codes("ORIGINAL_B", 10)
        m2 = SpreadsheetTableModel()
        m2.set_codes(codes2)
        db2.save_batch("ORIGINAL_B", 10, m2.get_first_sequence(), m2.get_last_sequence(), m2.iter_entries())
        assert len(db2.get_batches()) == 1

        # Restore DB 1 backup into DB 2
        ok, msg, safety_path = db2.restore_database(backup_file, create_safety_backup=True)
        assert ok is True
        assert safety_path is not None
        assert os.path.isfile(safety_path)

        # Verify DB 2 now contains Batch A
        batches = db2.get_batches()
        assert len(batches) == 1
        assert batches[0]["starting_code"] == "RESTORE_A"
        assert batches[0]["requested_entries"] == 15


def test_merge_database(temp_db):
    """
    Verify merging batches from an external database into the current database without data loss.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        # Source DB
        src_path = os.path.join(tmpdir, "src.sqlite3")
        src_db = DatabaseManager(src_path)
        codes_src = generate_sequence_codes("SOURCE_SRC", 25)
        m_src = SpreadsheetTableModel()
        m_src.set_codes(codes_src)
        src_db.save_batch("SOURCE_SRC", 25, m_src.get_first_sequence(), m_src.get_last_sequence(), m_src.iter_entries())

        # Target DB already has an existing batch
        target_path = os.path.join(tmpdir, "target.sqlite3")
        target_db = DatabaseManager(target_path)
        codes_target = generate_sequence_codes("TARGET_INIT", 10)
        m_target = SpreadsheetTableModel()
        m_target.set_codes(codes_target)
        target_db.save_batch("TARGET_INIT", 10, m_target.get_first_sequence(), m_target.get_last_sequence(), m_target.iter_entries())

        assert len(target_db.get_batches()) == 1

        # Merge src into target
        b_imp, e_imp = target_db.merge_database(src_path)
        assert b_imp == 1
        assert e_imp == 25

        # Target now has 2 batches and 35 total entries
        batches = target_db.get_batches()
        assert len(batches) == 2
        codes = [b["starting_code"] for b in batches]
        assert "SOURCE_SRC" in codes
        assert "TARGET_INIT" in codes


def test_notes_persistence(temp_db):
    """
    Verify persistent user notes storage, retrieval, update timestamps, and clearing.
    """
    assert temp_db.get_notes() == ""
    assert temp_db.get_notes_updated_at() == ""

    test_note = "Project Alpha Note: Special Knuth Arrow sequence starting from A1JAVRIP."
    timestamp = temp_db.save_notes(test_note)
    assert timestamp != ""

    assert temp_db.get_notes() == test_note
    assert temp_db.get_notes_updated_at() == timestamp

    # Reopen DB to verify persistence across sessions
    reopened = DatabaseManager(temp_db.db_path)
    assert reopened.get_notes() == test_note
    assert reopened.get_notes_updated_at() == timestamp

    # Test clear notes
    temp_db.clear_notes()
    assert temp_db.get_notes() == ""


def test_get_latest_batch_and_load_batch_codes(temp_db):
    """
    Verify get_latest_batch returns the newest batch and load_batch_codes
    reconstructs the exact full codes list.
    """
    assert temp_db.get_latest_batch() is None
    assert temp_db.load_batch_codes(9999) is None

    # Save Batch 1 (A1A, 5 entries)
    c1 = generate_sequence_codes("A1A", 5)
    m1 = SpreadsheetTableModel()
    m1.set_codes(c1)
    b1_id = temp_db.save_batch("A1A", 5, m1.get_first_sequence(), m1.get_last_sequence(), m1.iter_entries())

    # Save Batch 2 (B2B, 10 entries)
    c2 = generate_sequence_codes("B2B", 10)
    m2 = SpreadsheetTableModel()
    m2.set_codes(c2)
    b2_id = temp_db.save_batch("B2B", 10, m2.get_first_sequence(), m2.get_last_sequence(), m2.iter_entries())

    latest = temp_db.get_latest_batch()
    assert latest is not None
    assert latest["id"] == b2_id
    assert latest["starting_code"] == "B2B"
    assert latest["requested_entries"] == 10

    loaded_codes = temp_db.load_batch_codes(b2_id)
    assert loaded_codes is not None
    assert len(loaded_codes) == 11
    assert loaded_codes[0] == "B2B"
    assert loaded_codes == c2


def test_shrink_and_vacuum_database(temp_db):
    """
    Verify shrink_and_vacuum_database purges legacy entries and shrinks database size.
    """
    # Insert a batch
    c = generate_sequence_codes("COMPACT_TEST", 50)
    m = SpreadsheetTableModel()
    m.set_codes(c)
    batch_id = temp_db.save_batch("COMPACT_TEST", 50, m.get_first_sequence(), m.get_last_sequence())

    # Artificially insert some legacy rows into generated_entries to simulate bloat
    with temp_db.connection_scope() as conn:
        cursor = conn.cursor()
        for i in range(100):
            cursor.execute(
                "INSERT INTO generated_entries (batch_id, entry_number, sequence_code, formatted_expression) "
                "VALUES (?, ?, ?, ?)",
                (batch_id, i + 1, f"CODE_{i}", f"EXPRESSION_{i} " * 20),
            )
        conn.commit()

    # Call shrink_and_vacuum_database
    ok, msg, before, after = temp_db.shrink_and_vacuum_database()
    assert ok is True
    assert after > 0

    # Ensure generated_entries is purged
    with temp_db.connection_scope() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM generated_entries;")
        assert cursor.fetchone()[0] == 0

    # Ensure batch is still fully functional
    assert temp_db.get_batch_by_id(batch_id) is not None
    assert temp_db.get_batch_entries_count(batch_id) == 50
    entries = temp_db.get_batch_entries(batch_id)
    assert len(entries) == 50


def test_batches_pagination_count_and_streaming_iter(temp_db):
    """
    Verify server-side batch pagination (limit/offset), batch counting,
    bounded distinct starting codes, and streaming iter_batch_entries.
    """
    for i in range(15):
        code = f"PAGE{i:02d}A"
        codes = generate_sequence_codes(code, 5)
        m = SpreadsheetTableModel()
        m.set_codes(codes)
        temp_db.save_batch(code, 5, m.get_first_sequence(), m.get_last_sequence())

    assert temp_db.get_batches_count() == 15
    assert temp_db.get_total_entries_count() == 75
    assert len(temp_db.get_distinct_starting_codes(limit=5)) == 5

    page1 = temp_db.get_batches(sort_by="date_desc", limit=6, offset=0)
    page2 = temp_db.get_batches(sort_by="date_desc", limit=6, offset=6)
    page3 = temp_db.get_batches(sort_by="date_desc", limit=6, offset=12)
    assert len(page1) == 6
    assert len(page2) == 6
    assert len(page3) == 3

    ids = [b["id"] for b in page1 + page2 + page3]
    assert len(set(ids)) == 15

    # Stream entries from a 1,000,000,000-entry virtual batch slice without RAM bloat
    b_id = temp_db.save_batch("BIG1A", 1_000_000_000, "BIG1B", "BIG1CFDGSXM")
    sliced = list(temp_db.iter_batch_entries(b_id, start_k=999_999_998, end_k=1_000_000_000))
    assert len(sliced) == 3
    assert sliced[0][0] == 999_999_998
    assert sliced[-1][0] == 1_000_000_000
    assert sliced[-1][1] == "BIG1CFDGSXM"


def test_mantra_deduplication_and_database_chunk_splitting(tmp_path):
    """
    Verify repeated mantra strings are deduplicated into `mantras` and
    `split_database_into_chunks` splits older batches into valid standalone chunk files
    without losing any batches, batch IDs, or mantra texts.
    """
    db_path = str(tmp_path / "split_test.sqlite3")
    db = DatabaseManager(db_path=db_path)

    long_mantra = "MANTRA-" + ("X" * 200)
    # Seed 1,600 batches
    with db.connection_scope() as conn:
        cur = conn.cursor()
        cur.execute("INSERT OR IGNORE INTO mantras (text) VALUES (?)", (long_mantra,))
        cur.execute("SELECT id FROM mantras WHERE text = ?", (long_mantra,))
        m_id = cur.fetchone()[0]
        cur.executemany(
            "INSERT INTO generation_batches (created_at, starting_code, requested_entries, first_sequence, last_sequence, mantra_text, mantra_id) "
            "VALUES (?, ?, ?, ?, ?, '', ?)",
            [
                ("2026-12-01 09:00:00", f"SPL{i:04d}A", 1000, f"SPL{i:04d}B", f"SPL{i:04d}AML", m_id)
                for i in range(1600)
            ],
        )
        conn.commit()

    assert db.get_batches_count() == 1600
    result = db.split_database_into_chunks(max_batches_per_chunk=500, max_mb_per_chunk=50, vacuum_after=True)
    assert result["chunks_created"] >= 2
    assert result["batches_moved"] == 1100
    assert result["active_remaining"] == 500

    shards = db.get_shards()
    assert len(shards) == result["chunks_created"]
    assert sum(s["batch_count"] for s in shards) + db.get_batches_count() == 1600

    # Verify oldest batch (#1) is cleanly retrievable across shards with intact mantra_text
    found = db.find_batch_in_any_shard(1)
    assert found is not None
    b1, shard_path = found
    assert b1["starting_code"] == "SPL0000A"
    assert b1["mantra_text"] == long_mantra
    assert os.path.isfile(shard_path)

    # Validate chunk file via validate_database_file
    ok, err, info = DatabaseManager.validate_database_file(shard_path)
    assert ok is True
    assert info["batches_count"] == shards[0]["batch_count"]

    # New save continues cleanly with batch ID > 1600
    new_id = db.save_batch("NEXT1A", 10, "NEXT1B", "NEXT1K", mantra_text=long_mantra)
    assert new_id == 1601
    assert db.get_batch_by_id(new_id)["mantra_text"] == long_mantra


def test_find_matching_batch_respects_mode_and_stride(temp_db):
    """
    Regression test: find_matching_batch must treat different progression_mode or stride
    as distinct even when starting_code, count=1, first_sequence, and last_sequence match.
    """
    b_id = temp_db.save_batch(
        "N01",
        1,
        "N02",
        "N02",
        mantra_text="",
        progression_mode="numeric_padded",
        stride=1,
    )
    assert (
        temp_db.find_matching_batch(
            "N01", 1, "N02", "N02", "", progression_mode="numeric_padded", stride=1
        )
        == b_id
    )
    assert (
        temp_db.find_matching_batch(
            "N01", 1, "N02", "N02", "", progression_mode="alphanum_base36", stride=1
        )
        is None
    )
    assert (
        temp_db.find_matching_batch(
            "N01", 1, "N02", "N02", "", progression_mode="numeric_padded", stride=2
        )
        is None
    )


def test_v6_sessions_tags_analytics_diff_and_corrupt_session_fallback(tmp_path):
    """
    Verify v6.0.0 schema additions:
    - Persistent workspace sessions + corrupt JSON fallback (Review Focus #4)
    - Batch tagging + tag filter on get_batches / get_batches_count
    - Export profiles save/list/delete
    - Analytics breakdown, side-by-side compare_batches, and run_integrity_check
    """
    db_path = str(tmp_path / "v6_features.sqlite3")
    db = DatabaseManager(db_path=db_path)

    # 1. Persistent workspace session round-trip
    tabs = [
        {"title": "Chain A", "start": "NODE-{A:1}-{N:2}", "count": 25, "mode": "masked_template", "stride": 1},
        {"title": "Chain B", "start": "SER0001", "count": 50, "mode": "numeric_padded", "stride": 2},
    ]
    db.save_workspace_session(tabs, active_index=1)
    loaded_tabs, active_idx = db.load_workspace_session()
    assert len(loaded_tabs) == 2 and active_idx == 1
    assert loaded_tabs[0]["start"] == "NODE-{A:1}-{N:2}"

    # Corrupt JSON row falls back safely instead of crashing
    with db.connection_scope() as conn:
        conn.execute("UPDATE workspace_sessions SET tabs_json = '{corrupt json' WHERE id = 1;")
        conn.commit()
    fb_tabs, fb_idx = db.load_workspace_session()
    assert fb_tabs == [] and fb_idx == 0

    # 2. Batch tags + tag filtering + batch comparison + analytics
    b1 = db.save_batch("CH1A", 5, "CH1B", "CH1F", progression_mode="alpha_bijective", stride=1)
    b2 = db.save_batch("CH1F", 10, "CH1G", "CH1P", progression_mode="alpha_bijective", stride=1)
    db.add_tag_to_batch(b1, "Production", "#047857")
    db.add_tag_to_batch(b2, "Audit", "#0078D4")

    assert db.get_batches_count(tag_filter="Production") == 1
    prod_batches = db.get_batches(tag_filter="Production")
    assert len(prod_batches) == 1 and prod_batches[0]["id"] == b1
    assert len(db.list_all_tags()) == 2
    assert db.remove_tag_from_batch(b2, "Audit") is True

    diff = db.compare_batches(b1, b2)
    assert diff["chain_a_to_b"] is True
    assert diff["same_mode"] is True
    assert diff["entry_delta"] == 5

    analytics = db.get_analytics_summary(include_shards=True)
    assert analytics["total_batches"] == 2
    assert analytics["total_entries"] == 15
    assert analytics["mode_breakdown"]["alpha_bijective"]["batches"] == 2

    # 3. Export profiles & PRAGMA integrity_check
    pid = db.save_export_profile("Audit Archive", "csv", compress_gzip=True, split_max_rows=10000, write_sha256=True)
    profiles = db.get_export_profiles()
    assert len(profiles) == 1 and profiles[0]["compress_gzip"] is True
    assert db.delete_export_profile(pid) is True
    assert db.run_integrity_check()["all_ok"] is True



