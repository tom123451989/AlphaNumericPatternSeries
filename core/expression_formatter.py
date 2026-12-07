"""
Mathematical Expression Formatter for AlphaNumeric Pattern Series Generator.

Rule:
Every generated sequence must automatically produce the exact expression:
`CODE number [knuth arrow CODE times] CODE number`
All three occurrences of CODE are replaced with the corresponding code.
"""

def format_expression(code: str) -> str:
    """
    Format a sequence code into the exact required mathematical expression:
    CODE number [knuth arrow CODE times] CODE number
    
    All three occurrences of CODE are replaced with the corresponding code.
    
    Example:
        >>> format_expression("A1JAVRIP")
        'A1JAVRIP number [knuth arrow A1JAVRIP times] A1JAVRIP number'
    """
    cleaned_code = str(code).strip()
    return f"{cleaned_code} number [knuth arrow {cleaned_code} times] {cleaned_code} number"


def verify_expression(code: str, expression: str) -> bool:
    """
    Verify whether an expression matches the exact expected pattern for a given code.
    """
    expected = format_expression(code)
    return expression == expected
