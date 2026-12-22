"""
Sequence Generator for AlphaNumeric Pattern Series.

Handles Excel-style progression on trailing alphabetic sequence characters:
A, B, C ... X, Y, Z, AA, AB, AC ... AZ, BA, BB ...

Preserves the entire prefix exactly. Numeric characters in the prefix are not incremented.
Supports rollover across multiple alphabetic positions.
"""

from typing import Generator, List, Optional, Tuple
import re
import sys

if hasattr(sys, "set_int_max_str_digits") and sys.get_int_max_str_digits() < 20_000:
    sys.set_int_max_str_digits(20_000)

# Unlimited capacity (arbitrary-precision Python integers; None denotes no upper cap).
MAX_ENTRIES_LIMIT: Optional[int] = None

# Precomputed 2-letter bijective base-26 table ('AA'..'ZZ') to halve BigInt divmod loops.
_PAIR_TABLE: Tuple[str, ...] = tuple(
    chr(65 + a) + chr(65 + b) for a in range(26) for b in range(26)
)

_SCALE_NAMES: Tuple[Tuple[int, str], ...] = (
    (10**33, "Decillion"),
    (10**30, "Nonillion"),
    (10**27, "Octillion"),
    (10**24, "Septillion"),
    (10**21, "Sextillion"),
    (10**18, "Quintillion"),
    (10**15, "Quadrillion"),
    (10**12, "Trillion"),
    (10**9, "Billion"),
    (10**6, "Million"),
)


def format_scientific(count: int) -> str:
    """Format an arbitrary-precision positive integer in compact scientific notation (e.g. '1.00e+121')."""
    s = str(int(count))
    if len(s) <= 3:
        return s
    exp = len(s) - 1
    sig3 = (s + "00")[:3]
    return f"{sig3[0]}.{sig3[1:]}e+{exp}"


def format_exact_scientific(count: int) -> str:
    """Lossless scientific notation preserving every non-zero significant digit (e.g. '1.0e+121')."""
    s = str(int(count))
    if len(s) <= 6:
        return s
    exp = len(s) - 1
    mant = s.rstrip("0")
    frac = mant[1:] if len(mant) > 1 else "0"
    return f"{mant[0]}.{frac}e+{exp}"


def format_scale_label(count: int) -> str:
    """Return a concise human-readable scale badge for large counts (e.g. '1 Trillion', '1.00e+121')."""
    count = int(count)
    if count < 1_000_000:
        return f"{count:,}"
    if count >= 10**36:
        return format_scientific(count)
    for threshold, name in _SCALE_NAMES:
        if count >= threshold:
            whole, rem = divmod(count, threshold)
            if rem == 0:
                return f"{whole:,} {name}"
            tenths = (rem * 100) // threshold
            return f"{whole:,}.{tenths:02d} {name}"
    return f"{count:,}"


def parse_large_count(raw: str) -> int:
    """
    Parse an arbitrary-precision positive integer count from digits, commas,
    scientific notation (e.g. '1e12', '1.0e+121'), or scale shorthands ('1K', '10M',
    '1B', '1T', '100T', '1Q', '1Qi', '1Sx').
    """
    txt = (raw or "").strip().replace(",", "").replace("_", "").replace(" ", "")
    if not txt:
        raise ValueError("Entry count cannot be empty.")

    lower = txt.lower()
    suffix_map = (
        ("qi", 10**18),
        ("sx", 10**21),
        ("sp", 10**24),
        ("oc", 10**27),
        ("no", 10**30),
        ("dc", 10**33),
        ("k", 10**3),
        ("m", 10**6),
        ("b", 10**9),
        ("t", 10**12),
        ("q", 10**15),
    )
    for sfx, mult in suffix_map:
        if lower.endswith(sfx):
            num_part = lower[: -len(sfx)].lstrip("+")
            if not num_part:
                raise ValueError(f"Invalid shorthand count: '{raw}'")
            if "." in num_part:
                left, right = num_part.split(".", 1)
                if not (left.isdigit() or left == "") or not right.isdigit():
                    raise ValueError(f"Invalid shorthand number: '{raw}'")
                whole = int(left) if left else 0
                scale = 10 ** len(right)
                val = whole * mult + (int(right) * mult) // scale
            else:
                val = int(num_part) * mult
            if val < 1:
                raise ValueError("Number of entries must be at least 1.")
            return val

    # Handle exact scientific integer notation like 1e12, 2.5e15, 1.0e+121 without float precision loss
    if "e" in lower:
        parts = lower.split("e")
        if len(parts) != 2:
            raise ValueError(f"Invalid scientific notation: '{raw}'")
        mantissa_str = parts[0].lstrip("+")
        exp_str = parts[1]
        exp = int(exp_str)
        if exp < 0 or exp > 10000:
            raise ValueError("Exponent must be between 0 and 10000.")
        if "." in mantissa_str:
            left, right = mantissa_str.split(".", 1)
            if not (left.isdigit() or left == "") or not right.isdigit():
                raise ValueError(f"Invalid scientific number: '{raw}'")
            digits = (left or "0") + right
            shift = exp - len(right)
            if shift >= 0:
                val = int(digits) * (10 ** shift)
            else:
                val = int(digits) // (10 ** (-shift))
        else:
            if not mantissa_str.isdigit():
                raise ValueError(f"Invalid scientific number: '{raw}'")
            val = int(mantissa_str) * (10 ** exp)
        if val < 1:
            raise ValueError("Number of entries must be at least 1.")
        return val

    val = int(txt)
    if val < 1:
        raise ValueError("Number of entries must be at least 1.")
    return val


