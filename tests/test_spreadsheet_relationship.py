"""
Unit tests for Critical Spreadsheet Relationship.
Verifies Test E:
- The left column is one sequence step ahead of the code used in the expression.
- The right column uses the previous sequence value.
- Starting value is the source for the first generated entry.
- Table entries are displayed in DESCENDING order (latest entry at top, earlier downwards).
- Final generated entry is at row 0 (the top).
"""

from core.expression_formatter import format_expression
from core.sequence_generator import generate_sequence_codes, iter_table_entries
from ui.table_models import SpreadsheetTableModel


def test_test_e_spreadsheet_relationship_descending_order():
    """
    Test E: Spreadsheet relationship in descending order (latest at top):
    Starting Value: A1JAVRIP, count = 5
    Top row (Row 0): Entry 5 -> A1JAVRIU | A1JAVRIT number [knuth arrow A1JAVRIT times] A1JAVRIT number
    Row 1: Entry 4 -> A1JAVRIT | A1JAVRIS number [knuth arrow A1JAVRIS times] A1JAVRIS number
    Row 2: Entry 3 -> A1JAVRIS | A1JAVRIR number [knuth arrow A1JAVRIR times] A1JAVRIR number
    Row 3: Entry 2 -> A1JAVRIR | A1JAVRIQ number [knuth arrow A1JAVRIQ times] A1JAVRIQ number
    Row 4: Entry 1 -> A1JAVRIQ | A1JAVRIP number [knuth arrow A1JAVRIP times] A1JAVRIP number
    """
    start_value = "A1JAVRIP"
    count = 5
    codes = generate_sequence_codes(start_value, count)

    model = SpreadsheetTableModel()
    model.set_codes(codes)

    assert model.rowCount() == 5
    assert model.columnCount() == 2

    expected_descending_rows = [
        ("A1JAVRIU", "A1JAVRIT number [knuth arrow A1JAVRIT times] A1JAVRIT number"),
        ("A1JAVRIT", "A1JAVRIS number [knuth arrow A1JAVRIS times] A1JAVRIS number"),
        ("A1JAVRIS", "A1JAVRIR number [knuth arrow A1JAVRIR times] A1JAVRIR number"),
        ("A1JAVRIR", "A1JAVRIQ number [knuth arrow A1JAVRIQ times] A1JAVRIQ number"),
        ("A1JAVRIQ", "A1JAVRIP number [knuth arrow A1JAVRIP times] A1JAVRIP number"),
    ]

    for row_idx, (exp_seq, exp_expr) in enumerate(expected_descending_rows):
        seq, expr = model.get_row(row_idx)
        assert seq == exp_seq, f"Row {row_idx}: expected seq {exp_seq}, got {seq}"
        assert expr == exp_expr, f"Row {row_idx}: expected expr {exp_expr}, got {expr}"

        # Left column must never match the code used in the expression
        assert seq not in expr.split(" number")[0]


def test_spreadsheet_relationship_continuous_chain():
    """
    Verify the chain of 1,000 entries:
    - Spreadsheet displays latest 50 entries descending (rowCount == 50, totalRowCount == 1000).
    - Top row (row 0) is entry 1000.
    - Bottom displayed row (row 49) is entry 951.
    - iter_entries yields all 1,000 entries with continuous chaining.
    """
    start_value = "A1JAVRIP"
    count = 1000
    codes = generate_sequence_codes(start_value, count)

    model = SpreadsheetTableModel()
    model.set_codes(codes)

    assert model.totalRowCount() == 1000
    assert model.rowCount() == 50  # Latest 50 entries displayed

    # Top row (row 0) is latest entry (entry 1000)
    row0_seq, row0_expr = model.get_row(0)
    assert row0_seq == codes[1000]
    assert row0_expr == format_expression(codes[999])

    # Bottom displayed row (row 49) is entry 951
    row49_seq, row49_expr = model.get_row(49)
    assert row49_seq == codes[951]
    assert row49_expr == format_expression(codes[950])

    # Verify all 1,000 entries via iter_entries
    all_entries = list(model.iter_entries())
    assert len(all_entries) == 1000

    entry_1_num, entry_1_seq, entry_1_expr = all_entries[0]
    assert entry_1_num == 1
    assert entry_1_seq == "A1JAVRIQ"
    assert entry_1_expr == format_expression("A1JAVRIP")

    prev_seq = entry_1_seq
    for num, curr_seq, curr_expr in all_entries[1:]:
        assert curr_expr == format_expression(prev_seq)
        assert curr_seq != prev_seq
        prev_seq = curr_seq

    assert prev_seq == codes[-1]
    assert model.get_last_sequence() == codes[-1]


def test_latest_50_entries_display_descending():
    """
    Verify that generating 100 entries displays entries 100 down to 51.
    """
    codes = generate_sequence_codes("A1A", 100)
    model = SpreadsheetTableModel()
    model.set_codes(codes)

    assert model.totalRowCount() == 100
    assert model.rowCount() == 50

    # Top row displays entry 100
    seq_0, expr_0 = model.get_row(0)
    assert seq_0 == codes[100]
    assert expr_0 == format_expression(codes[99])

    # Row 49 displays entry 51
    seq_49, expr_49 = model.get_row(49)
    assert seq_49 == codes[51]
    assert expr_49 == format_expression(codes[50])


def test_iter_table_entries():
    """
    Verify the generator iter_table_entries matches the sequential relationship.
    """
    items = list(iter_table_entries("A1A", 4))
    assert len(items) == 4
    # entry 1: seq=A1B, prev=A1A
    assert items[0][0] == 1
    assert items[0][1] == "A1B"
    assert items[0][2] == "A1A"
    assert items[0][3] == format_expression("A1A")

    # entry 4: seq=A1E, prev=A1D
    assert items[3][0] == 4
    assert items[3][1] == "A1E"
    assert items[3][2] == "A1D"
    assert items[3][3] == format_expression("A1D")
