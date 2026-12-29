"""Photos scanner: exact + near duplicates (dHash), blurry shots.

Uses Pillow when available; degrades gracefully with a note when it is not installed.
"""

from __future__ import annotations

import hashlib
import os
from collections import defaultdict

from ..store import make_item_id

try:  # optional dependency
    from PIL import Image, ImageFilter, ImageOps, ImageStat

    HAVE_PIL = True
except Exception:  # pragma: no cover - exercised only without Pillow
    HAVE_PIL = False

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
MAX_PHOTOS = 4000
MIN_DIM = 96
BLUR_MIN_DIM = 240
BLUR_THRESHOLD = 60.0
NEAR_DISTANCE = 8
SAFE_DISTANCE = 2

_LAPLACIAN = (
    ImageFilter.Kernel((3, 3), (0, 1, 0, 1, -4, 1, 0, 1, 0), scale=1, offset=128)
    if HAVE_PIL
    else None
)


def _dhash(gray) -> int:
    small = gray.resize((9, 8), Image.Resampling.LANCZOS)
    if hasattr(small, "get_flattened_data"):  # Pillow 12+
        pixels = list(small.get_flattened_data())
    else:  # pragma: no cover - older Pillow
        pixels = list(small.getdata())
    bits = 0
    for row in range(8):
        base = row * 9
        for col in range(8):
            bits = (bits << 1) | (1 if pixels[base + col] > pixels[base + col + 1] else 0)
    return bits


def _sharpness(gray) -> float:
    small = gray.copy()
    small.thumbnail((320, 320), Image.Resampling.LANCZOS)
    edges = small.filter(_LAPLACIAN)
    return float(ImageStat.Stat(edges).var[0])


class _BKNode:
    __slots__ = ("value", "children")

    def __init__(self, value: int):
        self.value = value
        self.children: dict[int, "_BKNode"] = {}


def _bk_insert(node: _BKNode, value: int) -> None:
    distance = (value ^ node.value).bit_count()
    if distance == 0:
        return
    child = node.children.get(distance)
    if child is None:
        node.children[distance] = _BKNode(value)
    else:
        _bk_insert(child, value)


def _bk_query(node: _BKNode, value: int, limit: int, out: list) -> None:
    distance = (value ^ node.value).bit_count()
    if distance <= limit:
        out.append((node.value, distance))
    low = distance - limit
    high = distance + limit
    for edge, child in node.children.items():
        if low <= edge <= high:
            _bk_query(child, value, limit, out)


class _UnionFind:
    def __init__(self, n: int):
        self.parent = list(range(n))
        self.rank = [0] * n

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1