class VirtualCodesSequence:
    """
    Unlimited-scale virtual sequence supporting Billions, Trillions, Quadrillions,
    and arbitrary-precision integers. Provides O(1) random access, negative indexing,
    slices, and fast in-place odometer iteration with ~1 KB RAM overhead.
    """

    def __init__(self, start_value: str, count: int):
        self.start_value = start_value
        self.count = int(count)
        self.prefix, suffix = split_start_code(start_value)
        self.suffix = suffix
        self.start_num = letters_to_number(suffix)
        self._len = self.count + 1

    def total_entries(self) -> int:
        """Return exact requested entry count without C Py_ssize_t size cap."""
        return self.count

    def exact_length(self) -> int:
        """Return exact element count (count + 1) without C Py_ssize_t size cap."""
        return self._len

    def __len__(self) -> int:
        return min(self._len, sys.maxsize)

    def __bool__(self) -> bool:
        return self._len > 0

    def get_entry(self, idx: int) -> str:
        """Retrieve entry at arbitrary-precision positive or negative index idx."""
        if idx < 0:
            idx += self._len
        if idx < 0 or idx >= self._len:
            raise IndexError(f"Index {idx} out of range (0..{self._len - 1})")
        if idx == 0:
            return self.start_value
        return f"{self.prefix}{number_to_letters(self.start_num + idx)}"

    def __getitem__(self, idx):
        if isinstance(idx, slice):
            start, stop, step = idx.indices(self._len)
            return [self.get_entry(i) for i in range(start, stop, step)]
        return self.get_entry(idx)

    def __iter__(self):
        yield self.start_value
        buf = bytearray(self.suffix, "ascii")
        prefix = self.prefix
        for _ in range(self.count):
            _odometer_next(buf)
            yield f"{prefix}{buf.decode('ascii')}"

    def __eq__(self, other):
        if isinstance(other, VirtualCodesSequence):
            if self._len != other._len:
                return False
            mid = self._len // 2
            return (
                self.get_entry(0) == other.get_entry(0)
                and self.get_entry(1) == other.get_entry(1)
                and self.get_entry(mid) == other.get_entry(mid)
                and self.get_entry(-1) == other.get_entry(-1)
            )
        if isinstance(other, (list, tuple)):
            if self._len != len(other):
                return False
            if self._len > 100_000:
                mid = self._len // 2
                return (
                    self.get_entry(0) == other[0]
                    and self.get_entry(1) == other[1]
                    and self.get_entry(mid) == other[mid]
                    and self.get_entry(-1) == other[-1]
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
    Convert a 1-based arbitrary-precision integer to an Excel-style alphabetical sequence.
    1 -> 'A', 26 -> 'Z', 27 -> 'AA', 28 -> 'AB', etc.
    Uses 2-letter bijective base-26 lookup blocks to cut BigInt divmod iterations in half.
    """
    if number < 1:
        raise ValueError(f"Sequence number must be positive (got {number}).")

    result = []
    append = result.append
    pairs = _PAIR_TABLE
    current = number
    while current > 26:
        current, idx2 = divmod(current - 27, 676)
        append(pairs[idx2])
    if current > 0:
        append(chr(64 + current))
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
    For count > 250,000 (Billions, Trillions, Quadrillions, and beyond), returns
    a VirtualCodesSequence with O(1) memory footprint and microsecond lookups.
    """
    count = int(count)
    if count < 1:
        raise ValueError("Number of entries must be at least 1.")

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

    count = int(count)
    if count < 1:
        raise ValueError("Number of entries must be at least 1.")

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


def lookup_code_at_offset(
    start_value: str,
    entry_index: int,
    template: Optional[str] = None,
) -> Tuple[str, str, str]:
    """
    Compute (sequence_code, source_code, formatted_expression) at any arbitrary-precision
    1-based `entry_index` (>= 1, including Trillions or 1.0e+121+) in O(1) time.
    """
    from core.expression_formatter import format_expression

    idx = int(entry_index)
    if idx < 1:
        raise ValueError("Entry index must be at least 1.")
    prefix, suffix = split_start_code(start_value)
    start_num = letters_to_number(suffix)
    source_code = f"{prefix}{number_to_letters(start_num + idx - 1)}"
    seq_code = f"{prefix}{number_to_letters(start_num + idx)}"
    expr = format_expression(source_code, template=template)
    return seq_code, source_code, expr


