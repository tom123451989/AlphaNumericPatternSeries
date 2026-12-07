"""
Unit tests for Expression Formatter.
Verifies Test D: exact expression structure and replacement in all three positions.
"""

import re
from core.expression_formatter import format_expression, verify_expression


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
