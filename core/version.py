"""
Single-source application metadata and version constants for
AlphaNumeric Pattern Series Generator.
"""

import platform
import sys

APP_NAME = "AlphaNumeric Pattern Series Generator"
APP_VERSION = "6.0.0"
APP_DEVELOPER = "Chotu TPP"
APP_USER_MODEL_ID = "ChotuTPP.AlphaNumericPatternSeries.App"
GITHUB_REPO = "tom123451989/AlphaNumericPatternSeries"
GITHUB_URL = f"https://github.com/{GITHUB_REPO}"
RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"


def get_runtime_arch() -> str:
    """Return normalized CPU architecture token ('arm64' or 'x64')."""
    mach = (platform.machine() or "").strip().lower()
    if mach in ("arm64", "aarch64"):
        return "arm64"
    if mach in ("amd64", "x86_64", "x64"):
        return "x64"
    return mach or "x64"


def get_platform_arch_label() -> str:
    """Human-readable OS + architecture badge label (e.g., 'Windows ARM64')."""
    arch = get_runtime_arch().upper()
    if sys.platform.startswith("win"):
        return f"Windows {arch}"
    if sys.platform == "darwin":
        return f"macOS {arch}"
    return f"Linux {arch}"
