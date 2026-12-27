"""
One-Click Release Builder for AlphaNumeric Pattern Series Generator.

Pipeline:
1. Verify dependencies (PySide6, PyInstaller, Pillow, Inno Setup ISCC.exe).
2. Ensure multi-resolution brand icons (.ico/.png) and PE version metadata exist.
3. Package the main app in PyInstaller --onedir mode (fast startup + reliable taskbar icon).
4. Compile the silent Inno Setup backend payload (Registered Windows Uninstaller + AppUserModelID shortcuts).
5. Build the standalone frameless Fluent PySide6 installer wrapping the payload into release/.
"""

import argparse
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
import time
from typing import List, Tuple

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from core.version import APP_DEVELOPER, APP_NAME, APP_VERSION, get_runtime_arch


def resolve_target_arch(arch: str = "auto") -> str:
    """Resolve explicit ('x64' / 'arm64') or host-detected target architecture."""
    cleaned = (arch or "auto").strip().lower()
    if cleaned in ("auto", ""):
        return get_runtime_arch()
    if cleaned in ("arm64", "aarch64"):
        return "arm64"
    if cleaned in ("x64", "amd64", "x86_64"):
        return "x64"
    raise ValueError(f"Unsupported Windows build architecture: {arch}")


def _parse_version_tuple(version_str: str) -> Tuple[int, int, int, int]:
    parts = []
    for chunk in version_str.split("."):
        try:
            parts.append(int(chunk))
        except ValueError:
            parts.append(0)
    while len(parts) < 4:
        parts.append(0)
    return tuple(parts[:4])  # type: ignore[return-value]


def check_dependencies() -> str:
    """Verify Python packages and return resolved ISCC.exe path."""
    required_mods = [
        ("PySide6", "PySide6"),
        ("PyInstaller", "pyinstaller"),
        ("PIL", "Pillow"),
    ]
    missing = [pkg for mod, pkg in required_mods if importlib.util.find_spec(mod) is None]
    if missing:
        raise RuntimeError(
            f"Missing required Python packages: {', '.join(missing)}\n"
            f"Run: pip install {' '.join(missing)}"
        )

    iscc = shutil.which("ISCC") or shutil.which("iscc")
    if not iscc:
        candidates = [
            r"C:\Program Files\Inno Setup 7\ISCC.exe",
            r"C:\Program Files (x86)\Inno Setup 7\ISCC.exe",
            r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
            r"C:\Program Files\Inno Setup 6\ISCC.exe",
        ]
        for c in candidates:
            if os.path.isfile(c):
                iscc = c
                break
    if not iscc:
        raise RuntimeError(
            "Inno Setup Compiler (ISCC.exe) was not found in PATH or Program Files."
        )
    return iscc


def ensure_brand_assets() -> None:
    """Generate multi-resolution .ico and .png brand assets if missing."""
    ico_path = os.path.join(ROOT_DIR, "assets", "app_icon.ico")
    png_path = os.path.join(ROOT_DIR, "assets", "app_icon.png")
    if not (os.path.isfile(ico_path) and os.path.isfile(png_path)):
        print("[1/5] Generating missing brand icon assets...")
        subprocess.check_call(
            [sys.executable, os.path.join(ROOT_DIR, "assets", "generate_icon.py")],
            cwd=ROOT_DIR,
        )
    else:
        print("[1/5] Brand icons verified (app_icon.ico & app_icon.png).")


