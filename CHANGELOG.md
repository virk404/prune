# Changelog

All notable changes to Prune are listed here. The format loosely follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Prune uses
[semantic versioning](https://semver.org/).

## [0.1.0] — 2026-12-29

First public release.

### Added

- **Local web app** (binds to `127.0.0.1` only) with a scan builder, folder browser,
  dashboard, per-category tabs, quarantine view and share card.
- **Files check** — exact duplicates (size → 64 KB head hash → SHA-256, oldest copy
  suggested as keep), large files (≥ 100 MB), old installers (`.exe/.msi/.msix/.msp`,
  ≥ 180 days), empty folders.
- **Photos check** — perceptual dHash with a BK-tree for near-duplicates, exact copies
  and blur detection (Laplacian variance). Keeps the sharpest, highest-resolution copy;
  near-duplicates are only auto-selected when their visual distance is ≤ 2/64.
- **Leaky-files check** — PDF (Info, XMP, annotations, attachments), Office documents
  (core + extended properties, comments, tracked changes), JPEG (EXIF, GPS, XMP, IPTC,
  comments) and PNG (text chunks). Saves a cleaned copy for PDF, Office, JPEG and PNG;
  the original is never touched.
- **Inbox check** — read-only sender analysis of `.mbox` / `.eml` exports: top senders,
  newsletters and bulk mail via `List-Unsubscribe`, quiet senders.
- **Digital Clutter Score** — transparent 0–100 score with a per-area breakdown and a
  verdict (Spotless / Tidy / Cluttered / Heavy clutter / Digital hoarder). The score and
  totals are re-derived from the items after every quarantine, restore or clean.
- **Quarantine + undo** — nothing is deleted. Every batch has a manifest and can be
  restored in full or item by item, from the web app, the Undo toast or the CLI.
- **Share card** — a 1200×630 PNG rendered in your browser showing only totals.
- **Reports** — Markdown and JSON reports from the dashboard or `python prune.py report`.
- **CLI** — `scan`, `scans`, `report`, `clean` (dry run unless `--yes`), `undo`,
  `quarantine`, `scrub`.
- **Windows launchers** — `Prune.cmd`, `PruneCLI.cmd`, `Setup.cmd`.
- **Tests and tools** — `unittest` suite with synthetic fixtures, a demo-PC generator
  (`tools/make_demo.py`) and a screenshot script (`tools/make_screenshots.py`).

### Notes

- Core features need only Python 3.10+ and the standard library. Pillow (photos) and
  pypdf (PDF inspection and cleaning) are optional extras.
