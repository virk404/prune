"""Prune local web server — stdlib only, bound to 127.0.0.1."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import sys
import threading
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib import __version__ as VERSION  # noqa: E402
from lib.actions import cleaning as cleaning_actions  # noqa: E402
from lib.actions import quarantine as quarantine_actions  # noqa: E402
from lib.actions.report import markdown_report  # noqa: E402
from lib.scanners import run_scan  # noqa: E402
from lib.scanners.leaks import HAVE_PIL, HAVE_PYPDF  # noqa: E402
from lib.store import (  # noqa: E402
    fmt_bytes,
    list_scans,
    load_scan,
    state_dir,
    thumbs_dir,
)
from lib.walk import normalize_roots  # noqa: E402

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_BODY = 4 * 1024 * 1024
DEFAULT_LABELS = [
    ("Downloads", "Downloads"),
    ("Desktop", "Desktop"),
    ("Documents", "Documents"),
    ("Pictures", "Pictures"),
]


def _json_bytes(data) -> bytes:
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


def _safe_scan(scan_id: str) -> dict:
    scan = load_scan(scan_id)
    if scan is None:
        raise KeyError("Scan not found")
    return scan


class Handler(BaseHTTPRequestHandler):
    server_version = f"Prune/{VERSION}"
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------------ plumbing

    def log_message(self, fmt, *args):  # keep the console clean
        return

    def _send(self, status: int, body: bytes, content_type: str, extra_headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                pass

    def _send_json(self, status: int, data) -> None:
        self._send(status, _json_bytes(data), "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message})

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        if not host:
            return True
        if host.startswith("["):
            hostname = host[1:].split("]", 1)[0]
        else:
            hostname = host.rsplit(":", 1)[0]
        return hostname in ("127.0.0.1", "localhost", "::1")

    def _read_json(self) -> dict:
        content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if content_type != "application/json":
            raise ValueError("Expected application/json")
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            raise ValueError("Bad Content-Length")
        if length < 0 or length > MAX_BODY:
            raise ValueError("Request too large")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            raise ValueError("Invalid JSON body")
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
        return data

    # ------------------------------------------------------------------ verbs

    def do_GET(self):
        try:
            if not self._host_ok():
                self._error(403, "Forbidden")
                return
            parsed = urllib.parse.urlsplit(self.path)
            path = urllib.parse.unquote(parsed.path)
            query = urllib.parse.parse_qs(parsed.query)
            if path.startswith("/api/"):
                self._route_get(path, query)
            else:
                self._serve_static(path)
        except KeyError as exc:
            self._error(404, str(exc).strip("'"))
        except ValueError as exc:
            self._error(400, str(exc))
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._error(500, f"Something went wrong: {exc}")

    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        try:
            if not self._host_ok():
                self._error(403, "Forbidden")
                return
            parsed = urllib.parse.urlsplit(self.path)
            path = urllib.parse.unquote(parsed.path)
            if not path.startswith("/api/"):
                self._error(404, "Not found")
                return
            body = self._read_json()
            self._route_post(path, body)
        except KeyError as exc:
            self._error(404, str(exc).strip("'"))
        except ValueError as exc:
            self._error(400, str(exc))
        except PermissionError as exc:
            self._error(403, f"Permission denied: {exc}")
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._error(500, f"Something went wrong: {exc}")

    # ------------------------------------------------------------------ static

    def _serve_static(self, path: str) -> None:
        rel = "index.html" if path in ("", "/", "/index.html") else path.lstrip("/")
        base = STATIC_DIR.resolve()
        try:
            target = (base / rel).resolve()
        except OSError:
            self._error(404, "Not found")
            return
        if base != target and base not in target.parents:
            self._error(404, "Not found")
            return
        if not target.is_file():
            self._error(404, "Not found")
            return
        mime, _encoding = mimetypes.guess_type(str(target))
        if target.suffix == ".js":
            mime = "text/javascript"
        elif target.suffix == ".css":
            mime = "text/css"
        elif target.suffix == ".svg":
            mime = "image/svg+xml"
        mime = (mime or "application/octet-stream") + "; charset=utf-8" if mime and mime.startswith(("text/", "application/json", "image/svg")) else (mime or "application/octet-stream")
        self._send(200, target.read_bytes(), mime)

    # ------------------------------------------------------------------ GET API

    def _route_get(self, path: str, query: dict) -> None:
        parts = [p for p in path.split("/") if p]
        # parts[0] == 'api'
        if parts == ["api", "health"]:
            self._send_json(
                200,
                {
                    "ok": True,
                    "name": "Prune",
                    "version": VERSION,
                    "optional": {"pillow": HAVE_PIL, "pypdf": HAVE_PYPDF},
                    "state_dir": str(state_dir()),
                },
            )
            return

        if parts == ["api", "fs"]:
            home, is_override = _home_dir()
            defaults = []
            for label, folder in DEFAULT_LABELS:
                candidate = home / folder
                defaults.append({"label": label, "path": str(candidate), "exists": candidate.is_dir()})
            payload = {"defaults": defaults, "home": str(home), "state_dir": str(state_dir())}
            if is_override:
                # Demo / test mode: suggest the first mailbox export we can find in the sample home.
                for candidate in list((home / "Downloads").glob("*.mbox")) + list(home.glob("*.mbox")) + list((home / "Mail").glob("*.mbox")):
                    payload["demo_inbox"] = str(candidate)
                    break
            self._send_json(200, payload)
            return

        if parts == ["api", "browse"]:
            raw = (query.get("path") or [""])[0].strip()
            base = Path(os.path.expandvars(raw)).expanduser() if raw else _home_dir()[0]
            try:
                base = base.resolve()
            except OSError:
                raise ValueError("Folder not found")
            if not base.is_dir():
                raise ValueError("Folder not found")
            dirs = []
            mail_files = []
            try:
                with os.scandir(base) as iterator:
                    for entry in iterator:
                        try:
                            if entry.is_dir(follow_symlinks=False) and not entry.name.startswith("$"):
                                dirs.append({"name": entry.name, "path": entry.path})
                            elif entry.is_file(follow_symlinks=False) and entry.name.lower().endswith((".mbox", ".eml")):
                                mail_files.append(
                                    {"name": entry.name, "path": entry.path, "size": entry.stat(follow_symlinks=False).st_size}
                                )
                        except OSError:
                            continue
            except OSError as exc:
                raise ValueError(f"Cannot read folder: {exc.strerror or exc}")
            dirs.sort(key=lambda d: d["name"].lower())
            mail_files.sort(key=lambda f: f["name"].lower())
            parent = str(base.parent) if base.parent != base else None
            self._send_json(200, {"path": str(base), "parent": parent, "dirs": dirs, "mail_files": mail_files})
            return

        if parts == ["api", "scans"]:
            self._send_json(200, {"scans": list_scans(30)})
            return

        if len(parts) >= 3 and parts[0] == "api" and parts[1] == "scan":
            scan_id = parts[2]
            scan = _safe_scan(scan_id)
            if len(parts) == 3:
                self._send_json(200, scan)
                return
            if len(parts) == 4 and parts[3] == "report":
                fmt = (query.get("format") or ["md"])[0].lower()
                if fmt == "json":
                    self._send(
                        200,
                        json.dumps(scan, ensure_ascii=False, indent=2).encode("utf-8"),
                        "application/json; charset=utf-8",
                        {"Content-Disposition": f'attachment; filename="prune-report-{scan_id}.json"'},
                    )
                else:
                    text = markdown_report(scan)
                    self._send(
                        200,
                        text.encode("utf-8"),
                        "text/markdown; charset=utf-8",
                        {"Content-Disposition": f'attachment; filename="prune-report-{scan_id}.md"'},
                    )
                return
            if len(parts) == 5 and parts[3] == "thumb":
                self._serve_thumb(scan, parts[4])
                return

        if parts == ["api", "quarantine"]:
            self._send_json(200, {"manifests": quarantine_actions.list_manifests()})
            return

        if len(parts) == 3 and parts[:2] == ["api", "quarantine"]:
            manifest = quarantine_actions.load_manifest(parts[2])
            if manifest is None:
                raise KeyError("Quarantine batch not found")
            self._send_json(200, manifest)
            return

        raise KeyError("Not found")

    def _serve_thumb(self, scan: dict, item_id: str) -> None:
        if not HAVE_PIL:
            raise KeyError("Pillow is not installed")
        item = next((i for i in scan.get("items", []) if i.get("id") == item_id), None)
        if item is None or item.get("category") != "photos":
            raise KeyError("Photo not found")
        path = item.get("path") or ""
        if not path or not os.path.isfile(path):
            raise KeyError("Photo file no longer exists")
        if not any(_is_inside(path, root) for root in scan.get("roots", []) or []):
            raise KeyError("Photo is outside the scanned folders")
        stat = os.stat(path)
        key = hashlib.sha1(f"{os.path.normcase(os.path.abspath(path))}|{stat.st_size}|{int(stat.st_mtime)}".encode("utf-8")).hexdigest()[:20]
        cache = thumbs_dir() / f"{key}.jpg"
        if not cache.is_file():
            try:
                from PIL import Image, ImageOps

                with Image.open(path) as image:
                    image = ImageOps.exif_transpose(image).convert("RGB")
                    image.thumbnail((480, 480), Image.Resampling.LANCZOS)
                    image.save(cache, "JPEG", quality=82)
            except Exception:
                raise KeyError("Could not read photo")
        self._send(200, cache.read_bytes(), "image/jpeg", {"Cache-Control": "private, max-age=300"})

    # ------------------------------------------------------------------ POST API

    def _route_post(self, path: str, body: dict) -> None:
        parts = [p for p in path.split("/") if p]
        if parts == ["api", "scan"]:
            roots = body.get("roots") or []
            categories = body.get("categories")
            inbox_path = body.get("inbox_path") or None
            if not isinstance(roots, list) or not all(isinstance(r, str) for r in roots):
                raise ValueError("roots must be a list of folder paths")
            if categories is not None and not isinstance(categories, list):
                raise ValueError("categories must be a list")
            scan = run_scan(roots, categories, inbox_path, save=True)
            self._send_json(200, scan)
            return

        if parts == ["api", "quarantine"]:
            scan_id = str(body.get("scan_id") or "")
            item_ids = body.get("item_ids") or []
            if not isinstance(item_ids, list):
                raise ValueError("item_ids must be a list")
            manifest = quarantine_actions.quarantine_items(scan_id, [str(i) for i in item_ids])
            self._send_json(
                200,
                {
                    "id": manifest["id"],
                    "count": manifest.get("count", len(manifest.get("items", []))),
                    "bytes": manifest.get("total_bytes", 0),
                    "bytes_label": fmt_bytes(manifest.get("total_bytes", 0)),
                    "errors": manifest.get("errors", []),
                    "items": [{"item_id": i["item_id"], "original_path": i["original_path"]} for i in manifest.get("items", [])],
                },
            )
            return

        if parts == ["api", "restore"]:
            quarantine_id = str(body.get("quarantine_id") or "")
            item_ids = body.get("item_ids")
            if item_ids is not None and not isinstance(item_ids, list):
                raise ValueError("item_ids must be a list")
            result = quarantine_actions.restore(quarantine_id, [str(i) for i in item_ids] if item_ids else None)
            self._send_json(
                200,
                {
                    "quarantine_id": quarantine_id,
                    "restored_count": result["restored_count"],
                    "remaining": result["remaining"],
                    "errors": result["errors"],
                },
            )
            return

        if parts == ["api", "clean"]:
            scan_id = str(body.get("scan_id") or "")
            item_id = str(body.get("item_id") or "")
            item, result = cleaning_actions.clean_scan_item(scan_id, item_id)
            self._send_json(200, {"item": item, "result": {"path": result["path"], "removed": result.get("removed", [])}})
            return

        raise KeyError("Not found")


def _home_dir() -> tuple[Path, bool]:
    """Home folder used for suggested folders and the folder browser.

    ``PRUNE_DEMO_HOME`` lets the demo/screenshot tooling point the UI at a sample home
    without touching real user folders. Normal runs always use the real home folder.
    """
    override = os.environ.get("PRUNE_DEMO_HOME", "").strip()
    if override:
        candidate = Path(os.path.expandvars(override)).expanduser()
        if candidate.is_dir():
            return candidate, True
    return Path.home(), False


def _is_inside(path: str, root: str) -> bool:
    try:
        a = os.path.normcase(os.path.abspath(path))
        b = os.path.normcase(os.path.abspath(root))
        return os.path.commonpath([a, b]) == b and a != b
    except ValueError:
        return False


def create_server(host: str = "127.0.0.1", port: int = 8765) -> tuple[ThreadingHTTPServer, int]:
    last_error: OSError | None = None
    for offset in range(0, 25):
        try:
            server = ThreadingHTTPServer((host, port + offset), Handler)
            server.daemon_threads = True
            return server, port + offset
        except OSError as exc:
            last_error = exc
            continue
    raise OSError(f"Could not find a free port near {port}: {last_error}")


def main(port: int = 8765, open_browser: bool = True) -> None:
    server, actual_port = create_server("127.0.0.1", port)
    url = f"http://127.0.0.1:{actual_port}/"
    print()
    print("  Prune — clean up your digital life, privately.")
    print(f"  Open:   {url}")
    print(f"  State:  {state_dir()}")
    print("  Local only: nothing leaves this PC. Press Ctrl+C to stop.")
    print()
    if open_browser:
        threading.Timer(0.7, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
