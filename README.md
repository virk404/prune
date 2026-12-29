# Prune

**Clean up your digital life. Privately.**

[![CI](https://github.com/virk404/prune/actions/workflows/ci.yml/badge.svg)](https://github.com/virk404/prune/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/virk404/prune?label=release&color=2ea043)](https://github.com/virk404/prune/releases/latest)
![Platform: Windows](https://img.shields.io/badge/platform-Windows-0b7ad4)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Local only](https://img.shields.io/badge/local--first-100%25-2ea043)

[![Download Prune for Windows](https://img.shields.io/badge/Download%20for%20Windows-v0.1.0%20%C2%B7%20Prune.exe-2ea043?style=for-the-badge)](https://github.com/virk404/prune/releases/latest)

Prune scans the folders you choose on your PC — Downloads, Desktop, Documents, Pictures, any
folder — and finds the clutter you keep meaning to deal with: duplicate files, old installers,
empty folders, look-alike and blurry photos, documents that leak your name or location, and
inbox noise. It turns that into one honest **Digital Clutter Score** (0–100), then lets you
**quarantine** what you pick. **Nothing is deleted. Everything can be put back in one click.**

No cloud, no account, no AI, no uploads, no telemetry. The interface is served from
`127.0.0.1`; the backend is Python standard library only.

[Quick start](#quick-start) · [Screenshots](#screenshots) · [Documentation](#documentation) ·
[For developers](#for-developers) · [**Star the repo ⭐**](https://github.com/virk404/prune)

## Demo

![Prune demo — scan the synthetic demo PC, quarantine safe wins, undo](docs/screenshots/demo.gif)

A real run on the synthetic demo PC (`tools/make_demo.py`; every name, file and coordinate in
it is made up): pick folders → **Scan for clutter** → **85/100 · Digital hoarder**, 195 MB
reclaimable → **Quarantine safe wins** (11 items) → **36/100 · Cluttered**, 157 MB →
**Undo** → back to **85/100**, 195 MB. The score is re-counted from the active items after
every action.

> **What Prune is not.** It never deletes, shreds or overwrites files — quarantine is a move
> with a manifest, and emptying it is left to you in Explorer. It does not edit Office files
> in place (comments and tracked changes are flagged, not removed), does not read cloud-only
> placeholders, archive contents or Outlook `.pst`/`.olm`, and is built for Windows (the Python
> core is portable; the launchers and screenshots target Windows). The score is a weighted
> average of the checks you ran, so compare scans that ran the same checks. And `Prune.exe`
> is not code-signed, so SmartScreen warns on first run — [that's expected](#windows-smartscreen-explained).

## Quick start

**Option A — download `Prune.exe`** (recommended; nothing to install, no Python needed).

1. Open the [latest release](https://github.com/virk404/prune/releases/latest) and download
   **`Prune.exe`**. `state/` is created in the same folder as the exe.
2. Double-click it. Windows may show a SmartScreen warning — see
   [below](#windows-smartscreen-explained).
3. Your browser opens Prune. Pick folders, press **Scan for clutter**, review the findings,
   and quarantine what you want. Not sure? Press **Undo** on the toast, or **Restore** in
   *Quarantine*.

**Option B — run from source** (needs Windows 10/11 and
[Python 3.10+](https://www.python.org/downloads/); tick *Add python.exe to PATH*).

1. Download `prune-windows.zip` from the [latest release](https://github.com/virk404/prune/releases/latest)
   and unzip it — or `git clone` it (see [For developers](#for-developers)).
2. Double-click **`Setup.cmd`** once. It checks Python and offers to install the two optional
   packages, Pillow (photos) and pypdf (PDF cleaning). Prune works without them.
3. Double-click **`Prune.cmd`**. Your browser opens `http://127.0.0.1:8765`; if that port is
   busy, Prune picks the next free one.

Prefer the terminal? `PruneCLI.cmd scan "%USERPROFILE%\Downloads"`, `Prune.exe …` or
`python prune.py …` — see [docs/CLI.md](docs/CLI.md). `START-HERE.txt` has the same steps in
plain text. Verify downloads against `SHA256SUMS.txt` on the release page:
`Get-FileHash .\Prune.exe -Algorithm SHA256`.

### Windows SmartScreen, explained

`Prune.exe` is not code-signed — a code-signing certificate costs money every year — so
Windows shows the standard "Windows protected your PC" warning for an unsigned app it has not
seen before. If you downloaded it from the releases page, click **More info**, then **Run
anyway**. The `.cmd` files in the source zip are plain text batch scripts and can trigger the
same prompt: choose **More info → Run anyway**, or right-click → **Edit** to read every line
in Notepad. You never have to run a binary: run from source, or build the exe yourself with
`python tools/build_release.py` (needs `pip install pillow pypdf pyinstaller`).

## What Prune finds

| Check | What it looks for | Good to know |
|---|---|---|
| **Files** | Exact duplicates, files ≥ 100 MB, installers older than 180 days, empty folders | Duplicates are confirmed by size → 64 KB head hash → SHA-256; the oldest copy is suggested to keep |
| **Photos** | Exact copies, near-duplicates, blurry shots | dHash + BK-tree clustering. Keeps the sharpest, highest-resolution copy; look-alikes are only pre-ticked when they are nearly identical |
| **Leaky files** | PDF, Office (`.docx/.xlsx/.pptx` + macro variants), JPEG and PNG metadata | Author, company, software, edit history, GPS, XMP, PDF attachments and annotations, PNG text chunks, Office comments and tracked changes |
| **Inbox** | Top senders, newsletter lists, bulk mail, senders you have not heard from in a year | Read-only: reads `.mbox` / `.eml` exports. Never signs in, sends, deletes or unsubscribes |

Every finding carries a plain-language reason. Nothing is quarantined or pre-selected unless
Prune is confident; fuzzy calls (near-duplicate photos, blurry photos, cleaned documents) are
shown as suggestions or information only. The full deep dive is in
[docs/FEATURES.md](docs/FEATURES.md).

## Screenshots

| | |
|---|---|
| ![Home](docs/screenshots/home.png) | ![Dashboard](docs/screenshots/dashboard.png) |
| **Home** — pick folders, checks and an optional mailbox export | **Dashboard** — score, reclaimable space and per-area breakdown (before any action: 85) |
| ![Files](docs/screenshots/files.png) | ![Photos](docs/screenshots/photos.png) |
| **Files** — duplicate groups with keep/extras, large files, old installers, empty folders | **Photos** — groups with thumbnails, keeper marked |
| ![Leaky files](docs/screenshots/leaks.png) | ![Inbox](docs/screenshots/inbox.png) |
| **Leaky files** — findings and cleaned copies | **Inbox** — senders, newsletters, quiet senders |
| ![Quarantine](docs/screenshots/quarantine.png) | ![Dashboard after](docs/screenshots/dashboard-after.png) |
| **Quarantine** — restore a whole batch or one item | **Dashboard after** — one cleaned copy + one batch: 85 → 46, live totals |
| ![Home after](docs/screenshots/home-after.png) | ![Share card](docs/screenshots/share-card.png) |
| **Home after** — the latest scan carries its live score | **Share card** — 1280×640 PNG with score, verdict and totals only |

Every image comes from the synthetic demo PC (`python tools/make_screenshots.py`); all names,
companies, addresses and coordinates in it are invented.

## Privacy in one line

**Nothing leaves your PC.** No CDNs, no web fonts, no analytics, no update checks, no AI APIs;
the web server listens on `127.0.0.1` only and rejects other `Host` names. Scans, quarantined
files and cleaned copies live in `state/` next to `Prune.exe` (or `prune.py`, or
`PRUNE_STATE_DIR`). Prune never deletes a file, never overwrites an original, and never signs
in to your mailbox. The only optional network use is `Setup.cmd` installing Pillow and pypdf
from PyPI — and `Prune.exe` already includes both. Details: [docs/PRIVACY.md](docs/PRIVACY.md).

## Documentation

| Page | What is inside |
|---|---|
| [docs/SCORE.md](docs/SCORE.md) | Formula, verdict bands, worked example and how the live re-count works |
| [docs/CLI.md](docs/CLI.md) | Every command, flag and exit code |
| [docs/PRIVACY.md](docs/PRIVACY.md) | What Prune never does, where `state/` lives, how to remove it completely |
| [docs/FAQ.md](docs/FAQ.md) | Download choices, SmartScreen, troubleshooting and the full limits list |
| [docs/FEATURES.md](docs/FEATURES.md) | What each check reads, what a cleaned copy removes, quarantine and the share card |
| [docs/DEVELOPING.md](docs/DEVELOPING.md) | Tests, CI, demo/screenshot/GIF tools and the release build |

## For developers

```bat
git clone https://github.com/virk404/prune.git
cd prune
python -m pip install -r requirements-optional.txt
python -m unittest discover -s tests -v
python prune.py --no-browser
```

- **Tests:** 15 `unittest` tests over synthetic fixtures — scanning, scoring, live re-counting
  after quarantine/restore, undo, cleaning, reports and the HTTP API. CI (GitHub Actions,
  Windows, Python 3.10 and 3.12) runs the suite and `node --check` on `app/static/*.js` for
  every push and pull request.
- **Tools:** `tools/make_demo.py` builds the synthetic demo PC; `tools/make_screenshots.py`
  regenerates every image in `docs/screenshots/`, including `demo.gif` and the 1280×640
  `social-preview.png`; `tools/build_release.py` builds `Prune.exe`, `prune-windows.zip` and
  `SHA256SUMS.txt`. See [docs/DEVELOPING.md](docs/DEVELOPING.md).
- **Contributing:** read [CONTRIBUTING.md](CONTRIBUTING.md) first. The promises at the top —
  never delete user files, never overwrite originals, no runtime network calls, no new
  required dependencies, explain every finding — are the review checklist.
- **License:** MIT ([LICENSE](LICENSE)); third-party credits in [CREDITS.md](CREDITS.md).

If Prune saved you some disk space or a messy afternoon, **star the repo** — it helps other
people find it. Bug reports and real-world feedback are welcome through the issue templates.
