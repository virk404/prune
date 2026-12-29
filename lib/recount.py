"""Re-derive a scan's live numbers from the status of its items.

A scan is a snapshot, but the user keeps acting on it: quarantining moves clutter out,
undoing puts it back, cleaning saves a copy. ``recount_scan`` refreshes the category
summaries, the top-level summary and the score so the dashboard reflects what is *still*
in the folders rather than what was there when the scan started.

``total_bytes`` (the size of everything scanned) is deliberately left at its scan-time
value so the score stays comparable before and after a cleanup.
"""

from __future__ import annotations

from .score import compute_score


def _is_active(item: dict) -> bool:
    return item.get("status", "active") == "active"


def _int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def recount_scan(scan: dict) -> dict:
    items = scan.get("items", []) or []
    cats = scan.get("category_summary") or {}
    total_bytes = _int((scan.get("summary") or {}).get("total_bytes", 0))

    def active_quarantine(category: str) -> list[dict]:
        return [
            i for i in items
            if i.get("category") == category and _is_active(i) and i.get("action") == "quarantine"
        ]

    files_cat = cats.get("files")
    if isinstance(files_cat, dict) and files_cat.get("assessed"):
        dup_removable = [i for i in active_quarantine("files") if i.get("kind") == "duplicate_file" and not i.get("keep")]
        large = [i for i in active_quarantine("files") if i.get("kind") == "large_file"]
        installers = [i for i in active_quarantine("files") if i.get("kind") == "old_installer"]
        empty = [i for i in active_quarantine("files") if i.get("kind") == "empty_folder"]
        files_cat["duplicate_groups"] = len({i.get("group") or i.get("id") for i in dup_removable})
        files_cat["duplicate_removable"] = len(dup_removable)
        files_cat["duplicate_bytes"] = sum(_int(i.get("reclaimable")) for i in dup_removable)
        files_cat["large_count"] = len(large)
        files_cat["large_bytes"] = sum(_int(i.get("size")) for i in large)
        files_cat["installer_count"] = len(installers)
        files_cat["installer_bytes"] = sum(_int(i.get("size")) for i in installers)
        files_cat["empty_folder_count"] = len(empty)

    photos_cat = cats.get("photos")
    if isinstance(photos_cat, dict) and photos_cat.get("assessed"):
        extras = [
            i for i in active_quarantine("photos")
            if i.get("kind") in ("photo_duplicate", "photo_similar") and not i.get("keep")
        ]
        blurry = [i for i in active_quarantine("photos") if i.get("kind") == "blurry_photo"]
        photos_cat["duplicate_groups"] = len({i.get("group") or i.get("id") for i in extras})
        photos_cat["duplicate_removable"] = len(extras)
        photos_cat["duplicate_photos"] = len(extras)
        photos_cat["duplicate_bytes"] = sum(_int(i.get("reclaimable")) for i in extras)
        photos_cat["blurry_count"] = len(blurry)
        photos_cat["blurry_bytes"] = sum(_int(i.get("size")) for i in blurry)

    for cat, info in cats.items():
        if not isinstance(info, dict) or not info.get("assessed"):
            continue
        active = [i for i in items if i.get("category") == cat and _is_active(i)]
        movable = [i for i in active if i.get("action") == "quarantine"]
        safe = [i for i in movable if i.get("safe") and not i.get("keep")]
        info["reclaimable_bytes"] = sum(_int(i.get("reclaimable")) for i in movable)
        info["safe_count"] = len(safe)
        info["safe_bytes"] = sum(_int(i.get("reclaimable")) for i in safe)
        if cat in ("files", "photos"):
            info["remaining"] = len(movable)
        elif cat == "leaks":
            # A cleaned copy does not change the original, so an unclean file still counts.
            info["remaining"] = sum(1 for i in active if not (i.get("details") or {}).get("cleaned"))
        else:
            info["remaining"] = len(active)

    reclaimable = [
        i for i in items
        if _is_active(i) and i.get("action") == "quarantine" and _int(i.get("reclaimable")) > 0
    ]
    safe = [
        i for i in items
        if _is_active(i) and i.get("action") == "quarantine" and i.get("safe") and not i.get("keep")
    ]
    quarantined = [i for i in items if i.get("status") == "quarantined"]
    summary = scan.setdefault("summary", {})
    summary["reclaimable_bytes"] = sum(_int(i.get("reclaimable")) for i in reclaimable)
    summary["reclaimable_count"] = len(reclaimable)
    summary["safe_count"] = len(safe)
    summary["safe_bytes"] = sum(_int(i.get("reclaimable")) for i in safe)
    summary["quarantined_count"] = len(quarantined)
    summary["quarantined_bytes"] = sum(_int(i.get("reclaimable")) for i in quarantined)
    summary["cleaned_count"] = sum(1 for i in items if i.get("status") == "cleaned")
    summary["items"] = len(items)
    scan["score"] = compute_score(summary, cats, total_bytes)
    return scan
