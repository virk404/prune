# Credits

Prune is built and maintained by [virk404](https://github.com/virk404).

## Runtime

Prune has **no bundled third-party code**. The backend, the interface and the CLI use only
the Python standard library, plain HTML, CSS and JavaScript. Icons are hand-drawn inline SVG
paths in `app/static/icons.js`; there are no icon packs, web fonts, CDN scripts or trackers.

Two optional packages from PyPI unlock extra checks. They are not required, not vendored, and
only installed if you ask `Setup.cmd` to (or run `pip install -r requirements-optional.txt`).
The `Prune.exe` release download bundles them so Windows users need no separate install:

| Package | Used for | License |
|---|---|---|
| [Pillow](https://python-pillow.org/) | Photo decoding, thumbnails, dHash and blur detection | MIT-CMU (HPND) |
| [pypdf](https://pypdf.readthedocs.io/) | PDF inspection and cleaned PDF copies | BSD-3-Clause |

## Development tools (not shipped, not required to run Prune from source)

- **Microsoft Edge** or **Google Chrome** in headless mode — used by
  `tools/make_screenshots.py`, `tools/capture_share_card.js` and
  `tools/capture_demo_gif.js` to capture the README screenshots, share card and demo GIF.
- **Node.js 22+** — used only by `tools/capture_share_card.js` and
  `tools/capture_demo_gif.js` (built-in `fetch` and `WebSocket`; no npm packages).
- **ffmpeg** — optional; used by `tools/assemble_gif.py` to encode `docs/screenshots/demo.gif`
  with a shared palette. Without it the tool falls back to Pillow.
- **PyInstaller** — used only by `tools/build_release.py` to build the optional `Prune.exe`
  release download (GPL-2.0 with a special exception that permits bundling apps under any
  license). Prune itself does not require it.
- **Python `unittest`** — test runner.

## Demo data

Everything in `tools/make_demo.py` — the person, companies, file names, e-mail addresses,
photos and GPS coordinates — is generated from scratch and fictional. No real documents,
mailboxes or photos are included in this repository.
