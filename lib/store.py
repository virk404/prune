"""State directory, ids and JSON persistence for Prune.

Everything Prune remembers lives in ``state/`` (or ``$PRUNE_STATE_DIR``):
scans, quarantine manifests, cleaned copies and thumbnails. Nothing is sent anywhere.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

APP_NAME = "Prune"
VERSION = "0.1.0"
REPO_ROOT = Path(__file__).resolve().parent.parent

_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")


# --------------------------------------------------------------------------- state dirs


def _app_root() -> Path:
    """Folder that owns ``state/``: the repo folder, or the folder holding the frozen exe."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return REPO_ROOT


def state_dir() -> Path:
    env = os.environ.get("PRUNE_STATE_DIR")
    base = Path(env).expanduser() if env else _app_root() / "state"
    return base


def scans_dir() -> Path:
    return _ensure(state_dir() / "scans")


def quarantine_dir() -> Path:
    return _ensure(state_dir() / "quarantine")


def cleaned_dir() -> Path:
    return _ensure(state_dir() / "cleaned")


def thumbs_dir() -> Path:
    return _ensure(state_dir() / "thumbs")


def _ensure(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


# --------------------------------------------------------------------------- helpers


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def make_item_id(category: str, kind: str, key: str) -> str:
    digest = hashlib.sha1(str(key).encode("utf-8", "replace")).hexdigest()[:12]
    return f"{category}:{kind}:{digest}"


def new_scan_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)


def new_quarantine_id() -> str:
    return "q-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)


def is_safe_id(value: str) -> bool:
    return bool(value) and bool(_SAFE_ID.match(value))


def fmt_bytes(n: float) -> str:
    n = float(n or 0)
    if n < 1024:
        return f"{int(n)} B"
    units = ["KB", "MB", "GB", "TB"]
    value = n
    for unit in units:
        value /= 1024.0
        if value < 1024 or unit == units[-1]:
            if value >= 100:
                return f"{value:.0f} {unit}"
            if value >= 10:
                return f"{value:.1f} {unit}"
            return f"{value:.2f} {unit}"
    return f"{n:.0f} B"


def fmt_count(n: int) -> str:
    return f"{int(n):,}"


# --------------------------------------------------------------------------- json io


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp_name, path)
    finally:
        try:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
        except OSError:
            pass


def write_json(path: Path, data: Any, *, pretty: bool = False) -> None:
    if pretty:
        text = json.dumps(data, ensure_ascii=False, indent=2)
    else:
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    _atomic_write_text(Path(path), text)


def read_json(path: Path, default: Any = None) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return default
    except (OSError, ValueError):
        return default


# --------------------------------------------------------------------------- scans


def _scan_path(scan_id: str) -> Path:
    if not is_safe_id(scan_id):
        raise ValueError("Invalid scan id")
    return scans_dir() / f"{scan_id}.json"


def save_scan(scan: dict) -> None:
    write_json(_scan_path(scan["id"]), scan)


def load_scan(scan_id: str) -> dict | None:
    data = read_json(_scan_path(scan_id))
    if not isinstance(data, dict):
        return None
    return data


def delete_scan(scan_id: str) -> bool:
    path = _scan_path(scan_id)
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return False


def list_scans(limit: int = 30) -> list[dict]:
    """Return lightweight summaries of saved scans, newest first."""
    items: list[dict] = []
    directory = scans_dir()
    for path in sorted(directory.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        if len(items) >= limit:
            break
        data = read_json(path)
        if not isinstance(data, dict) or "id" not in data:
            continue
        summary = data.get("summary") or {}
        score = data.get("score") or {}
        items.append(
            {
                "id": data["id"],
                "created_at": data.get("created_at"),
                "roots": data.get("roots", []),
                "inbox_path": data.get("inbox_path"),
                "categories": data.get("categories", []),
                "score": score.get("value", 0),
                "verdict": score.get("verdict", ""),
                "reclaimable_bytes": summary.get("reclaimable_bytes", 0),
                "reclaimable_count": summary.get("reclaimable_count", 0),
                "total_files": summary.get("total_files", 0),
                "total_bytes": summary.get("total_bytes", 0),
                "item_count": len(data.get("items", [])),
            }
        )
    return items


def latest_scan_id() -> str | None:
    scans = list_scans(limit=1)
    return scans[0]["id"] if scans else None


def update_scan_items(scan_id: str, item_ids, **fields) -> dict | None:
    """Set fields on the given items of a scan and persist it."""
    scan = load_scan(scan_id)
    if scan is None:
        return None
    wanted = set(item_ids)
    for item in scan.get("items", []):
        if item.get("id") in wanted:
            item.update(fields)
    save_scan(scan)
    return scan