def scan(tree: dict, roots=None) -> dict:
    notes: list[str] = []
    errors: list[str] = []
    items: list[dict] = []

    if not HAVE_PIL:
        return {
            "assessed": False,
            "items": [],
            "summary": {"assessed": False},
            "notes": [
                "Pillow is not installed, so the photo scan was skipped. "
                "Run: pip install -r requirements-optional.txt"
            ],
            "errors": [],
        }

    image_files = [f for f in tree.get("files", []) if f["ext"] in IMAGE_EXTS]
    if not image_files:
        notes.append("No photos (JPEG, PNG, WebP, BMP, TIFF) found in the selected folders.")
        return {
            "assessed": True,
            "items": [],
            "summary": {
                "assessed": True,
                "photos_scanned": 0,
                "photos_bytes": 0,
                "duplicate_groups": 0,
                "duplicate_photos": 0,
                "duplicate_bytes": 0,
                "blurry_count": 0,
                "blurry_bytes": 0,
                "items": 0,
                "reclaimable_bytes": 0,
                "safe_count": 0,
                "safe_bytes": 0,
            },
            "notes": notes,
            "errors": errors,
        }

    truncated = False
    if len(image_files) > MAX_PHOTOS:
        truncated = True
        notes.append(f"Photo scan looked at the first {MAX_PHOTOS:,} images (of {len(image_files):,}).")
        image_files = image_files[:MAX_PHOTOS]

    photos: list[dict] = []
    for f in image_files:
        try:
            with Image.open(f["path"]) as image:
                width0, height0 = image.size
                if width0 < MIN_DIM or height0 < MIN_DIM:
                    continue  # icons / thumbnails are not photos
                image = ImageOps.exif_transpose(image)
                width, height = image.size
                rgb = image.convert("RGB")
                gray = rgb.convert("L")
                dh = _dhash(gray)
                sharp = _sharpness(gray)
        except Exception as exc:  # unreadable / corrupt / unsupported
            errors.append(f"Cannot read image {f['name']}: {exc}")
            continue
        photos.append(
            {
                "path": f["path"],
                "name": f["name"],
                "size": f["size"],
                "mtime": f["mtime"],
                "ext": f["ext"],
                "width": width,
                "height": height,
                "aspect": width / height if height else 1.0,
                "dhash": dh,
                "sharpness": sharp,
                "sha": None,
            }
        )

    if not photos:
        notes.append("No readable photos found in the selected folders.")
        return {
            "assessed": True,
            "items": [],
            "summary": {
                "assessed": True,
                "photos_scanned": 0,
                "photos_bytes": 0,
                "duplicate_groups": 0,
                "duplicate_photos": 0,
                "duplicate_bytes": 0,
                "blurry_count": 0,
                "blurry_bytes": 0,
                "items": 0,
                "reclaimable_bytes": 0,
                "safe_count": 0,
                "safe_bytes": 0,
            },
            "notes": notes,
            "errors": errors,
        }

    # Exact duplicates: only hash files whose size collides with another image.
    by_size: dict[int, list[int]] = defaultdict(list)
    for idx, photo in enumerate(photos):
        by_size[photo["size"]].append(idx)
    for indices in by_size.values():
        if len(indices) < 2:
            continue
        for idx in indices:
            try:
                digest = hashlib.sha256()
                with open(photos[idx]["path"], "rb") as handle:
                    for block in iter(lambda: handle.read(1024 * 1024), b""):
                        digest.update(block)
                photos[idx]["sha"] = digest.hexdigest()
            except OSError as exc:
                errors.append(f"Cannot read {photos[idx]['name']}: {exc.strerror or exc}")

    n = len(photos)
    uf = _UnionFind(n)

    by_sha: dict[str, int] = {}
    for idx, photo in enumerate(photos):
        sha = photo["sha"]
        if sha:
            if sha in by_sha:
                uf.union(by_sha[sha], idx)
            else:
                by_sha[sha] = idx

    root: _BKNode | None = None
    rep_by_hash: dict[int, int] = {}
    for idx, photo in enumerate(photos):
        dh = photo["dhash"]
        if root is None:
            root = _BKNode(dh)
        else:
            matches: list[tuple[int, int]] = []
            _bk_query(root, dh, NEAR_DISTANCE, matches)
            for other_hash, _dist in matches:
                other = rep_by_hash.get(other_hash)
                if other is None:
                    continue
                a = photo["aspect"]
                b = photos[other]["aspect"]
                if abs(a - b) <= 0.15 * max(a, b):
                    uf.union(other, idx)
            _bk_insert(root, dh)
        rep_by_hash.setdefault(dh, idx)

    clusters: dict[int, list[int]] = defaultdict(list)
    for idx in range(n):
        clusters[uf.find(idx)].append(idx)

    groups: list[list[int]] = [members for members in clusters.values() if len(members) > 1]
    groups.sort(key=lambda m: -sum(photos[i]["size"] for i in m))

    clustered: set[int] = set()
    duplicate_bytes = 0
    duplicate_removable = 0
    for members in groups:
        for i in members:
            clustered.add(i)
        def keep_score(i: int):
            p = photos[i]
            return (p["sharpness"], p["width"] * p["height"], p["size"], -p["mtime"])

        # Sharpness is measured on a small thumbnail, so a downscaled copy can look a
        # hair sharper than its full-size original. Shots within 8% of the sharpest in the
        # group count as a tie; resolution (then size, then age) breaks the tie.
        top_sharp = max(photos[i]["sharpness"] for i in members)
        tied = [i for i in members if photos[i]["sharpness"] >= top_sharp * 0.92]
        keep_idx = max(
            tied,
            key=lambda i: (photos[i]["width"] * photos[i]["height"], photos[i]["size"], -photos[i]["mtime"]),
        )
        ordered = [keep_idx] + sorted((i for i in members if i != keep_idx), key=keep_score, reverse=True)
        keep = photos[keep_idx]
        group_id = make_item_id("photos", "group", keep["path"].lower())
        group_reclaimable = sum(photos[i]["size"] for i in ordered[1:])
        duplicate_bytes += group_reclaimable
        duplicate_removable += len(ordered) - 1
        for rank, idx in enumerate(ordered):
            p = photos[idx]
            is_keep = rank == 0
            distance = (p["dhash"] ^ keep["dhash"]).bit_count()
            exact = bool(p["sha"] and keep["sha"] and p["sha"] == keep["sha"])
            if is_keep:
                reason = "Suggested keep — sharpest / highest resolution copy in this group"
                kind = "photo_duplicate"
                safe = False
                action = "keep"
            else:
                exact = bool(p["sha"] and keep["sha"] and p["sha"] == keep["sha"])
                kind = "photo_duplicate" if exact else "photo_similar"
                safe = exact or distance <= SAFE_DISTANCE
                action = "quarantine"
                reason = (
                    f"Exact copy of “{keep['name']}”"
                    if exact
                    else f"Near-duplicate of “{keep['name']}” — visual distance {distance}/64"
                )
            items.append(
                {
                    "id": make_item_id("photos", "photo", p["path"].lower()),
                    "category": "photos",
                    "kind": kind,
                    "title": p["name"],
                    "path": p["path"],
                    "size": p["size"],
                    "reclaimable": 0 if is_keep else p["size"],
                    "safe": safe,
                    "action": action,
                    "keep": is_keep,
                    "group": group_id,
                    "is_dir": False,
                    "reason": reason,
                    "details": {
                        "group": group_id,
                        "group_size": len(ordered),
                        "keep_path": keep["path"],
                        "distance": distance,
                        "exact": exact,
                        "width": p["width"],
                        "height": p["height"],
                        "sharpness": round(p["sharpness"], 1),
                        "mtime": p["mtime"],
                        "ext": p["ext"],
                    },
                    "status": "active",
                }
            )

    blurry: list[int] = []
    for idx, p in enumerate(photos):
        if idx in clustered:
            continue
        if min(p["width"], p["height"]) < BLUR_MIN_DIM:
            continue
        if p["sharpness"] < BLUR_THRESHOLD:
            blurry.append(idx)
    blurry.sort(key=lambda i: photos[i]["sharpness"])

    blurry_bytes = 0
    for idx in blurry:
        p = photos[idx]
        blurry_bytes += p["size"]
        items.append(
            {
                "id": make_item_id("photos", "blurry", p["path"].lower()),
                "category": "photos",
                "kind": "blurry_photo",
                "title": p["name"],
                "path": p["path"],
                "size": p["size"],
                "reclaimable": p["size"],
                "safe": False,
                "action": "quarantine",
                "keep": False,
                "group": None,
                "is_dir": False,
                "reason": f"Low detail — may be blurry (sharpness {p['sharpness']:.1f})",
                "details": {
                    "width": p["width"],
                    "height": p["height"],
                    "sharpness": round(p["sharpness"], 1),
                    "mtime": p["mtime"],
                    "ext": p["ext"],
                },
                "status": "active",
            }
        )

    cat_items = items
    safe_items = [i for i in cat_items if i["safe"] and i["action"] == "quarantine" and i["status"] == "active"]
    summary = {
        "assessed": True,
        "photos_scanned": len(photos),
        "photos_bytes": sum(p["size"] for p in photos),
        "duplicate_groups": len(groups),
        "duplicate_removable": duplicate_removable,
        "duplicate_photos": duplicate_removable,
        "duplicate_bytes": duplicate_bytes,
        "blurry_count": len(blurry),
        "blurry_bytes": blurry_bytes,
        "items": len(cat_items),
        "reclaimable_bytes": sum(i["reclaimable"] for i in cat_items),
        "safe_count": len(safe_items),
        "safe_bytes": sum(i["reclaimable"] for i in safe_items),
        "truncated": truncated,
    }
    return {"assessed": True, "items": items, "summary": summary, "notes": notes, "errors": errors}
