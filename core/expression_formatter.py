"""
Mathematical Expression Formatter for AlphaNumeric Pattern Series Generator.

Default Rule:
Every generated sequence produces the exact expression:
`CODE number [knuth arrow CODE times] CODE number`
All occurrences of CODE (or `{CODE}` in custom templates) are replaced with the corresponding code.
"""

from typing import List, Optional, Tuple

DEFAULT_EXPRESSION_TEMPLATE = "{CODE} number [knuth arrow {CODE} times] {CODE} number"

EXPRESSION_PRESETS: List[Tuple[str, str]] = [
    ("Knuth Up-Arrow (Classic)", DEFAULT_EXPRESSION_TEMPLATE),
    ("Knuth Arrow Compact", "{CODE} ↑({CODE}) {CODE}"),
    ("Power Tower Notation", "{CODE}^{CODE} ({CODE} steps)"),
    ("Indexed Sequence Token", "[{CODE}] -> seq({CODE})"),
]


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


def format_expression(code: str, template: Optional[str] = None) -> str:
    """
    Format a sequence code using the default Knuth-arrow pattern or a custom
    `{CODE}` template.

    Example:
        >>> format_expression("A1JAVRIP")
        'A1JAVRIP number [knuth arrow A1JAVRIP times] A1JAVRIP number'
    """
    cleaned_code = str(code).strip()
    if not template:
        return f"{cleaned_code} number [knuth arrow {cleaned_code} times] {cleaned_code} number"
    return str(template).replace("{CODE}", cleaned_code)


def verify_expression(code: str, expression: str, template: Optional[str] = None) -> bool:
    """
    Verify whether an expression matches the expected pattern for a given code.
    """
    expected = format_expression(code, template=template)
    return expression == expected
