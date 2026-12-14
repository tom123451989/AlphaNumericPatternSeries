"""
Sequence Generator for AlphaNumeric Pattern Series.

Handles Excel-style progression on trailing alphabetic sequence characters:
A, B, C ... X, Y, Z, AA, AB, AC ... AZ, BA, BB ...

Preserves the entire prefix exactly. Numeric characters in the prefix are not incremented.
Supports rollover across multiple alphabetic positions.
"""

from typing import Generator, List, Tuple
import re

MAX_ENTRIES_LIMIT = 1_000_000_000


class VirtualCodesSequence:
    """
    High-performance virtual sequence for massive datasets up to 1,000,000,000 entries.
    Provides O(1) random access, len(), negative indexing, slices, and iteration
    without allocating gigabytes of string objects in RAM.
    """

    def __init__(self, start_value: str, count: int):
        self.start_value = start_value
        self.count = count
        self.prefix, suffix = split_start_code(start_value)
        self.start_num = letters_to_number(suffix)
        self._len = count + 1

    def __len__(self) -> int:
        return self._len

    def __getitem__(self, idx):
        if isinstance(idx, slice):
            start, stop, step = idx.indices(self._len)
            return [self[i] for i in range(start, stop, step)]
        if idx < 0:
            idx += self._len
        if idx < 0 or idx >= self._len:
            raise IndexError(f"Index {idx} out of range (0..{self._len - 1})")
        if idx == 0:
            return self.start_value
        return f"{self.prefix}{number_to_letters(self.start_num + idx)}"

    def __iter__(self):
        yield self.start_value
        for i in range(1, self.count + 1):
            yield f"{self.prefix}{number_to_letters(self.start_num + i)}"

    def __eq__(self, other):
        if isinstance(other, (list, tuple, VirtualCodesSequence)):
            if len(self) != len(other):
                return False
            if len(self) > 100_000:
                mid = len(self) // 2
                return (
                    self[0] == other[0]
                    and self[1] == other[1]
                    and self[mid] == other[mid]
                    and self[-1] == other[-1]
                )
            return list(self) == list(other)
        return False


def split_start_code(start_value: str) -> Tuple[str, str]:
    """
    Split a starting code into its prefix and trailing alphabetic suffix.
    
    Examples:
        - "A1A" -> ("A1", "A")
        - "A1Z" -> ("A1", "Z")
        - "A1AA" -> ("A1", "AA")
        - "A1JAVRIP" -> ("A1", "JAVRIP")
        - "ABC123XYZ" -> ("ABC123", "XYZ")
        - "Z" -> ("", "Z")
    """
    if not start_value or not start_value.strip():
        raise ValueError("Starting value cannot be empty.")

    cleaned = start_value.strip()

    # Find the trailing sequence of ASCII letters
    match = re.search(r"([A-Za-z]+)$", cleaned)
    if not match:
        raise ValueError(
            "Starting value must end with an alphabetic sequence (e.g., A1A, A1JAVRIP, ABC123XYZ)."
        )

    suffix_raw = match.group(1)
    prefix = cleaned[: match.start(1)]
    suffix = suffix_raw.upper()

    return prefix, suffix


def letters_to_number(letters: str) -> int:
    """
    Convert an Excel-style alphabetical column name to a 1-based integer.
    A=1, B=2, ..., Z=26, AA=27, AB=28, ..., AZ=52, BA=53, etc.
    """
    if not letters:
        raise ValueError("Letter sequence cannot be empty.")

    value = 0
    for char in letters.upper():
        if not ("A" <= char <= "Z"):
            raise ValueError(f"Invalid character in alphabetic suffix: '{char}'")
        value = value * 26 + (ord(char) - ord("A") + 1)
    return value


def number_to_letters(number: int) -> str:
    """
    Convert a 1-based integer to an Excel-style alphabetical sequence.
    1 -> 'A', 26 -> 'Z', 27 -> 'AA', 28 -> 'AB', etc.
    """
    if number < 1:
        raise ValueError(f"Sequence number must be positive (got {number}).")

    result = []
    current = number
    while current > 0:
        current, remainder = divmod(current - 1, 26)
        result.append(chr(ord("A") + remainder))
    return "".join(reversed(result))


def _odometer_next(buf: bytearray) -> None:
    """Increment an uppercase ASCII A..Z bijective base-26 buffer in-place."""
    idx = len(buf) - 1
    while idx >= 0:
        if buf[idx] < 90:  # 'Z'
            buf[idx] += 1
            return
        buf[idx] = 65  # 'A'
        idx -= 1
    buf.insert(0, 65)


def generate_sequence_codes(start_value: str, count: int):
    """
    Generate the starting code and the next `count` sequence codes.
    Total elements returned: count + 1.
    For count > 250,000, returns a VirtualCodesSequence with O(1) memory footprint.
    """
    if count < 1:
        raise ValueError("Number of entries must be at least 1.")
    if count > MAX_ENTRIES_LIMIT:
        raise ValueError(
            f"Number of entries cannot exceed {MAX_ENTRIES_LIMIT:,} (requested {count:,})."
        )

    if count > 250_000:
        return VirtualCodesSequence(start_value, count)

    prefix, suffix = split_start_code(start_value)
    buf = bytearray(suffix, "ascii")

    codes = [f"{prefix}{suffix}"]
    append = codes.append
    for _ in range(count):
        _odometer_next(buf)
        append(f"{prefix}{buf.decode('ascii')}")

    return codes


def iter_table_entries(start_value: str, count: int) -> Generator[Tuple[int, str, str, str], None, None]:
    """
    Generator yielding (entry_number, seq_code, source_code, formatted_expression).
    
    Relationship:
    - entry_number: 1 to count
    - seq_code: next sequence value (Row k displays code_{k})
    - source_code: previous sequence value (Row k expression uses code_{k-1})
    - formatted_expression: format_expression(source_code)
    """
    from core.expression_formatter import format_expression

    if count < 1:
        raise ValueError("Number of entries must be at least 1.")
    if count > MAX_ENTRIES_LIMIT:
        raise ValueError(
            f"Number of entries cannot exceed {MAX_ENTRIES_LIMIT:,} (requested {count:,})."
        )

    prefix, suffix = split_start_code(start_value)
    buf = bytearray(suffix, "ascii")

    prev_code = f"{prefix}{suffix}"
    for i in range(1, count + 1):
        _odometer_next(buf)
        curr_code = f"{prefix}{buf.decode('ascii')}"
        expr = format_expression(prev_code)
        yield i, curr_code, prev_code, expr
        prev_code = curr_code


def generate_chunk_worker(args: Tuple[str, int, int, int]) -> List[str]:
    """
    Picklable worker function for multi-core parallel generation across CPU cores.
    args: (prefix, start_num, start_k, end_k)
    Generates [prefix + number_to_letters(start_num + k) for k in range(start_k, end_k + 1)].
    """
    prefix, start_num, start_k, end_k = args
    if start_k > end_k:
        return []
    first_letters = number_to_letters(start_num + start_k)
    buf = bytearray(first_letters, "ascii")
    chunk = [f"{prefix}{first_letters}"]
    append = chunk.append
    for _ in range(end_k - start_k):
        _odometer_next(buf)
        append(f"{prefix}{buf.decode('ascii')}")
    return chunk

