"""
Cloud Storage Detection, URL Normalization, and Sync Helpers for
AlphaNumeric Pattern Series Generator.

Supports:
- Native desktop sync folders: OneDrive, Google Drive, Dropbox, iCloud Drive, Box, MEGA, pCloud, Nextcloud, or custom folder
- Cloud share-link normalization for Dropbox, Google Drive, OneDrive, and direct HTTPS URLs
"""

import json
import os
import re
import string
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse


BACKUP_SUBFOLDER_NAME = "AlphaNumericPatternSeries_Backups"


def _detect_onedrive_paths() -> List[str]:
    candidates: List[str] = []
    for env_var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        val = os.environ.get(env_var)
        if val:
            candidates.append(val)

    if sys.platform == "win32":
        try:
            import winreg

            base_key_path = r"Software\Microsoft\OneDrive\Accounts"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base_key_path) as accounts:
                i = 0
                while True:
                    try:
                        sub_name = winreg.EnumKey(accounts, i)
                        i += 1
                        with winreg.OpenKey(accounts, sub_name) as sub:
                            folder, _ = winreg.QueryValueEx(sub, "UserFolder")
                            if folder:
                                candidates.append(str(folder))
                    except OSError:
                        break
        except Exception:
            pass

    home = os.path.expanduser("~")
    candidates.append(os.path.join(home, "OneDrive"))
    if sys.platform == "darwin":
        cloud_storage = os.path.join(home, "Library", "CloudStorage")
        if os.path.isdir(cloud_storage):
            for entry in os.listdir(cloud_storage):
                if entry.startswith("OneDrive"):
                    candidates.append(os.path.join(cloud_storage, entry))
    return candidates


