"""Save a cleaned copy of a leaky file into state/cleaned. Originals are untouched."""

from __future__ import annotations

import os
from pathlib import Path

from ..scanners import leaks
from ..store import cleaned_dir, load_scan, now_iso, save_scan


def _unique_path(directory: Path, source_name: str) -> Path:
    stem, ext = os.path.splitext(source_name)
    candidate = directory / f"{stem}-cleaned{ext}"
    counter = 1
    while candidate.exists():
        counter += 1
        candidate = directory / f"{stem}-cleaned-{counter}{ext}"
    return candidate


def _inside(path: str, root: str) -> bool:
    try:
        a = os.path.normcase(os.path.abspath(path))
        b = os.path.normcase(os.path.abspath(root))
        return os.path.commonpath([a, b]) == b and a != b
    except ValueError:
        return False


def clean_file_copy(source_path: str) -> dict:
    source = os.path.abspath(source_path)
    if not os.path.isfile(source):
        raise ValueError("File not found")
    out = _unique_path(cleaned_dir(), os.path.basename(source))
    result = leaks.clean_file(source, str(out))
    result["source"] = source
    result["name"] = out.name
    return result


def clean_scan_item(scan_id: str, item_id: str) -> tuple[dict, dict]:
    """Clean the file behind a scan item, updating and saving the scan. Returns (item, clean result)."""
    scan = load_scan(scan_id)
    if scan is None:
        raise ValueError("Scan not found")
    target = None
    for item in scan.get("items", []):
        if item.get("id") == item_id:
            target = item
            break
    if target is None:
        raise ValueError("Item not found in this scan")
    if target.get("category") != "leaks" or target.get("action") != "clean":
        raise ValueError("This item is not a cleanable file")
    details = target.get("details") or {}
    if not details.get("cleanable"):
        raise ValueError(details.get("clean_note") or "This file cannot be cleaned automatically")
    path = target.get("path") or ""
    if not path or not os.path.isfile(path):
        raise ValueError("The original file no longer exists")
    if not any(_inside(path, root) for root in scan.get("roots", []) or []):
        raise ValueError("File is outside the scanned folders")
    previous = details.get("cleaned") or {}
    prev_path = previous.get("path") if isinstance(previous, dict) else None
    if prev_path and os.path.isfile(prev_path):
        return target, {"path": prev_path, "removed": previous.get("removed", []), "reused": True}
    result = clean_file_copy(path)
    details["cleaned"] = {
        "path": result["path"],
        "name": os.path.basename(result["path"]),
        "removed": result.get("removed", []),
        "created_at": now_iso(),
    }
    target["details"] = details
    target["status"] = "cleaned"
    save_scan(scan)
    return target, result
