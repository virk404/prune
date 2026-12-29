"""Scan orchestrator: walks the chosen folders once and runs the selected scanners."""

from __future__ import annotations

import os
from pathlib import Path

from ..recount import recount_scan
from ..store import VERSION, fmt_bytes, fmt_count, new_scan_id, now_iso, save_scan
from ..walk import normalize_roots, walk_tree
from . import files as files_scanner
from . import inbox as inbox_scanner
from . import leaks as leaks_scanner
from . import photos as photos_scanner

CATEGORIES = ("files", "photos", "leaks", "inbox")
CATEGORY_LABELS = {
    "files": "Files",
    "photos": "Photos",
    "leaks": "Leaky files",
    "inbox": "Inbox",
}


def run_scan(roots, categories=None, inbox_path=None, *, save: bool = True) -> dict:
    if categories is None:
        selected = list(CATEGORIES)
    else:
        selected = []
        for cat in categories:
            cat = str(cat).strip().lower()
            if cat in CATEGORIES and cat not in selected:
                selected.append(cat)
        selected.sort(key=CATEGORIES.index)
    if not selected:
        raise ValueError("Pick at least one category to scan.")

    valid_roots, root_errors = normalize_roots(roots)

    inbox_source = None
    clean_inbox = None
    if inbox_path is not None and str(inbox_path).strip():
        candidate = os.path.abspath(os.path.expandvars(str(inbox_path).strip()))
        if not os.path.exists(candidate):
            if "inbox" in selected and not valid_roots:
                raise ValueError(f"Inbox path not found: {inbox_path}")
            root_errors.append(f"Inbox path not found: {inbox_path}")
        else:
            inbox_source = candidate
            clean_inbox = candidate

    if not valid_roots and not (inbox_source and "inbox" in selected):
        if root_errors:
            raise ValueError(" ".join(root_errors))
        raise ValueError("Pick at least one existing folder to scan.")

    tree = (
        walk_tree(valid_roots)
        if valid_roots
        else {"files": [], "dirs": [], "notes": [], "errors": []}
    )

    notes: list[str] = list(tree.get("notes", []))
    errors: list[str] = list(root_errors) + list(tree.get("errors", []))
    items: list[dict] = []
    categories_out: dict[str, dict] = {}

    photo_exts = photos_scanner.IMAGE_EXTS if "photos" in selected else None
    runners = {
        "files": lambda: files_scanner.scan(tree, valid_roots, exclude_exts=photo_exts),
        "photos": lambda: photos_scanner.scan(tree, valid_roots),
        "leaks": lambda: leaks_scanner.scan(tree, valid_roots),
        "inbox": lambda: inbox_scanner.scan(tree, valid_roots, inbox_source),
    }

    for cat in selected:
        try:
            result = runners[cat]()
        except Exception as exc:  # one failing scanner must not sink the whole scan
            errors.append(f"{CATEGORY_LABELS[cat]} scanner failed: {exc}")
            categories_out[cat] = {"assessed": False, "error": str(exc)}
            continue
        cat_items = result.get("items", [])
        items.extend(cat_items)
        summary = dict(result.get("summary") or {})
        summary["assessed"] = bool(result.get("assessed", True))
        summary["label"] = CATEGORY_LABELS[cat]
        summary["items"] = len(cat_items)
        summary["reclaimable_bytes"] = sum(i.get("reclaimable", 0) for i in cat_items if i.get("action") == "quarantine")
        active_safe = [
            i for i in cat_items
            if i.get("safe") and i.get("action") == "quarantine" and i.get("status", "active") == "active"
        ]
        summary["safe_count"] = len(active_safe)
        summary["safe_bytes"] = sum(i.get("reclaimable", 0) for i in active_safe)
        if not summary.get("assessed", True):
            # drop meaningless zeros from not-assessed summaries; keep notes
            summary = {
                "assessed": False,
                "label": CATEGORY_LABELS[cat],
                "items": 0,
                "reclaimable_bytes": 0,
                "safe_count": 0,
                "safe_bytes": 0,
            }
        categories_out[cat] = summary
        notes.extend(result.get("notes", []))
        errors.extend(result.get("errors", []))

    # de-duplicate notes/errors while keeping order
    seen = set()
    notes = [n for n in notes if not (n in seen or seen.add(n))]
    seen = set()
    errors = [e for e in errors if not (e in seen or seen.add(e))]

    total_files = len(tree.get("files", []))
    total_bytes = sum(f["size"] for f in tree.get("files", []))
    reclaim_items = [i for i in items if i.get("action") == "quarantine" and i.get("reclaimable", 0) > 0]
    active_safe = [
        i for i in items
        if i.get("safe") and i.get("action") == "quarantine" and i.get("status", "active") == "active"
    ]
    summary = {
        "total_files": total_files,
        "total_bytes": total_bytes,
        "scanned_folders": [str(p) for p in valid_roots],
        "inbox_path": clean_inbox,
        "reclaimable_bytes": sum(i.get("reclaimable", 0) for i in reclaim_items),
        "reclaimable_count": len(reclaim_items),
        "safe_count": len(active_safe),
        "safe_bytes": sum(i.get("reclaimable", 0) for i in active_safe),
        "items": len(items),
    }
    scan = {
        "version": VERSION,
        "id": new_scan_id(),
        "created_at": now_iso(),
        "roots": [str(p) for p in valid_roots],
        "inbox_path": clean_inbox,
        "categories": selected,
        "category_summary": categories_out,
        "notes": notes,
        "errors": errors,
        "items": items,
        "summary": summary,
        "score": {},
    }
    # Derive the score, live totals and per-category "remaining" counts from the items.
    # The same function runs again after every quarantine / restore so the numbers stay true.
    recount_scan(scan)
    if save:
        save_scan(scan)
    return scan


