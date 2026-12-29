# Developing Prune

Prune is a small, deliberately boring codebase: Python standard library on the back end, plain
JavaScript and CSS on the front end, no build step, no frameworks, no telemetry.

## Getting set up

```bat
git clone https://github.com/virk404/prune.git
cd prune
python -m pip install -r requirements-optional.txt
python -m unittest discover -s tests -v
python prune.py --no-browser
```

Python 3.10 or newer. Pillow and pypdf are optional at runtime but the test suite imports
them (for photo fixtures and PDF checks), so install `requirements-optional.txt` before
running the tests.

## Tests

```bat
python -m unittest discover -s tests -v
```

The 15 `unittest` tests build throwaway fixture folders (duplicates, large files, synthetic
photos, leaky PDF/DOCX/XLSX/JPEG/PNG, a mock `.mbox`) and cover scanning, scoring, the live
re-count after quarantine/restore, undo semantics, cross-category dedupe, cleaning
idempotency, reports and the HTTP API. No third-party test runner is needed.

Syntax-check the browser scripts (Node.js is only needed for this and the capture tools):

```powershell
Get-ChildItem app/static/*.js | ForEach-Object { node --check $_.FullName }
```

## Continuous integration

[`.github/workflows/ci.yml`](../.github/workflows/ci.yml) runs on `windows-latest` for Python
3.10 and 3.12 on every push to `main` and every pull request:

1. installs `requirements-optional.txt`;
2. runs `python -m unittest discover -s tests -v`;
3. checks every `app/static/*.js` with `node --check`.

The badge on the README reads:
`https://github.com/virk404/prune/actions/workflows/ci.yml/badge.svg`.

## Where things live

| Path | What it does |
|---|---|
| `prune.py` | CLI entry point and web-app launcher |
| `app/server.py` | `ThreadingHTTPServer`, JSON API, static files |
| `app/static/` | Single-page UI: `icons.js`, `core.js`, `home.js`, `scan-core.js`, `views-files-photos.js`, `views-leaks-inbox.js`, `quarantine.js`, `app.js`, `styles.css`, `index.html`, `favicon.svg` |
| `lib/walk.py` | Shared, read-only directory walker |
| `lib/scanners/` | One module per check plus the `run_scan` orchestrator |
| `lib/score.py`, `lib/recount.py` | Score model and live re-counting after actions |
| `lib/actions/` | Quarantine, restore, cleaning, Markdown report |
| `lib/store.py` | State folder layout, scan persistence, byte/count formatting |
| `tests/` | `unittest` suite and synthetic fixture builders |
| `tools/` | Demo PC, screenshots, GIF, share card, release build |
| `docs/` | Score, CLI, privacy, FAQ, features and these notes |

When running frozen with PyInstaller (`sys.frozen`), `lib/store.py` places `state/` next to
the executable instead of next to the bundled script, and `app/server.py` serves static files
from the bundle (`sys._MEIPASS`). `PRUNE_STATE_DIR` overrides the state location in both
modes.

## Demo data and screenshots

Everything visual in the README comes from the synthetic demo PC — every name, company, e-mail
address, photo and GPS coordinate is invented. The demo home lives in `%PUBLIC%\PruneDemo`
(marker file `PruneDemo.marker`); scan state lives in the gitignored `demo/state`. Your real
folders are never touched.

| Command | What it does |
|---|---|
| `python tools/make_demo.py --force --scan` | Build the synthetic messy home in `%PUBLIC%\PruneDemo` and scan it into `demo/state` |
| `python tools/make_screenshots.py` | Rebuild the demo, capture the pristine pages in `docs/screenshots/`, record `demo.gif` against a separate throwaway state folder, apply the demo story (one cleaned copy + one quarantine batch), capture the after pages, render the 1280×640 share card and copy it to `docs/screenshots/social-preview.png` |
| `node tools/capture_demo_gif.js <url> <framesDir>` | Drive headless Edge/Chrome over the DevTools protocol (no npm packages) and save JPEG frames + `frames.json` |
| `python tools/assemble_gif.py <framesDir> <out.gif>` | Resample the frames to a steady 12.5 fps timeline and encode the GIF (ffmpeg with `palettegen`/`paletteuse` when available, otherwise Pillow) |
| `node tools/capture_share_card.js <url> <out.png> [scanId]` | Render only the share card with headless Edge/Chrome |
| `python tools/build_release.py` | Build the release assets into `dist/` (see below) |

Requirements for the visual tools: Microsoft Edge or Google Chrome, Pillow, and Node.js 22+
(built-in `fetch` and `WebSocket`). ffmpeg is optional; without it the GIF falls back to
Pillow's quantiser and is slightly larger. Set `PRUNE_STATE_DIR` to keep runtime state
somewhere else; `PRUNE_DEMO_HOME` points the folder browser at the demo home.

`make_screenshots.py` accepts `--browser <path>`, `--skip-gif`, `--skip-share-card` and
`--keep-frames`.

## Building a release

```bat
python -m pip install pillow pypdf pyinstaller
python tools/build_release.py
```

The script:

1. reads the version from `lib/__init__.py`;
2. generates `build/icon.ico` (from the favicon leaf, with Pillow) and `build/version_info.txt`
   for the Windows file properties;
3. runs PyInstaller `--onefile --name Prune`, bundling `app/static` and excluding `tkinter`,
   `unittest` and `pydoc`, and writes `dist/Prune.exe`;
4. writes `dist/prune-windows.zip` — the source package (app, lib, tests, tools, docs,
   launchers, README and the other top-level docs) with `state/`, `demo/`, `dist/`, `build/`
   and caches left out;
5. writes `dist/SHA256SUMS.txt` for `Prune.exe` and `prune-windows.zip` and checks that
   `dist/Prune.exe --version` prints the expected version.

Flags: `--skip-exe` (zip + checksums only, needs an existing `dist/Prune.exe`) and
`--no-icon`. Publish all three files through the GitHub release page / API for tag `v0.1.0`.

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

## Ground rules for pull requests

See [CONTRIBUTING.md](../CONTRIBUTING.md). In short: never delete user files, never overwrite
originals, no runtime network calls or CDNs, no new required dependencies, and every finding
gets a plain-language reason. Run the tests and the JS syntax check before opening a PR, and
never attach private documents, mailbox exports or `state/` contents.
