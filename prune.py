#!/usr/bin/env python3
"""Prune — clean up your digital life, privately.

    python prune.py                      open the local web app
    python prune.py scan <folder> ...    scan folders from the terminal
    python prune.py clean --safe         quarantine safe wins (dry run without --yes)
    python prune.py undo <q-id|last>     put everything back
    python prune.py scrub <file> ...     save a cleaned copy of a leaky file
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib import __version__ as VERSION  # noqa: E402
from lib.actions import cleaning as cleaning_actions  # noqa: E402
from lib.actions import quarantine as quarantine_actions  # noqa: E402
from lib.actions.report import markdown_report  # noqa: E402
from lib.scanners import CATEGORIES, describe_scan, run_scan  # noqa: E402
from lib.store import (  # noqa: E402
    fmt_bytes,
    fmt_count,
    latest_scan_id,
    list_scans,
    load_scan,
    state_dir,
)


def _setup_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _resolve_scan(scan_id: str) -> dict:
    sid = latest_scan_id() if scan_id in (None, "", "latest") else scan_id
    if not sid:
        print("No saved scans yet. Run: python prune.py scan <folder>", file=sys.stderr)
        raise SystemExit(2)
    scan = load_scan(sid)
    if scan is None:
        print(f"Scan not found: {sid}", file=sys.stderr)
        raise SystemExit(2)
    return scan


def cmd_scan(args) -> int:
    categories = None
    if args.categories and args.categories.strip().lower() not in ("all", ""):
        categories = [c.strip().lower() for c in args.categories.split(",") if c.strip()]
        bad = [c for c in categories if c not in CATEGORIES]
        if bad:
            print(f"Unknown categories: {', '.join(bad)} (choose from {', '.join(CATEGORIES)})", file=sys.stderr)
            return 2
    try:
        scan = run_scan(args.paths, categories, args.inbox or None, save=not args.no_save)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(scan, ensure_ascii=False, indent=2))
        return 0
    print()
    print(f"Scan complete." + ("" if args.no_save else f"  Scan id: {scan['id']}"))
    print(describe_scan(scan))
    if not args.no_save:
        print()
        print("Open the dashboard:  python prune.py   (then pick this scan)")
        print("Quarantine safe wins: python prune.py clean --scan " + scan["id"] + " --safe --yes")
    return 0


def cmd_scans(_args) -> int:
    scans = list_scans(30)
    if not scans:
        print("No saved scans yet. Run: python prune.py scan <folder>")
        return 0
    print(f"{'scan id':<22} {'created':<20} {'score':>5} {'reclaimable':>12}  folders")
    for s in scans:
        folders = ", ".join(os.path.basename(r.rstrip("\\/")) or r for r in s.get("roots", [])) or "(inbox only)"
        print(
            f"{s['id']:<22} {(s.get('created_at') or '')[:16]:<20} {s.get('score', 0):>4}/100 "
            f"{fmt_bytes(s.get('reclaimable_bytes', 0)):>12}  {folders}"
        )
    return 0


def cmd_report(args) -> int:
    scan = _resolve_scan(args.scan_id)
    if args.format == "json":
        text = json.dumps(scan, ensure_ascii=False, indent=2)
        default_ext = ".json"
    else:
        text = markdown_report(scan)
        default_ext = ".md"
    if args.out:
        out = Path(args.out).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"Report written to {out}")
    else:
        print(text)
    return 0


def _candidate_items(scan: dict, args) -> tuple[list[dict], list[str]]:
    ids = [i.strip() for i in (args.ids or "").split(",") if i.strip()]
    chosen: list[dict] = []
    problems: list[str] = []
    if ids:
        by_id = {i["id"]: i for i in scan.get("items", [])}
        for item_id in ids:
            item = by_id.get(item_id)
            if item is None:
                problems.append(f"{item_id}: not in this scan")
            elif item.get("action") != "quarantine" or item.get("keep"):
                problems.append(f"{item.get('title', item_id)}: not a quarantinable item")
            elif item.get("status", "active") != "active":
                problems.append(f"{item.get('title', item_id)}: already {item.get('status')}")
            else:
                chosen.append(item)
    else:
        chosen = [
            i for i in scan.get("items", [])
            if i.get("safe") and i.get("action") == "quarantine" and i.get("status", "active") == "active"
        ]
    return chosen, problems


def cmd_clean(args) -> int:
    scan = _resolve_scan(args.scan)
    scan_id = scan["id"]
    if not args.safe and not args.ids:
        print("Choose what to quarantine: --safe (all high-confidence items) or --ids id1,id2", file=sys.stderr)
        return 2
    chosen, problems = _candidate_items(scan, args)
    for problem in problems:
        print(f"  skip: {problem}", file=sys.stderr)
    if not chosen:
        print("Nothing to quarantine.")
        return 0
    total = sum(int(i.get("reclaimable", 0) or 0) for i in chosen)
    print(f"{len(chosen)} item(s) selected · {fmt_bytes(total)} reclaimable")
    for item in chosen[:40]:
        marker = "[folder]" if item.get("is_dir") else fmt_bytes(item.get("reclaimable", 0))
        print(f"  - {marker:>10}  {item.get('path')}")
    if len(chosen) > 40:
        print(f"  …and {len(chosen) - 40} more")
    if not args.yes:
        print()
        print("Dry run — nothing was moved. Add --yes to move these into quarantine.")
        print("You can always undo with: python prune.py undo <quarantine-id>")
        return 0
    try:
        manifest = quarantine_actions.quarantine_items(scan_id, [i["id"] for i in chosen])
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print()
    print(f"Quarantined {manifest.get('count', len(manifest.get('items', [])))} item(s) · {fmt_bytes(manifest.get('total_bytes', 0))}")
    print(f"Quarantine id: {manifest['id']}")
    for err in manifest.get("errors", [])[:5]:
        print(f"  note: {err}")
    print(f"Undo: python prune.py undo {manifest['id']}")
    return 0


def cmd_undo(args) -> int:
    qid = args.quarantine_id
    if qid in (None, "", "last"):
        manifests = quarantine_actions.list_manifests()
        if not manifests:
            print("No quarantine batches found.")
            return 0
        qid = manifests[0]["id"]
    try:
        result = quarantine_actions.restore(qid)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Restored {result['restored_count']} item(s) from {qid} · {result['remaining']} still in quarantine")
    for err in result.get("errors", [])[:8]:
        print(f"  note: {err}")
    return 0


def cmd_quarantine(_args) -> int:
    manifests = quarantine_actions.list_manifests()
    if not manifests:
        print("Quarantine is empty. Nothing has been moved.")
        return 0
    print(f"Quarantine folder: {state_dir() / 'quarantine'}")
    for m in manifests:
        status = "restored" if m.get("restored") else f"{m.get('remaining', 0)} item(s) inside"
        print(f"  {m['id']}  {m.get('created_at', '')[:19]}  {status}  {fmt_bytes(m.get('bytes', 0))}")
    return 0


def cmd_scrub(args) -> int:
    failures = 0
    for raw in args.files:
        path = Path(raw).expanduser()
        if not path.is_file():
            print(f"Not a file: {raw}", file=sys.stderr)
            failures += 1
            continue
        try:
            result = cleaning_actions.clean_file_copy(str(path))
        except Exception as exc:  # noqa: BLE001
            print(f"Could not clean {raw}: {exc}", file=sys.stderr)
            failures += 1
            continue
        print(f"{raw} -> {result['path']}")
        print(f"  removed: {', '.join(result.get('removed', []) or ['metadata'])}  (original untouched)")
    return 1 if failures else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="prune",
        description="Prune — clean up your digital life, privately. Runs 100% on your PC.",
    )
    parser.add_argument("--version", action="version", version=f"Prune {VERSION}")
    parser.add_argument("--port", type=int, default=8765, help="port for the local web app (default 8765)")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser automatically")
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="start the local web app")
    serve.add_argument("--port", type=int, default=None)
    serve.add_argument("--no-browser", action="store_true")
    serve.set_defaults(func=None)

    p_scan = sub.add_parser("scan", help="scan folders and save the result")
    p_scan.add_argument("paths", nargs="*", help="folders to scan (default: none — use --inbox for mail only)")
    p_scan.add_argument("--categories", default="all", help="comma list: files,photos,leaks,inbox (default all)")
    p_scan.add_argument("--inbox", default=None, help="path to an .mbox file, .eml file or folder of them")
    p_scan.add_argument("--json", action="store_true", help="print the full scan as JSON")
    p_scan.add_argument("--no-save", action="store_true", help="do not save the scan to state/")
    p_scan.set_defaults(func=cmd_scan)

    p_scans = sub.add_parser("scans", help="list saved scans")
    p_scans.set_defaults(func=cmd_scans)

    p_report = sub.add_parser("report", help="print a Markdown or JSON report")
    p_report.add_argument("scan_id", nargs="?", default="latest")
    p_report.add_argument("--format", choices=["md", "json"], default="md")
    p_report.add_argument("--out", default=None, help="write to a file instead of stdout")
    p_report.set_defaults(func=cmd_report)

    p_clean = sub.add_parser("clean", help="quarantine items (dry run unless --yes)")
    p_clean.add_argument("--scan", dest="scan", default="latest", help="scan id (default latest)")
    p_clean.add_argument("--safe", action="store_true", help="select all high-confidence safe items")
    p_clean.add_argument("--ids", default="", help="comma-separated item ids to quarantine")
    p_clean.add_argument("--yes", action="store_true", help="actually move items into quarantine")
    p_clean.set_defaults(func=cmd_clean)

    p_undo = sub.add_parser("undo", help="restore a quarantine batch")
    p_undo.add_argument("quarantine_id", nargs="?", default="last", help="quarantine id or 'last'")
    p_undo.set_defaults(func=cmd_undo)

    p_q = sub.add_parser("quarantine", help="list quarantine batches")
    p_q.set_defaults(func=cmd_quarantine)

    p_scrub = sub.add_parser("scrub", help="save cleaned copies of leaky files")
    p_scrub.add_argument("files", nargs="+", help="PDF, DOCX/XLSX/PPTX, JPEG or PNG files")
    p_scrub.set_defaults(func=cmd_scrub)

    return parser


def main(argv=None) -> int:
    _setup_console()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        from app.server import main as server_main

        server_main(port=args.port, open_browser=not args.no_browser)
        return 0
    if args.command == "serve":
        from app.server import main as server_main

        server_main(port=args.port or 8765, open_browser=not args.no_browser)
        return 0
    return int(args.func(args) or 0)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nStopped.")
        raise SystemExit(130)