def _detect_dropbox_paths() -> List[str]:
    candidates: List[str] = []
    info_paths: List[str] = []
    if sys.platform == "win32":
        for base in (os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")):
            if base:
                info_paths.append(os.path.join(base, "Dropbox", "info.json"))
    else:
        info_paths.append(os.path.expanduser("~/.dropbox/info.json"))

    for info_file in info_paths:
        if os.path.isfile(info_file):
            try:
                with open(info_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for acct in ("personal", "business"):
                    if isinstance(data.get(acct), dict) and data[acct].get("path"):
                        candidates.append(data[acct]["path"])
            except Exception:
                pass

    home = os.path.expanduser("~")
    candidates.append(os.path.join(home, "Dropbox"))
    if sys.platform == "darwin":
        cloud_storage = os.path.join(home, "Library", "CloudStorage")
        if os.path.isdir(cloud_storage):
            for entry in os.listdir(cloud_storage):
                if "Dropbox" in entry:
                    candidates.append(os.path.join(cloud_storage, entry))
    return candidates


def _detect_gdrive_paths() -> List[str]:
    candidates: List[str] = []
    home = os.path.expanduser("~")
    candidates.extend([
        os.path.join(home, "Google Drive"),
        os.path.join(home, "GoogleDrive"),
        os.path.join(home, "My Drive"),
    ])

    if sys.platform == "win32":
        # Google Drive for Desktop frequently mounts G:\My Drive, H:\My Drive, etc.
        for letter in string.ascii_uppercase:
            if letter in ("A", "B", "C"):
                continue
            my_drive = f"{letter}:\\My Drive"
            if os.path.isdir(my_drive):
                candidates.append(my_drive)
    elif sys.platform == "darwin":
        cloud_storage = os.path.join(home, "Library", "CloudStorage")
        if os.path.isdir(cloud_storage):
            for entry in os.listdir(cloud_storage):
                if entry.startswith("GoogleDrive"):
                    my_drive = os.path.join(cloud_storage, entry, "My Drive")
                    candidates.append(my_drive if os.path.isdir(my_drive) else os.path.join(cloud_storage, entry))
    return candidates


def _detect_other_cloud_paths() -> List[tuple]:
    home = os.path.expanduser("~")
    checks = [
        ("icloud", "iCloud Drive", [
            os.path.join(home, "iCloudDrive"),
            os.path.join(home, "Library", "Mobile Documents", "com~apple~CloudDocs"),
        ]),
        ("box", "Box", [os.path.join(home, "Box"), os.path.join(home, "Box Sync")]),
        ("pcloud", "pCloud Drive", [os.path.join(home, "pCloudDrive"), "P:\\"]),
        ("mega", "MEGA", [os.path.join(home, "MEGA")]),
        ("nextcloud", "Nextcloud", [os.path.join(home, "Nextcloud")]),
    ]
    found: List[tuple] = []
    for pid, label, paths in checks:
        for p in paths:
            if p and os.path.isdir(p):
                found.append((pid, label, p))
                break
    return found


def detect_cloud_providers() -> List[Dict[str, Any]]:
    """
    Discover active desktop cloud-sync directories (OneDrive, Google Drive,
    Dropbox, iCloud Drive, Box, MEGA, Nextcloud, pCloud).

    Returns list of dicts:
        {"id": str, "name": str, "root_path": str, "backup_dir": str, "detected": bool}
    """
    providers: List[Dict[str, Any]] = []
    seen_paths = set()

    def _add(pid: str, name: str, raw_paths: List[str]):
        for p in raw_paths:
            if not p:
                continue
            norm = os.path.abspath(p)
            if os.path.isdir(norm) and norm.lower() not in seen_paths:
                seen_paths.add(norm.lower())
                providers.append({
                    "id": pid,
                    "name": name,
                    "root_path": norm,
                    "backup_dir": os.path.join(norm, BACKUP_SUBFOLDER_NAME),
                    "detected": True,
                })

    _add("onedrive", "Microsoft OneDrive", _detect_onedrive_paths())
    _add("gdrive", "Google Drive", _detect_gdrive_paths())
    _add("dropbox", "Dropbox", _detect_dropbox_paths())
    for pid, label, path in _detect_other_cloud_paths():
        _add(pid, label, [path])

    return providers


def build_cloud_backup_filename(prefix: str = "series_database_cloud_backup") -> str:
    return f"{prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.sqlite3"


def list_cloud_backups(backup_dir: str) -> List[Dict[str, Any]]:
    """
    List backup SQLite files in a cloud backup directory, newest first.
    """
    if not backup_dir or not os.path.isdir(backup_dir):
        return []

    results: List[Dict[str, Any]] = []
    for name in os.listdir(backup_dir):
        lower = name.lower()
        if not (lower.endswith(".sqlite3") or lower.endswith(".db") or lower.endswith(".bak")):
            continue
        full = os.path.join(backup_dir, name)
        if not os.path.isfile(full):
            continue
        stat = os.stat(full)
        results.append({
            "filename": name,
            "path": full,
            "size_bytes": stat.st_size,
            "modified_ts": stat.st_mtime,
            "modified_str": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        })

    results.sort(key=lambda item: item["modified_ts"], reverse=True)
    return results


def normalize_cloud_download_url(raw_url: str) -> str:
    """
    Convert common Dropbox / Google Drive / OneDrive share links into direct
    binary download URLs. Raises ValueError for empty or non-HTTP(S) links.
    """
    cleaned = str(raw_url or "").strip()
    if not cleaned:
        raise ValueError("Please enter a cloud backup URL or share link.")

    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL must start with https:// or http://.")

    host = parsed.netloc.lower()

    # Dropbox share URL -> force dl=1
    if "dropbox.com" in host:
        qs = parse_qs(parsed.query, keep_blank_values=True)
        qs["dl"] = ["1"]
        new_query = urlencode(qs, doseq=True)
        return urlunparse(parsed._replace(query=new_query))

    # Google Drive share URL -> uc?export=download&id=<FILE_ID>
    if "drive.google.com" in host:
        match = re.search(r"/file/d/([a-zA-Z0-9_-]+)", parsed.path)
        if match:
            file_id = match.group(1)
            return f"https://drive.google.com/uc?export=download&id={file_id}"
        qs = parse_qs(parsed.query)
        if "id" in qs and qs["id"]:
            return f"https://drive.google.com/uc?export=download&id={qs['id'][0]}"

    # OneDrive web share link -> append download=1 if not present
    if "onedrive.live.com" in host or "sharepoint.com" in host:
        qs = parse_qs(parsed.query, keep_blank_values=True)
        if "download" not in qs:
            qs["download"] = ["1"]
            return urlunparse(parsed._replace(query=urlencode(qs, doseq=True)))

    return cleaned
