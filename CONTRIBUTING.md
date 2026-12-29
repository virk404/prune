# Contributing to Prune

Thanks for wanting to make Prune better. It is a small, deliberately boring codebase:
Python standard library on the back end, plain JavaScript and CSS on the front end, no
build step, no frameworks, no telemetry.

## Ground rules

These are the promises Prune makes to the people who run it. Please keep them:

1. **Never delete user files.** The only write operations on a scanned folder are
   *moving* an item into `state/quarantine/` (with a manifest so it can be restored)
   *creating* folders again when an empty folder is restored, and writing cleaned
   copies into `state/cleaned/`.
2. **Never overwrite an original** when cleaning metadata.
3. **Never add network calls at runtime.** No CDNs, no fonts fetched from the web, no
   analytics, no AI services, no auto-update pings. The server binds to `127.0.0.1`.
4. **No new required dependencies.** Optional features may use a package (declared in
   `requirements-optional.txt`), but Prune must keep working without it and say so in the UI.
5. **Explain every finding.** Each item has a plain-language reason; each score point has
   a breakdown line. If a heuristic is fuzzy (photos, blur), say so and do not auto-select it.

## Getting set up

```bat
git clone https://github.com/virk404/prune.git
cd prune
python -m unittest discover -s tests -v
python prune.py --no-browser
```

Python 3.10 or newer. Install `requirements-optional.txt` if you want to work on the
photo checks or PDF cleaning (`pip install -r requirements-optional.txt`).

## Where things live

| Path | What it does |
|---|---|
| `prune.py` | CLI entry point and web-app launcher |
| `app/server.py` | `ThreadingHTTPServer`, JSON API, static files |
| `app/static/` | Single-page UI: `icons.js`, `core.js`, `home.js`, `scan-core.js`, `views-files-photos.js`, `views-leaks-inbox.js`, `quarantine.js`, `app.js`, `styles.css` |
| `lib/walk.py` | Shared, read-only directory walker |
| `lib/scanners/` | One module per check plus the `run_scan` orchestrator |
| `lib/score.py`, `lib/recount.py` | Score model and live re-counting after actions |
| `lib/actions/` | Quarantine, restore, cleaning, Markdown report |
| `tests/` | `unittest` suite and synthetic fixture builders |
| `tools/` | Demo-PC generator and screenshot helper |

## Adding a check or an item type

1. Emit items from your scanner with the common shape (see any item written by
   `lib/scanners/files.py`): `id`, `category`, `kind`, `title`, `path`, `size`,
   `reclaimable`, `safe`, `action` (`quarantine` / `keep` / `clean` / `info`), `keep`,
   `group`, `is_dir`, `reason`, `details`, `status: "active"`.
2. If it is quarantinable, make sure `lib/recount.py` knows how to re-derive whatever
   summary numbers your category contributes to the score.
3. Render it in the matching view file. Escape everything with `P.esc()`, and attach
   behaviour with `addEventListener` — no inline `on*` handlers built from data.
4. Add a fixture in `tests/fixtures.py` and a test in `tests/test_smoke.py`.

## Pull requests

- Keep commits focused and describe *why* in the message.
- Run `python -m unittest discover -s tests` and `node --check app/static/*.js`-style
  syntax checks before opening a PR.
- UI changes: include a screenshot captured from a demo folder (`python tools\make_demo.py`),
  never from your real Downloads folder.
- Never include personal data, real mailbox exports or `state/` contents in a PR.

## Reporting bugs

Open an issue with: what you expected, what happened, your Windows version and Python
version, and the smallest folder layout that reproduces it. If the bug involves a file
format (PDF, DOCX, JPEG…), a tiny synthetic sample is ideal. Please do not attach
private documents.