def write_version_info_file(
    out_path: str,
    file_description: str,
    internal_name: str,
    original_filename: str,
) -> None:
    """Write a PyInstaller Windows PE VSVersionInfo resource file."""
    ver_tuple = _parse_version_tuple(APP_VERSION)
    content = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={ver_tuple},
    prodvers={ver_tuple},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        u'040904B0',
        [
          StringStruct(u'CompanyName', u'{APP_DEVELOPER}'),
          StringStruct(u'FileDescription', u'{file_description}'),
          StringStruct(u'FileVersion', u'{APP_VERSION}.0'),
          StringStruct(u'InternalName', u'{internal_name}'),
          StringStruct(u'LegalCopyright', u'Copyright (C) 2026 {APP_DEVELOPER}'),
          StringStruct(u'OriginalFilename', u'{original_filename}'),
          StringStruct(u'ProductName', u'{APP_NAME}'),
          StringStruct(u'ProductVersion', u'{APP_VERSION}'),
        ]
      )
    ]),
    VarFileInfo([VarStruct(u'Translation', [1033, 1200])])
  ]
)
"""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)


def run_step(cmd: List[str], label: str) -> None:
    print(f"\n==> {label}")
    subprocess.check_call(cmd, cwd=ROOT_DIR)


def build_release(arch: str = "auto") -> str:
    t0 = time.perf_counter()
    target_arch = resolve_target_arch(arch)
    arch_suffix = "_ARM64" if target_arch == "arm64" else ""
    setup_name = f"AlphaNumericPatternSeries_Setup{arch_suffix}"
    iscc_path = check_dependencies()
    print(f"Using Inno Setup Compiler: {iscc_path} (Target Arch: {target_arch})")

    ensure_brand_assets()

    build_rel_dir = os.path.join(ROOT_DIR, "build_release")
    dist_onedir = os.path.join(ROOT_DIR, "dist_onedir")
    release_dir = os.path.join(ROOT_DIR, "release")
    os.makedirs(build_rel_dir, exist_ok=True)
    os.makedirs(release_dir, exist_ok=True)

    app_ver_file = os.path.join(build_rel_dir, "version_info.txt")
    setup_ver_file = os.path.join(build_rel_dir, "setup_version_info.txt")

    write_version_info_file(
        app_ver_file,
        file_description=f"{APP_NAME} ({target_arch.upper()})",
        internal_name="AlphaNumericPatternSeries",
        original_filename="AlphaNumericPatternSeries.exe",
    )
    write_version_info_file(
        setup_ver_file,
        file_description=f"{APP_NAME} Setup ({target_arch.upper()})",
        internal_name=setup_name,
        original_filename=f"{setup_name}.exe",
    )

    # Step 2: Package main app in PyInstaller --onedir mode
    run_step(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--distpath",
            dist_onedir,
            "--workpath",
            os.path.join(build_rel_dir, "app_work"),
            "AlphaNumericPatternSeries_onedir.spec",
        ],
        f"[2/5] Building main application (--onedir mode, {target_arch})",
    )

    # Step 3: Compile silent Inno Setup payload wrapping --onedir output
    run_step(
        [iscc_path, f"/DTargetArch={target_arch}", "installer_payload.iss"],
        f"[3/5] Compiling silent Inno Setup payload (installer_payload.iss, {target_arch})",
    )

    payload_exe = os.path.join(build_rel_dir, "payload_setup.exe")
    if not os.path.isfile(payload_exe):
        raise FileNotFoundError(f"Expected payload not created: {payload_exe}")

    # Step 4: Bundle frameless PySide6 installer GUI + embedded payload into release/
    sep = ";" if sys.platform == "win32" else ":"
    ico_abs = os.path.join(ROOT_DIR, "assets", "app_icon.ico")
    png_abs = os.path.join(ROOT_DIR, "assets", "app_icon.png")
    run_step(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--onefile",
            "--windowed",
            "--name",
            setup_name,
            "--icon",
            ico_abs,
            "--version-file",
            setup_ver_file,
            "--distpath",
            release_dir,
            "--workpath",
            os.path.join(build_rel_dir, "setup_work"),
            "--specpath",
            build_rel_dir,
            "--add-data",
            f"{payload_exe}{sep}.",
            "--add-data",
            f"{ico_abs}{sep}assets",
            "--add-data",
            f"{png_abs}{sep}assets",
            os.path.join(ROOT_DIR, "installer_gui", "installer_app.py"),
        ],
        f"[4/5] Packaging frameless Windows 11 {setup_name}.exe -> release/",
    )

    final_setup = os.path.join(release_dir, f"{setup_name}.exe")
    if not os.path.isfile(final_setup):
        raise FileNotFoundError(f"Final setup executable missing: {final_setup}")

    elapsed = time.perf_counter() - t0
    size_mb = os.path.getsize(final_setup) / (1024 * 1024)
    print("\n[5/5] Build Complete!")
    print(f"Final Installer: {final_setup} ({size_mb:.2f} MB) in {elapsed:.1f}s")
    return final_setup


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build Windows Setup Installer (x64 / arm64).")
    parser.add_argument(
        "--arch",
        default="auto",
        choices=("auto", "x64", "arm64"),
        help="Target Windows architecture (default: auto-detect host CPU).",
    )
    args = parser.parse_args()
    try:
        build_release(arch=args.arch)
    except Exception as exc:
        print(f"\nBUILD ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
