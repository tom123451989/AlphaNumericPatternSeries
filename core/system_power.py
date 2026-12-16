"""
Cross-platform safe OS shutdown utilities for timed unattended runs.
"""

import subprocess
import sys
from typing import Callable, List, Optional


def format_countdown(seconds_remaining: int) -> str:
    """Format remaining seconds cleanly as HH:MM:SS."""
    secs = max(0, int(seconds_remaining))
    hours, rem = divmod(secs, 3600)
    minutes, seconds = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def build_shutdown_command(platform: Optional[str] = None) -> List[str]:
    """
    Build the native OS power-off command for the target platform.
    Uses a brief grace delay on Windows so SQLite file handles close cleanly.
    """
    plat = (platform or sys.platform).lower()
    if plat.startswith("win"):
        return [
            "shutdown",
            "/s",
            "/t",
            "10",
            "/c",
            "AlphaNumeric Pattern Series Generator: Unsaved entries saved to database. Shutting down safely in 10 seconds.",
        ]
    if plat == "darwin":
        return ["osascript", "-e", 'tell app "System Events" to shut down']
    return ["shutdown", "-h", "now"]


def execute_system_shutdown(
    dry_run: bool = False,
    runner: Optional[Callable[[List[str]], object]] = None,
) -> List[str]:
    """
    Trigger safe operating system shutdown after database persistence finishes.
    Returns the command that was prepared/invoked.
    """
    cmd = build_shutdown_command()
    if dry_run:
        return cmd
    launcher = runner or subprocess.Popen
    launcher(cmd)
    return cmd
