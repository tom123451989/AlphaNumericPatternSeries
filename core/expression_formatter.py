"""
Mathematical Expression Formatter for AlphaNumeric Pattern Series Generator.

Default Rule:
Every generated sequence produces the exact expression:
`CODE number [knuth arrow CODE times] CODE number`
All occurrences of CODE (or `{CODE}` in custom templates) are replaced with the corresponding code.
"""

from datetime import date
from typing import List, Optional, Tuple

DEFAULT_EXPRESSION_TEMPLATE = "{CODE} number [knuth arrow {CODE} times] {CODE} number"

EXPRESSION_PRESETS: List[Tuple[str, str]] = [
    ("Knuth Up-Arrow (Classic)", DEFAULT_EXPRESSION_TEMPLATE),
    ("Knuth Arrow Compact", "{CODE} ↑({CODE}) {CODE}"),
    ("Power Tower Notation", "{CODE}^{CODE} ({CODE} steps)"),
    ("Indexed Sequence Token", "[{CODE}] -> seq({CODE})"),
    ("Indexed Knuth Formula", "[#{INDEX}] {CODE} number [knuth arrow {CODE} times] {CODE} number"),
    ("Stride & Mantra Annotated", "[+{STEP} | {MANTRA}] {CODE} -> {CODE}"),
    ("Check-Digit Verified", "{CODE}-{CHECK} (#{INDEX})"),
    ("Audit Stamped Bracket", "[{DATE} | #{HEX} | {CHECK}] {CODE}"),
]

_CHECK_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_CHECK_MAP = {ch: idx for idx, ch in enumerate(_CHECK_ALPHABET)}


def compute_check_digit(code: str) -> str:
    """
    Compute deterministic ISO-7064-style Mod-36 alphanumeric check character
    for any serial/sequence string using its ASCII uppercase alphanumerics.
    """
    acc = 18
    for ch in str(code or "").strip().upper():
        val = _CHECK_MAP.get(ch)
        if val is None:
            val = ord(ch) % 36
        acc = (acc * 2 + val + 1) % 36
        if acc == 0:
            acc = 36
    return _CHECK_ALPHABET[(37 - acc) % 36]


def validate_expression_template(template: str) -> str:
    """
    Validate a custom pattern expression template.
    Must be non-empty and include at least one `{CODE}` placeholder.
    """
    cleaned = str(template or "").strip()
    if not cleaned:
        raise ValueError("Expression template cannot be empty.")
    if "{CODE}" not in cleaned:
        raise ValueError("Expression template must include at least one {CODE} placeholder.")
    return cleaned


def format_expression(
    code: str,
    template: Optional[str] = None,
    entry_index: Optional[int] = None,
    stride: int = 1,
    mantra: str = "",
    generation_date: Optional[str] = None,
) -> str:
    """
    Format a sequence code using the default Knuth-arrow pattern or a custom
    template supporting `{CODE}`, `{INDEX}`, `{STEP}`, `{MANTRA}`, `{CHECK}`, `{HEX}`, and `{DATE}`.

    Example:
        >>> format_expression("A1JAVRIP")
        'A1JAVRIP number [knuth arrow A1JAVRIP times] A1JAVRIP number'
    """
    cleaned_code = str(code).strip()
    if not template:
        return f"{cleaned_code} number [knuth arrow {cleaned_code} times] {cleaned_code} number"
    out = str(template).replace("{CODE}", cleaned_code)
    if "{INDEX}" in out:
        idx_str = f"{int(entry_index):,}" if entry_index is not None else "1"
        out = out.replace("{INDEX}", idx_str)
    if "{STEP}" in out:
        out = out.replace("{STEP}", str(max(1, int(stride))))
    if "{MANTRA}" in out:
        out = out.replace("{MANTRA}", str(mantra or "").strip() or "—")
    if "{CHECK}" in out:
        out = out.replace("{CHECK}", compute_check_digit(cleaned_code))
    if "{HEX}" in out:
        idx_val = max(1, int(entry_index)) if entry_index is not None else 1
        out = out.replace("{HEX}", hex(idx_val)[2:].upper())
    if "{DATE}" in out:
        out = out.replace("{DATE}", generation_date or date.today().isoformat())
    return out


def verify_expression(
    code: str,
    expression: str,
    template: Optional[str] = None,
    entry_index: Optional[int] = None,
    stride: int = 1,
    mantra: str = "",
    generation_date: Optional[str] = None,
) -> bool:
    """
    Verify whether an expression matches the expected pattern for a given code.
    """
    expected = format_expression(
        code,
        template=template,
        entry_index=entry_index,
        stride=stride,
        mantra=mantra,
        generation_date=generation_date,
    )
    return expression == expected