def describe_scan(scan: dict) -> str:
    """Compact human summary for the CLI."""
    summary = scan.get("summary", {})
    score = scan.get("score", {})
    lines = []
    lines.append(
        f"Clutter score: {score.get('value', 0)}/100 ({score.get('verdict', '')})  ·  "
        f"Reclaimable: {fmt_bytes(summary.get('reclaimable_bytes', 0))} in {fmt_count(summary.get('reclaimable_count', 0))} item(s)"
    )
    lines.append(
        f"Scanned {fmt_count(summary.get('total_files', 0))} files ({fmt_bytes(summary.get('total_bytes', 0))})"
        + (f" · inbox: {os.path.basename(summary['inbox_path'])}" if summary.get("inbox_path") else "")
    )
    cat_summaries = scan.get("category_summary") or {}
    for cat in scan.get("categories", []):
        info = cat_summaries.get(cat, {})
        if not info:
            continue
        label = info.get("label", cat)
        if not info.get("assessed"):
            lines.append(f"  {label:<12} not scanned")
            continue
        if cat == "files":
            lines.append(
                f"  {label:<12} {info.get('duplicate_groups', 0)} duplicate group(s) · {info.get('large_count', 0)} large · "
                f"{info.get('installer_count', 0)} old installer(s) · {info.get('empty_folder_count', 0)} empty folder(s) · "
                f"{fmt_bytes(info.get('reclaimable_bytes', 0))} reclaimable"
            )
        elif cat == "photos":
            lines.append(
                f"  {label:<12} {info.get('photos_scanned', 0)} photo(s) · {info.get('duplicate_groups', 0)} duplicate group(s) · "
                f"{info.get('blurry_count', 0)} blurry · {fmt_bytes(info.get('reclaimable_bytes', 0))} reclaimable"
            )
        elif cat == "leaks":
            lines.append(
                f"  {label:<12} {info.get('files_flagged', 0)} file(s) with metadata · {info.get('risky_files', 0)} risky · "
                f"{info.get('hidden_files', 0)} with hidden content · {info.get('cleanable_files', 0)} cleanable"
            )
        elif cat == "inbox":
            lines.append(
                f"  {label:<12} {fmt_count(info.get('messages', 0))} email(s) · {info.get('senders', 0)} sender(s) · "
                f"{info.get('newsletter_senders', 0)} newsletter sender(s) · {info.get('newsletter_messages', 0)} bulk email(s)"
            )
    for note in scan.get("notes", []):
        lines.append(f"  note: {note}")
    for err in scan.get("errors", [])[:6]:
        lines.append(f"  error: {err}")
    return "\n".join(lines)
