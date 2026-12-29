"""Inbox scanner: read-only analysis of local .mbox / .eml files.

No login, no OAuth, no network. Prune never sends, deletes or unsubscribes —
it only reads headers and hands you the unsubscribe links your mail already contains.
"""

from __future__ import annotations

import mailbox
import os
import time
from collections import Counter
from datetime import datetime
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime

from ..store import make_item_id

MAX_MESSAGES = 150_000
OLD_SENDER_DAYS = 365
ONE_CLICK_MARK = "list-unsubscribe=one-click"


def _header(msg, name: str) -> str:
    try:
        value = msg.get(name)
    except Exception:
        return ""
    if value is None:
        return ""
    try:
        return str(value).strip()
    except Exception:
        return ""


def _parse_from(raw: str) -> tuple[str, str]:
    name, address = parseaddr(raw or "")
    address = address.strip().lower()
    name = name.strip().strip('"').strip()
    if not address and "@" in raw:
        address = raw.strip().strip("<>").lower()
    return name, address


def _parse_date(raw: str) -> float | None:
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw)
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.now().astimezone().tzinfo)
        return dt.timestamp()
    except Exception:
        return None


def _iso_date(ts: float | None) -> str | None:
    if ts is None:
        return None
    try:
        return datetime.fromtimestamp(ts).astimezone().date().isoformat()
    except Exception:
        return None


def _unsubscribe_links(raw: str) -> tuple[list[str], list[str]]:
    urls: list[str] = []
    mailtos: list[str] = []
    seen = set()
    chunks = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        if part.startswith("<") and part.endswith(">"):
            chunks.append(part[1:-1].strip())
        else:
            chunks.append(part.strip("<> "))
    for chunk in chunks:
        lower = chunk.lower()
        if lower.startswith("http://") or lower.startswith("https://"):
            if chunk not in seen:
                seen.add(chunk)
                urls.append(chunk)
        elif lower.startswith("mailto:"):
            if chunk not in seen:
                seen.add(chunk)
                mailtos.append(chunk)
    return urls, mailtos


def _collect_sources(tree: dict, inbox_path) -> tuple[list[tuple[str, str]], list[str]]:
    """Return [(kind, path)] where kind is 'mbox' or 'eml'."""
    sources: list[tuple[str, str]] = []
    notes: list[str] = []
    seen: set[str] = set()

    def add(kind: str, path: str) -> None:
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen:
            seen.add(key)
            sources.append((kind, path))

    if inbox_path:
        path = os.path.expandvars(str(inbox_path).strip())
        if path:
            candidate = os.path.abspath(path)
            if os.path.isdir(candidate):
                for root, dirs, files in os.walk(candidate):
                    dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__")]
                    for name in sorted(files):
                        lower = name.lower()
                        full = os.path.join(root, name)
                        if lower.endswith(".mbox"):
                            add("mbox", full)
                        elif lower.endswith(".eml"):
                            add("eml", full)
            elif os.path.isfile(candidate):
                if candidate.lower().endswith(".eml"):
                    add("eml", candidate)
                else:
                    add("mbox", candidate)
            else:
                raise ValueError(f"Inbox path not found: {inbox_path}")
    else:
        for f in tree.get("files", []):
            if f["ext"] == ".mbox":
                add("mbox", f["path"])
            elif f["ext"] == ".eml":
                add("eml", f["path"])

    if len(sources) > 20_000:
        notes.append(f"Only the first 20,000 mail files were read (of {len(sources):,}).")
        sources = sources[:20_000]
    return sources, notes


def _iter_messages(kind: str, path: str):
    """Yield (msg, approx_size, error_or_None)."""
    if kind == "mbox":
        try:
            box = mailbox.mbox(path, create=False)
        except Exception as exc:
            yield None, 0, f"{os.path.basename(path)}: {exc}"
            return
        try:
            for msg in box:
                try:
                    size = 0
                    try:
                        size = len(msg.as_bytes())
                    except Exception:
                        size = 0
                    yield msg, size, None
                except Exception as exc:
                    yield None, 0, str(exc)
        except Exception as exc:
            yield None, 0, str(exc)
        finally:
            try:
                box.close()
            except Exception:
                pass
    else:
        try:
            size = os.path.getsize(path)
            with open(path, "rb") as handle:
                msg = BytesParser(policy=policy.default).parse(handle, headersonly=True)
            yield msg, size, None
        except Exception as exc:
            yield None, 0, f"{os.path.basename(path)}: {exc}"


