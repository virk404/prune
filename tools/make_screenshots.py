#!/usr/bin/env python3
"""Regenerate the README screenshots from a synthetic demo PC.

    python tools/make_screenshots.py

What it does, all inside ``<repo>/demo`` (gitignored — your real folders are never
touched):

1. builds a realistic messy home folder (``demo/home``) with duplicate archives,
   installers, synthetic photos, leaky documents and a Gmail-style ``.mbox``;
2. runs a real scan into ``demo/state`` and saves the screenshots' flow: one leaky
   file gets a cleaned copy, then a realistic batch is quarantined;
3. serves the app on a free local port and lets headless Microsoft Edge (or Chrome)
   write PNGs into ``docs/screenshots/``;
4. if Node.js 22+ is installed, also renders the 1200x630 share card
   (``docs/screenshots/share-card.png``) with ``tools/capture_share_card.js``.

Every name, company, e-mail and coordinate in the demo is made up.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = Path(__file__).resolve().parent
for entry in (str(ROOT), str(TOOLS)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

DEMO = ROOT / "demo"
# The synthetic "home" lives under %PUBLIC% (same as tools/make_demo.py) so the
# screenshots never show a real user name. Scan state stays in <repo>/demo/state.
DEMO_HOME = Path(os.environ.get("PUBLIC") or r"C:\Users\Public") / "PruneDemo"
DEMO_STATE = DEMO / "state"
OUT_DIR = ROOT / "docs" / "screenshots"

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "msedge",
    "google-chrome",
    "chromium",
]

# Pristine pages: (file name, hash route, viewport height)
PRISTINE = [
    ("home.png", "#/", 1260),
    ("dashboard.png", "#/scan/{sid}", 1540),
    ("files.png", "#/scan/{sid}/files", 2320),
    ("photos.png", "#/scan/{sid}/photos", 1660),
    ("inbox.png", "#/scan/{sid}/inbox", 1560),
]
# After one cleaned copy and one quarantine batch
AFTER = [
    ("leaks.png", "#/scan/{sid}/leaks", 1160),
    ("quarantine.png", "#/quarantine", 1010),
    ("dashboard-after.png", "#/scan/{sid}", 1640),
    ("home-after.png", "#/", 1240),
]

QUARANTINE_KINDS = ("duplicate_file",)


def find_browser(explicit: str | None) -> str | None:
    if explicit:
        return explicit
    for candidate in BROWSERS:
        if os.path.isabs(candidate):
            if Path(candidate).is_file():
                return candidate
        elif shutil.which(candidate):
            return shutil.which(candidate)
    return None


def build_demo() -> tuple[dict, str]:
    """Create demo/home + demo/state and return (info, scan_id)."""
    import make_demo
    from lib.scanners import describe_scan, run_scan
    from tests.fixtures import write_text

    DEMO.mkdir(parents=True, exist_ok=True)
    if DEMO_HOME.exists():
        shutil.rmtree(DEMO_HOME)
    if DEMO_STATE.exists():
        shutil.rmtree(DEMO_STATE)
    DEMO_HOME.mkdir(parents=True, exist_ok=True)
    os.environ["PRUNE_STATE_DIR"] = str(DEMO_STATE)
    os.environ["PRUNE_DEMO_HOME"] = str(DEMO_HOME)

    info = make_demo.build_dataset(DEMO_HOME)
    write_text(DEMO_HOME / "PruneDemo.marker", "Synthetic demo data for Prune. Safe to delete.\n")

    roots = [str(DEMO_HOME / name) for name in ("Downloads", "Desktop", "Documents", "Pictures")]
    scan = run_scan(roots, None, str(info["mbox"]))
    print(describe_scan(scan))
    print(f"  demo scan: {scan['id']}")
    return info, scan["id"]


def apply_story(scan_id: str) -> None:
    """Clean one leaky document, then quarantine a realistic batch (same steps as the UI)."""
    from lib.actions import cleaning as cleaning_actions
    from lib.actions import quarantine as quarantine_actions
    from lib.store import load_scan

    scan = load_scan(scan_id)
    assert scan is not None
    first_leak = next(
        i for i in scan["items"]
        if i["category"] == "leaks" and "resume-2026" in (i.get("path") or "")
    )
    cleaning_actions.clean_scan_item(scan_id, first_leak["id"])
    print(f"  cleaned copy saved for {first_leak['title']}")

    scan = load_scan(scan_id)
    assert scan is not None
    pick = [
        i["id"] for i in scan["items"]
        if i.get("status") == "active" and i.get("action") == "quarantine" and not i.get("keep") and (
            i.get("kind") in QUARANTINE_KINDS
            or (i.get("kind") == "photo_similar" and "IMG_2041_small" in i.get("title", ""))
            or (i.get("kind") == "old_installer" and "NodeJS" in i.get("title", ""))
        )
    ]
    manifest = quarantine_actions.quarantine_items(scan_id, pick)
    print(f"  quarantined {manifest['count']} items ({manifest['total_bytes'] / (1024 * 1024):.1f} MB) as {manifest['id']}")


def capture(browser: str, url: str, out: Path, height: int, profile: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--no-first-run",
        "--no-default-browser-check",
        "--force-device-scale-factor=1",
        f"--window-size=1440,{height}",
        "--virtual-time-budget=7000",
        f"--user-data-dir={profile}",
        f"--screenshot={out}",
        url,
    ]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120, check=False)
    except subprocess.TimeoutExpired:
        print(f"  ! timed out capturing {out.name}")
    if out.exists():
        print(f"  shot {out.name}  (1440x{height}, {out.stat().st_size // 1024} KB)")
    else:
        print(f"  ! {out.name} was not written")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--browser", default=None, help="path to msedge.exe / chrome.exe")
    parser.add_argument("--skip-share-card", action="store_true", help="do not try to render share-card.png")
    args = parser.parse_args(argv)

    browser = find_browser(args.browser)
    if not browser:
        print("No Chromium-based browser found (Microsoft Edge or Google Chrome). Pass --browser <path>.", file=sys.stderr)
        return 2

    _, scan_id = build_demo()

    from app.server import create_server

    server, port = create_server("127.0.0.1", 8799)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}/"
    # Throwaway browser profile in the temp folder — never reuse a real browser profile.
    profile = Path(tempfile.mkdtemp(prefix="prune-shots-"))
    print(f"  serving demo state at {base}")

    try:
        time.sleep(0.4)
        for name, route, height in PRISTINE:
            capture(browser, base + route.format(sid=scan_id), OUT_DIR / name, height, profile)

        apply_story(scan_id)

        for name, route, height in AFTER:
            capture(browser, base + route.format(sid=scan_id), OUT_DIR / name, height, profile)

        if not args.skip_share_card:
            node = shutil.which("node")
            helper = TOOLS / "capture_share_card.js"
            if node and helper.is_file():
                print("  rendering share card with headless browser…")
                subprocess.run([node, str(helper), base, str(OUT_DIR / "share-card.png"), scan_id], check=False)
            else:
                print("  (skipped share-card.png — needs Node.js 22+; run tools/capture_share_card.js manually)")
    finally:
        server.shutdown()
        server.server_close()
        time.sleep(0.3)
        shutil.rmtree(profile, ignore_errors=True)

    print(f"Done. Screenshots are in {OUT_DIR}")
    print("Note: dashboard.png / files.png / photos.png / inbox.png show the scan before any action;")
    print("      leaks.png, quarantine.png, dashboard-after.png and home-after.png show it after.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
