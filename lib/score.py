"""Transparent 0–100 Digital Clutter Score (higher = more clutter)."""

from __future__ import annotations

from .store import fmt_bytes


def verdict(value: int) -> str:
    if value <= 14:
        return "Spotless"
    if value <= 34:
        return "Tidy"
    if value <= 54:
        return "Cluttered"
    if value <= 74:
        return "Heavy clutter"
    return "Digital hoarder"


def compute_score(summary: dict, categories: dict, total_bytes: int) -> dict:
    parts: list[dict] = []

    def add(key: str, label: str, max_points: float, earned: float, detail: str) -> None:
        earned = max(0.0, min(float(max_points), float(earned)))
        parts.append(
            {
                "key": key,
                "label": label,
                "points": round(earned, 1),
                "max": int(max_points),
                "detail": detail,
            }
        )

    files_cat = categories.get("files") or {}
    if files_cat.get("assessed"):
        dup_bytes = files_cat.get("duplicate_bytes", 0) or 0
        ratio = (dup_bytes / total_bytes) if total_bytes else 0.0
        add(
            "files_dupes",
            "Duplicate files",
            35,
            35 * min(1.0, ratio / 0.15),
            f"{fmt_bytes(dup_bytes)} reclaimable in exact copies ({ratio * 100:.0f}% of scanned data)",
        )
        large_bytes = files_cat.get("large_bytes", 0) or 0
        large_ratio = (large_bytes / total_bytes) if total_bytes else 0.0
        add(
            "files_large",
            "Large files",
            10,
            10 * min(1.0, large_ratio / 0.40),
            f"{files_cat.get('large_count', 0)} file(s) over 100 MB — {fmt_bytes(large_bytes)}",
        )
        installers = files_cat.get("installer_count", 0) or 0
        add(
            "files_installers",
            "Old installers",
            10,
            10 * min(1.0, installers / 6),
            f"{installers} installer(s) older than 180 days",
        )

    photos_cat = categories.get("photos") or {}
    if photos_cat.get("assessed"):
        photo_bytes = photos_cat.get("photos_bytes", 0) or 0
        reclaim = photos_cat.get("reclaimable_bytes", 0) or 0
        ratio = (reclaim / photo_bytes) if photo_bytes else 0.0
        add(
            "photos",
            "Photo clutter",
            20,
            20 * min(1.0, ratio / 0.25),
            f"{photos_cat.get('duplicate_photos', 0)} duplicate(s) + {photos_cat.get('blurry_count', 0)} blurry — {fmt_bytes(reclaim)} reclaimable",
        )

    leaks_cat = categories.get("leaks") or {}
    if leaks_cat.get("assessed"):
        risky = leaks_cat.get("risky_files", 0) or 0
        add(
            "leaks",
            "Leaky documents",
            10,
            10 * min(1.0, risky / 10),
            f"{risky} file(s) reveal personal or hidden details",
        )

    inbox_cat = categories.get("inbox") or {}
    if inbox_cat.get("assessed"):
        messages = inbox_cat.get("messages", 0) or 0
        newsletters = inbox_cat.get("newsletter_messages", 0) or 0
        share = (newsletters / messages) if messages else 0.0
        add(
            "inbox",
            "Inbox news noise",
            15,
            15 * min(1.0, share / 0.60),
            f"{newsletters} of {messages} emails are newsletters or bulk mail",
        )

    available = sum(p["max"] for p in parts)
    earned = sum(p["points"] for p in parts)
    value = int(round(100 * earned / available)) if available else 0
    value = max(0, min(100, value))
    return {
        "value": value,
        "verdict": verdict(value),
        "parts": parts,
        "assessed_count": len(parts),
    }
