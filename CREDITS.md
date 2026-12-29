# Credits

Prune is built and maintained by [virk404](https://github.com/virk404).

## Runtime

Prune has **no bundled third-party code**. The backend, the interface and the CLI use only
the Python standard library, plain HTML, CSS and JavaScript. Icons are hand-drawn inline SVG
paths in `app/static/icons.js`; there are no icon packs, web fonts, CDN scripts or trackers.

Two optional packages from PyPI unlock extra checks. They are not required, not vendored, and
only installed if you ask `Setup.cmd` to (or run `pip install -r requirements-optional.txt`):

| Package | Used for | License |
|---|---|---|
| [Pillow](https://python-pillow.org/) | Photo decoding, thumbnails, dHash and blur detection | MIT-CMU (HPND) |
| [pypdf](https://pypdf.readthedocs.io/) | PDF inspection and cleaned PDF copies | BSD-3-Clause |

## Development tools (not shipped, not required to run Prune)

- **Microsoft Edge** or **Google Chrome** in headless mode — used by
  `tools/make_screenshots.py` and `tools/capture_share_card.js` to capture the README
  screenshots.
- **Node.js 22+** — used only by `tools/capture_share_card.js` (built-in `fetch` and
  `WebSocket`; no npm packages).
- **Python `unittest`** — test runner.

## Demo data

Everything in `tools/make_demo.py` — the person, companies, file names, e-mail addresses,
photos and GPS coordinates — is generated from scratch and fictional. No real documents,
mailboxes or photos are included in this repository.
