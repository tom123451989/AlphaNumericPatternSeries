"""
Unit tests for Expression Formatter.
Verifies Test D: exact expression structure and replacement in all three positions.
"""

import pytest
import re
from core.expression_formatter import (
    DEFAULT_EXPRESSION_TEMPLATE,
    format_expression,
    validate_expression_template,
    verify_expression,
)


def test_test_d_expression_formatting():
    """
    Test D: Expression formatting
    Verify that every generated expression contains the correct code in all three positions.
    `CODE number [knuth arrow CODE times] CODE number`
    """
    code = "A1JAVRIP"
    expected = "A1JAVRIP number [knuth arrow A1JAVRIP times] A1JAVRIP number"
    result = format_expression(code)
    assert result == expected

    # Verify all 3 positions via regex
    escaped_code = re.escape(code)
    pattern = rf"^{escaped_code} number \[knuth arrow {escaped_code} times\] {escaped_code} number$"
    assert re.match(pattern, result) is not None

    # Verify verify_expression helper
    assert verify_expression(code, result) is True
    assert verify_expression("OTHER", result) is False


def test_various_codes_formatting():
    codes = ["A1A", "A1Z", "A1AA", "A1JAVRIQ", "ABC123XYZ", "TEST-99-Z"]
    for c in codes:
        expr = format_expression(c)
        assert expr.startswith(f"{c} number [knuth arrow ")
        assert expr.endswith(f" times] {c} number")
        # Check occurrences count
        assert expr.count(c) == 3


def test_custom_expression_templates_and_validation():
    assert validate_expression_template(DEFAULT_EXPRESSION_TEMPLATE) == DEFAULT_EXPRESSION_TEMPLATE
    custom = validate_expression_template("Code={CODE} :: Up({CODE})")
    assert format_expression("A1Z", template=custom) == "Code=A1Z :: Up(A1Z)"
    assert verify_expression("A1Z", "Code=A1Z :: Up(A1Z)", template=custom) is True

    with pytest.raises(ValueError):
        validate_expression_template("")
    with pytest.raises(ValueError):
        validate_expression_template("NO_PLACEHOLDER_HERE")


def test_v6_extended_tokens_check_hex_date():
    from core.expression_formatter import compute_check_digit

    chk = compute_check_digit("NODE-A-01")
    assert len(chk) == 1
    assert chk in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    assert chk != compute_check_digit("NODE-A-02")

    out = format_expression(
        "NODE-A-01",
        template="[{DATE} | #{HEX} | {CHECK}] {CODE}",
        entry_index=255,
        generation_date="2026-12-27",
    )
    assert out == f"[2026-12-27 | #FF | {chk}] NODE-A-01"
    assert verify_expression(
        "NODE-A-01",
        out,
        template="[{DATE} | #{HEX} | {CHECK}] {CODE}",
        entry_index=255,
        generation_date="2026-12-27",
    ) is True