def scan(tree: dict, roots=None, inbox_path=None) -> dict:
    notes: list[str] = []
    errors: list[str] = []

    sources, source_notes = _collect_sources(tree, inbox_path)
    notes.extend(source_notes)
    if not sources:
        notes.append(
            "No mailbox found. Pick a Gmail Takeout .mbox file or a folder of .eml files — "
            "or drop one into a scanned folder. Prune reads headers only; nothing is sent or deleted."
        )
        return {
            "assessed": False,
            "items": [],
            "summary": {"assessed": False, "needs_source": True},
            "notes": notes,
            "errors": errors,
        }

    senders: dict[str, dict] = {}
    state = {"messages": 0, "bytes": 0, "parse_errors": 0, "undated": 0, "capped": False, "mail_files": len(sources)}
    now = time.time()

    for kind, path in sources:
        for msg, size, error in _iter_messages(kind, path):
            if state["messages"] >= MAX_MESSAGES:
                state["capped"] = True
                break
            if error or msg is None:
                state["parse_errors"] += 1
                if len(errors) < 8:
                    errors.append(error or "Unreadable message")
                continue
            state["messages"] += 1
            state["bytes"] += int(size or 0)

            name, address = _parse_from(_header(msg, "From"))
            if not address:
                address = "(unknown sender)"
                if not name:
                    name = "(unknown sender)"
            key = address
            entry = senders.get(key)
            if entry is None:
                entry = {
                    "email": address,
                    "names": Counter(),
                    "count": 0,
                    "size": 0,
                    "newsletter_count": 0,
                    "unsubscribe_urls": [],
                    "unsubscribe_mailtos": [],
                    "one_click": False,
                    "first_ts": None,
                    "last_ts": None,
                }
                senders[key] = entry
            if name:
                entry["names"][name] += 1
            entry["count"] += 1
            entry["size"] += int(size or 0)

            date_ts = _parse_date(_header(msg, "Date"))
            if date_ts is None:
                state["undated"] += 1
            else:
                if entry["first_ts"] is None or date_ts < entry["first_ts"]:
                    entry["first_ts"] = date_ts
                if entry["last_ts"] is None or date_ts > entry["last_ts"]:
                    entry["last_ts"] = date_ts

            unsub_raw = _header(msg, "List-Unsubscribe")
            precedence = _header(msg, "Precedence").lower()
            list_id = _header(msg, "List-Id")
            urls, mailtos = _unsubscribe_links(unsub_raw) if unsub_raw else ([], [])
            is_bulk = bool(unsub_raw or list_id or precedence in ("bulk", "list", "junk"))
            if is_bulk:
                entry["newsletter_count"] += 1
                for url in urls:
                    if url not in entry["unsubscribe_urls"]:
                        entry["unsubscribe_urls"].append(url)
                for link in mailtos:
                    if link not in entry["unsubscribe_mailtos"]:
                        entry["unsubscribe_mailtos"].append(link)
                post = _header(msg, "List-Unsubscribe-Post").lower()
                if ONE_CLICK_MARK in post or ONE_CLICK_MARK in unsub_raw.lower():
                    entry["one_click"] = True
        if state["capped"]:
            break

    if state["capped"]:
        notes.append(f"Stopped after reading {MAX_MESSAGES:,} messages — split a huge mailbox to see all of it.")
    if state["parse_errors"]:
        notes.append(f"{state['parse_errors']} message(s) could not be read and were skipped.")
    notes.append("Read-only: Prune never sends, deletes or unsubscribes. Use the links in your own mail client.")

    if state["messages"] == 0:
        notes.append("No messages were found in the selected mailbox.")
        return {
            "assessed": True,
            "items": [],
            "summary": {
                "assessed": True,
                "messages": 0,
                "bytes": 0,
                "senders": 0,
                "newsletter_senders": 0,
                "newsletter_messages": 0,
                "newsletter_share": 0,
                "old_senders": 0,
                "mail_files": state["mail_files"],
                "sources": [p for _k, p in sources],
                "top_senders": [],
                "earliest_date": None,
                "latest_date": None,
                "items": 0,
                "reclaimable_bytes": 0,
                "safe_count": 0,
                "safe_bytes": 0,
            },
            "notes": notes,
            "errors": errors,
        }

    items: list[dict] = []
    newsletter_senders = 0
    newsletter_messages = 0
    old_sender_count = 0
    earliest_all: float | None = None
    latest_all: float | None = None

    for entry in senders.values():
        if entry["first_ts"] is not None and (earliest_all is None or entry["first_ts"] < earliest_all):
            earliest_all = entry["first_ts"]
        if entry["last_ts"] is not None and (latest_all is None or entry["last_ts"] > latest_all):
            latest_all = entry["last_ts"]

    ordered = sorted(senders.values(), key=lambda e: (-e["count"], -e["size"], e["email"]))
    display_names: dict[str, str] = {}
    for entry in ordered:
        name = entry["names"].most_common(1)[0][0] if entry["names"] else ""
        display_names[entry["email"]] = name

    newsletter_entries = [e for e in ordered if e["newsletter_count"] > 0]
    newsletter_senders = len(newsletter_entries)
    newsletter_messages = sum(e["newsletter_count"] for e in ordered)
    newsletter_entries.sort(key=lambda e: (-e["newsletter_count"], -e["count"], -e["size"]))
    for entry in newsletter_entries:
        name = display_names.get(entry["email"], "")
        title = name or entry["email"]
        count = entry["count"]
        ncount = entry["newsletter_count"]
        first_date = _iso_date(entry["first_ts"])
        last_date = _iso_date(entry["last_ts"])
        if first_date and last_date and first_date != last_date:
            span = f"{first_date} → {last_date}"
        else:
            span = last_date or first_date or "date unknown"
        reason = f"{ncount} of {count} email(s) are bulk/newsletter mail · {span}"
        items.append(
            {
                "id": make_item_id("inbox", "newsletter", entry["email"]),
                "category": "inbox",
                "kind": "newsletter",
                "title": title,
                "path": None,
                "size": entry["size"],
                "reclaimable": 0,
                "safe": False,
                "action": "info",
                "keep": False,
                "group": None,
                "is_dir": False,
                "reason": reason,
                "details": {
                    "email": entry["email"],
                    "name": name,
                    "count": count,
                    "newsletter_count": ncount,
                    "size": entry["size"],
                    "first_date": first_date,
                    "last_date": last_date,
                    "unsubscribe_urls": entry["unsubscribe_urls"],
                    "unsubscribe_mailtos": entry["unsubscribe_mailtos"],
                    "one_click": entry["one_click"],
                },
                "status": "active",
            }
        )

    for entry in ordered:
        if entry["newsletter_count"] > 0:
            continue
        if entry["count"] < 3 or entry["last_ts"] is None:
            continue
        if (now - entry["last_ts"]) < OLD_SENDER_DAYS * 86400:
            continue
        old_sender_count += 1
        name = display_names.get(entry["email"], "")
        last_date = _iso_date(entry["last_ts"])
        if old_sender_count <= 40:
            items.append(
                {
                    "id": make_item_id("inbox", "oldsender", entry["email"]),
                    "category": "inbox",
                    "kind": "old_sender",
                    "title": name or entry["email"],
                    "path": None,
                    "size": entry["size"],
                    "reclaimable": 0,
                    "safe": False,
                    "action": "info",
                    "keep": False,
                    "group": None,
                    "is_dir": False,
                    "reason": f"{entry['count']} emails · nothing since {last_date} — probably safe to clear out",
                    "details": {
                        "email": entry["email"],
                        "name": name,
                        "count": entry["count"],
                        "size": entry["size"],
                        "first_date": _iso_date(entry["first_ts"]),
                        "last_date": last_date,
                    },
                    "status": "active",
                }
            )

    top_senders = []
    for entry in ordered[:8]:
        top_senders.append(
            {
                "name": display_names.get(entry["email"], ""),
                "email": entry["email"],
                "count": entry["count"],
                "size": entry["size"],
                "newsletter_count": entry["newsletter_count"],
                "last_date": _iso_date(entry["last_ts"]),
            }
        )

    newsletter_share = newsletter_messages / state["messages"] if state["messages"] else 0.0
    summary = {
        "assessed": True,
        "messages": state["messages"],
        "bytes": state["bytes"],
        "senders": len(senders),
        "newsletter_senders": newsletter_senders,
        "newsletter_messages": newsletter_messages,
        "newsletter_share": round(newsletter_share, 4),
        "old_senders": old_sender_count,
        "mail_files": state["mail_files"],
        "sources": [p for _k, p in sources],
        "top_senders": top_senders,
        "earliest_date": _iso_date(earliest_all),
        "latest_date": _iso_date(latest_all),
        "items": len(items),
        "reclaimable_bytes": 0,
        "safe_count": 0,
        "safe_bytes": 0,
    }
    return {"assessed": True, "items": items, "summary": summary, "notes": notes, "errors": errors}
