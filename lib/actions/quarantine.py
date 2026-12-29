"""Quarantine + undo.

Nothing is ever deleted. Selected items are moved into ``state/quarantine/<batch>/files``
with a manifest so every batch can be restored in one click.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from ..recount import recount_scan
from ..store import (
    is_safe_id,
    load_scan,
    new_quarantine_id,
    now_iso,
    quarantine_dir,
    read_json,
    save_scan,
    state_dir,
    write_json,
)


def _inside(path: str, root: str) -> bool:
    try:
        a = os.path.normcase(os.path.abspath(path))
        b = os.path.normcase(os.path.abspath(root))
        return os.path.commonpath([a, b]) == b and a != b
    except ValueError:
        return False


def _inside_state(path: str) -> bool:
    try:
        a = os.path.normcase(os.path.abspath(path))
        b = os.path.normcase(os.path.abspath(str(state_dir())))
        return os.path.commonpath([a, b]) == b
    except ValueError:
        return False


def _manifest_path(quarantine_id: str) -> Path:
    if not is_safe_id(quarantine_id):
        raise ValueError("Invalid quarantine id")
    return quarantine_dir() / quarantine_id / "manifest.json"


def load_manifest(quarantine_id: str) -> dict | None:
    data = read_json(_manifest_path(quarantine_id))
    return data if isinstance(data, dict) else None


def list_manifests() -> list[dict]:
    out: list[dict] = []
    directory = quarantine_dir()
    for path in sorted(directory.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        data = read_json(path)
        if not isinstance(data, dict):
            continue
        items = data.get("items", [])
        out.append(
            {
                "id": data.get("id"),
                "created_at": data.get("created_at"),
                "scan_id": data.get("scan_id"),
                "count": len(items),
                "remaining": sum(1 for i in items if not i.get("restored_at")),
                "bytes": sum(int(i.get("size", 0)) for i in items if not i.get("restored_at")),
                "total_bytes": data.get("total_bytes", 0),
                "restored": bool(data.get("restored")),
                "items": items,
            }
        )
    return out


def quarantine_items(scan_id: str, item_ids) -> dict:
    """Move the selected active items of a scan into a new quarantine batch."""
    scan = load_scan(scan_id)
    if scan is None:
        raise ValueError("Scan not found")
    wanted = list(dict.fromkeys(item_ids or []))
    if not wanted:
        raise ValueError("No items selected")
    by_id = {item["id"]: item for item in scan.get("items", [])}
    roots = scan.get("roots", []) or []
    quarantine_id = new_quarantine_id()
    batch_dir = quarantine_dir() / quarantine_id
    files_dir = batch_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)

    moved: list[dict] = []
    errors: list[str] = []
    index = 0
    for item_id in wanted:
        item = by_id.get(item_id)
        if item is None:
            errors.append("Item not found in this scan")
            continue
        if item.get("status", "active") != "active":
            errors.append(f"{item.get('title', item_id)}: already handled")
            continue
        if item.get("action") != "quarantine" or item.get("keep"):
            errors.append(f"{item.get('title', item_id)}: not movable")
            continue
        path = item.get("path") or ""
        if not path or not os.path.exists(path):
            errors.append(f"{item.get('title', item_id)}: no longer exists")
            continue
        if _inside_state(path) or not any(_inside(path, root) for root in roots):
            errors.append(f"{item.get('title', item_id)}: outside the scanned folders")
            continue
        index += 1
        is_dir = bool(item.get("is_dir")) or os.path.isdir(path)
        base = os.path.basename(path.rstrip("\\/")) or "item"
        destination = files_dir / f"{index:04d}-{base}"
        try:
            shutil.move(path, str(destination))
        except Exception as exc:
            errors.append(f"{item.get('title', item_id)}: {exc}")
            continue
        moved.append(
            {
                "item_id": item_id,
                "original_path": path,
                "quarantined_path": str(destination),
                "name": base,
                "size": int(item.get("size", 0) or 0),
                "reclaimable": int(item.get("reclaimable", 0) or 0),
                "category": item.get("category"),
                "kind": item.get("kind"),
                "is_dir": is_dir,
                "restored_at": None,
            }
        )
        item["status"] = "quarantined"
        item["quarantine_id"] = quarantine_id

    if not moved:
        try:
            files_dir.rmdir()
            batch_dir.rmdir()
        except OSError:
            pass
        raise ValueError("Nothing was quarantined. " + ("; ".join(errors[:3]) if errors else "Items may have moved already."))

    manifest = {
        "id": quarantine_id,
        "created_at": now_iso(),
        "scan_id": scan_id,
        "files_dir": str(files_dir),
        "items": moved,
        "total_bytes": sum(i["reclaimable"] for i in moved),
        "errors": errors,
        "restored": False,
        "restored_at": None,
    }
    write_json(batch_dir / "manifest.json", manifest, pretty=True)
    recount_scan(scan)
    save_scan(scan)
    result = dict(manifest)
    result["count"] = len(moved)
    return result


def restore(quarantine_id: str, item_ids=None) -> dict:
    """Put quarantined items back where they came from. Safe to call repeatedly."""
    manifest = load_manifest(quarantine_id)
    if manifest is None:
        raise ValueError("Quarantine batch not found")
    wanted = set(item_ids) if item_ids else None
    restored = 0
    errors: list[str] = []
    total_remaining = 0
    for entry in manifest.get("items", []):
        if entry.get("restored_at"):
            continue
        if wanted is not None and entry.get("item_id") not in wanted:
            total_remaining += 1
            continue
        source = entry.get("quarantined_path", "")
        destination = entry.get("original_path", "")
        if not source or not os.path.exists(source):
            errors.append(f"{entry.get('name', 'item')}: quarantined copy is missing")
            total_remaining += 1
            continue
        if os.path.exists(destination):
            errors.append(f"{entry.get('name', 'item')}: a file already exists at the original path")
            total_remaining += 1
            continue
        try:
            parent = os.path.dirname(destination)
            if parent:
                os.makedirs(parent, exist_ok=True)
            shutil.move(source, destination)
        except Exception as exc:
            errors.append(f"{entry.get('name', 'item')}: {exc}")
            total_remaining += 1
            continue
        entry["restored_at"] = now_iso()
        restored += 1

        scan = load_scan(manifest.get("scan_id", "")) if manifest.get("scan_id") else None
        if scan is not None:
            for item in scan.get("items", []):
                if item.get("id") == entry.get("item_id"):
                    # Undo means undo: the item is clutter again and can be re-selected.
                    item["status"] = "active"
                    item.pop("quarantine_id", None)
                    break
            recount_scan(scan)
            save_scan(scan)

    if total_remaining == 0 and all(e.get("restored_at") for e in manifest.get("items", [])):
        manifest["restored"] = True
        manifest["restored_at"] = now_iso()
    write_json(_manifest_path(quarantine_id), manifest, pretty=True)
    return {
        "quarantine_id": quarantine_id,
        "restored_count": restored,
        "remaining": total_remaining,
        "errors": errors,
        "manifest": manifest,
    }
