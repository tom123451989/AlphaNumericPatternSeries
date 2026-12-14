"""
Unit tests for Sequence Generator.
Verifies Test A, Test B, Test C, prefix preservation, rollover across positions, and validation.
"""

import pytest
from core.sequence_generator import (
    MAX_ENTRIES_LIMIT,
    generate_sequence_codes,
    letters_to_number,
    number_to_letters,
    split_start_code,
)


def test_test_a_basic_sequence():
    """
    Test A: Basic sequence
    Input: A1A
    Expected: A1B, A1C, A1D, A1E...
    """
    codes = generate_sequence_codes("A1A", 4)
    # codes[0] is start value, codes[1..4] are next sequences
    assert codes[0] == "A1A"
    assert codes[1] == "A1B"
    assert codes[2] == "A1C"
    assert codes[3] == "A1D"
    assert codes[4] == "A1E"


def test_test_b_alphabet_rollover():
    """
    Test B: Alphabet rollover
    Input: A1Z
    Expected: A1AA, A1AB, A1AC...
    """
    codes = generate_sequence_codes("A1Z", 3)
    assert codes[0] == "A1Z"
    assert codes[1] == "A1AA"
    assert codes[2] == "A1AB"
    assert codes[3] == "A1AC"


def test_test_c_multiple_character_suffix():
    """
    Test C: Multiple-character suffix
    Input: A1JAVRIP
    Expected: A1JAVRIQ, A1JAVRIR, A1JAVRIS...
    """
    codes = generate_sequence_codes("A1JAVRIP", 3)
    assert codes[0] == "A1JAVRIP"
    assert codes[1] == "A1JAVRIQ"
    assert codes[2] == "A1JAVRIR"
    assert codes[3] == "A1JAVRIS"


def test_prefix_preservation_and_numeric_unchanged():
    """
    Verify prefix containing numbers is completely preserved without incrementing numbers.
    Input: ABC123XYZ
    """
    codes = generate_sequence_codes("ABC123XYZ", 3)
    assert codes[0] == "ABC123XYZ"
    # XYZ -> letters_to_number("XYZ"):
    # X=24, Y=25, Z=26 -> 24*676 + 25*26 + 26 = 16224 + 650 + 26 = 16900
    # Next: 16901 -> XZA
    assert codes[1] == "ABC123XZA"
    assert codes[2] == "ABC123XZB"
    assert codes[3] == "ABC123XZC"


def test_split_start_code():
    assert split_start_code("A1A") == ("A1", "A")
    assert split_start_code("A1Z") == ("A1", "Z")
    assert split_start_code("A1AA") == ("A1", "AA")
    assert split_start_code("A1JAVRIP") == ("A1", "JAVRIP")
    assert split_start_code("ABC123XYZ") == ("ABC123", "XYZ")
    assert split_start_code("ITEM-99-A") == ("ITEM-99-", "A")
    assert split_start_code("Z") == ("", "Z")
    assert split_start_code("a1a") == ("a1", "A")


def test_letters_to_number_and_back():
    test_cases = ["A", "B", "Z", "AA", "AB", "AZ", "BA", "ZZ", "AAA", "JAVRIP"]
    for word in test_cases:
        num = letters_to_number(word)
        back = number_to_letters(num)
        assert back == word, f"Mismatch for {word}: got {back}"


def test_multi_position_rollover():
    # AZ -> BA
    codes = generate_sequence_codes("AZ", 2)
    assert codes[0] == "AZ"
    assert codes[1] == "BA"
    assert codes[2] == "BB"

    # ZZ -> AAA
    codes_zz = generate_sequence_codes("ZZ", 2)
    assert codes_zz[0] == "ZZ"
    assert codes_zz[1] == "AAA"
    assert codes_zz[2] == "AAB"


def test_validation_errors():
    # Empty
    with pytest.raises(ValueError, match="cannot be empty"):
        generate_sequence_codes("", 10)

    # Whitespace only
    with pytest.raises(ValueError, match="cannot be empty"):
        generate_sequence_codes("   ", 10)

    # No alphabetic suffix
    with pytest.raises(ValueError, match="must end with an alphabetic sequence"):
        generate_sequence_codes("ABC123", 10)

    with pytest.raises(ValueError, match="must end with an alphabetic sequence"):
        generate_sequence_codes("12345", 10)

    # Count < 1
    with pytest.raises(ValueError, match="at least 1"):
        generate_sequence_codes("A1A", 0)

    with pytest.raises(ValueError, match="at least 1"):
        generate_sequence_codes("A1A", -5)

    # Unlimited upper capacity (Trillion+ accepted cleanly; MAX_ENTRIES_LIMIT is None)
    assert MAX_ENTRIES_LIMIT is None
    trillion_seq = generate_sequence_codes("A1A", 1_000_000_000_000)
    assert trillion_seq.total_entries() == 1_000_000_000_000
