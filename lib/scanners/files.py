"""Files scanner: exact duplicates, large files, old installers, empty folders."""

from __future__ import annotations

import hashlib
import os
import time
from collections import defaultdict

from ..store import make_item_id

LARGE_BYTES = 100 * 1024 * 1024  # 100 MB
INSTALLER_EXTS = {".exe", ".msi", ".msix", ".msp"}
INSTALLER_AGE_DAYS = 180
HEAD_BYTES = 64 * 1024
CHUNK = 1024 * 1024


def _head_hash(path: str, size: int) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        digest.update(handle.read(min(HEAD_BYTES, size)))
    return digest.hexdigest()


def _full_hash(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(CHUNK)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _empty_folder_paths(dirs: list[str], files: list[dict]) -> list[str]:
    """Folders with no files anywhere below them; returns top-most such folders."""
    direct_file_dirs = {os.path.dirname(f["path"]) for f in files}
    dir_set = set(dirs)
    children: dict[str, list[str]] = defaultdict(list)
    for folder in dirs:
        parent = os.path.dirname(folder)
        if parent and parent != folder and parent in dir_set:
            children[parent].append(folder)

    fileless: dict[str, bool] = {}
    for folder in sorted(dirs, key=lambda d: d.count(os.sep), reverse=True):
        if folder in direct_file_dirs:
            fileless[folder] = False
            continue
        kids = children.get(folder, [])
        fileless[folder] = all(fileless.get(kid, False) for kid in kids)

    result: list[str] = []
    for folder in dirs:
        if not fileless.get(folder):
            continue
        parent = os.path.dirname(folder)
        if parent in dir_set and fileless.get(parent):
            continue  # parent is also empty and will be moved as a whole
        result.append(folder)
    return sorted(result, key=lambda d: d.lower())


def scan(tree: dict, roots=None, exclude_exts=None) -> dict:
    """Find file clutter.

    ``exclude_exts`` keeps extensions out of duplicate detection — the photo scanner
    passes its image extensions here when it is running too, so a duplicate photo is
    reported once (under Photos) instead of being claimed by both tabs.
    """
    files: list[dict] = tree.get("files", [])
    dirs: list[str] = tree.get("dirs", [])
    exclude = set(exclude_exts or ())
    notes: list[str] = []
    errors: list[str] = []
    items: list[dict] = []

    # ---- exact duplicates: size bucket -> head hash -> full SHA-256 ------------
    by_size: dict[int, list[dict]] = defaultdict(list)
    for f in files:
        if f["size"] > 0 and f["ext"] not in exclude:
            by_size[f["size"]].append(f)

    candidate_groups: list[list[dict]] = []
    for group in by_size.values():
        if len(group) < 2:
            continue
        by_head: dict[str, list[dict]] = defaultdict(list)
        for f in group:
            try:
                by_head[_head_hash(f["path"], f["size"])].append(f)
            except OSError as exc:
                errors.append(f"Cannot read {f['path']}: {exc.strerror or exc}")
        for sub in by_head.values():
            if len(sub) >= 2:
                candidate_groups.append(sub)

    dup_groups: list[tuple[str, list[dict]]] = []
    for group in candidate_groups:
        by_full: dict[str, list[dict]] = defaultdict(list)
        for f in group:
            try:
                by_full[_full_hash(f["path"])].append(f)
            except OSError as exc:
                errors.append(f"Cannot read {f['path']}: {exc.strerror or exc}")
        for sha, same in by_full.items():
            if len(same) >= 2:
                same_sorted = sorted(same, key=lambda f: (f["mtime"], len(f["path"]), f["path"].lower()))
                dup_groups.append((sha, same_sorted))

    dup_groups.sort(key=lambda pair: (-(pair[1][0]["size"] * (len(pair[1]) - 1)), pair[1][0]["name"].lower()))

    dup_paths: set[str] = set()
    duplicate_bytes = 0
    duplicate_removable = 0
    for sha, same in dup_groups:
        keep = same[0]
        group_id = make_item_id("files", "dupegroup", sha)
        group_bytes = keep["size"] * (len(same) - 1)
        duplicate_bytes += group_bytes
        duplicate_removable += len(same) - 1
        for index, f in enumerate(same):
            dup_paths.add(f["path"])
            is_keep = index == 0
            item = {
                "id": make_item_id("files", "dupe", f["path"]),
                "category": "files",
                "kind": "duplicate_file",
                "title": f["name"],
                "path": f["path"],
                "size": f["size"],
                "reclaimable": 0 if is_keep else f["size"],
                "safe": not is_keep,
                "action": "keep" if is_keep else "quarantine",
                "keep": is_keep,
                "group": group_id,
                "is_dir": False,
                "reason": (
                    "Suggested keep — oldest copy in this duplicate group"
                    if is_keep
                    else f"Exact copy — SHA-256 identical to “{keep['name']}”"
                ),
                "details": {
                    "group": group_id,
                    "group_size": len(same),
                    "group_reclaimable": group_bytes,
                    "keep_path": keep["path"],
                    "sha256": sha,
                    "mtime": f["mtime"],
                    "ext": f["ext"],
                },
                "status": "active",
            }
            items.append(item)

    # ---- old installers ---------------------------------------------------------
    now = time.time()
    installer_paths: set[str] = set()
    installer_items: list[dict] = []
    for f in files:
        if f["ext"] not in INSTALLER_EXTS or f["path"] in dup_paths:
            continue
        age_days = (now - f["mtime"]) / 86400.0
        if age_days < INSTALLER_AGE_DAYS:
            continue
        installer_paths.add(f["path"])
        installer_items.append(
            {
                "id": make_item_id("files", "installer", f["path"]),
                "category": "files",
                "kind": "old_installer",
                "title": f["name"],
                "path": f["path"],
                "size": f["size"],
                "reclaimable": f["size"],
                "safe": False,
                "action": "quarantine",
                "keep": False,
                "group": None,
                "is_dir": False,
                "reason": f"Installer older than {INSTALLER_AGE_DAYS} days (last modified {age_days:.0f} days ago)",
                "details": {"mtime": f["mtime"], "age_days": round(age_days), "ext": f["ext"]},
                "status": "active",
            }
        )
    installer_items.sort(key=lambda i: -i["size"])
    items.extend(installer_items)

    # ---- large files ------------------------------------------------------------
    large_items: list[dict] = []
    for f in files:
        if f["size"] < LARGE_BYTES or f["path"] in dup_paths or f["path"] in installer_paths:
            continue
        large_items.append(
            {
                "id": make_item_id("files", "large", f["path"]),
                "category": "files",
                "kind": "large_file",
                "title": f["name"],
                "path": f["path"],
                "size": f["size"],
                "reclaimable": f["size"],
                "safe": False,
                "action": "quarantine",
                "keep": False,
                "group": None,
                "is_dir": False,
                "reason": "Large file — over 100 MB, worth a look",
                "details": {"mtime": f["mtime"], "ext": f["ext"]},
                "status": "active",
            }
        )
    large_items.sort(key=lambda i: -i["size"])
    items.extend(large_items)

    # ---- empty folders ----------------------------------------------------------
    empty_items: list[dict] = []
    for folder in _empty_folder_paths(dirs, files):
        name = os.path.basename(folder.rstrip("\\/")) or folder
        empty_items.append(
            {
                "id": make_item_id("files", "empty", folder.lower()),
                "category": "files",
                "kind": "empty_folder",
                "title": name,
                "path": folder,
                "size": 0,
                "reclaimable": 0,
                "safe": True,
                "action": "quarantine",
                "keep": False,
                "group": None,
                "is_dir": True,
                "reason": "Empty folder — contains no files",
                "details": {},
                "status": "active",
            }
        )
    items.extend(empty_items)

    if not files:
        notes.append("No files found in the selected folders.")

    cat_items = [i for i in items if i["category"] == "files"]
    safe_items = [i for i in cat_items if i["safe"] and i["action"] == "quarantine" and i["status"] == "active"]
    summary = {
        "assessed": True,
        "files_walked": len(files),
        "duplicate_groups": len(dup_groups),
        "duplicate_photos": None,
        "duplicate_removable": duplicate_removable,
        "duplicate_bytes": duplicate_bytes,
        "large_count": len(large_items),
        "large_bytes": sum(i["size"] for i in large_items),
        "installer_count": len(installer_items),
        "installer_bytes": sum(i["size"] for i in installer_items),
        "empty_folder_count": len(empty_items),
        "items": len(cat_items),
        "reclaimable_bytes": sum(i["reclaimable"] for i in cat_items),
        "safe_count": len(safe_items),
        "safe_bytes": sum(i["reclaimable"] for i in safe_items),
    }
    return {"assessed": True, "items": items, "summary": summary, "notes": notes, "errors": errors}
