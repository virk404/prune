# Prune

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Platform: Windows](https://img.shields.io/badge/platform-Windows-0b7ad4)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)
![Local only](https://img.shields.io/badge/local--first-100%25-2ea043)

**Clean up your digital life. Privately.**

Prune scans the folders you choose — Downloads, Desktop, Documents, Pictures, any folder —
and finds the clutter you keep meaning to deal with: duplicate files, old installers, empty
folders, look-alike and blurry photos, documents that leak your name or location, and inbox
noise. It turns all of that into one honest **Digital Clutter Score**, then lets you
**quarantine** what you pick. Nothing is deleted. Everything can be put back in one click.

Runs 100% on your PC. No account, no cloud, no AI, no uploads, no telemetry. The backend is
Python standard library, the interface is plain HTML/CSS/JS served from `127.0.0.1`, and
there is no build step.

[**Quick start**](#quick-start) · [Screenshots](#screenshots) · [What Prune finds](#what-prune-finds) ·
[CLI](#cli) · [FAQ](#faq) · [**Star the repo ⭐**](https://github.com/virk404/prune)

## Demo

![Prune dashboard — Digital Clutter Score, reclaimable space and per-area breakdown](docs/screenshots/dashboard.png)

That is the synthetic demo PC from `tools/make_demo.py` (about 230 MB of made-up files and a
50-message mock mailbox). It starts at **85/100 — Digital hoarder**. After cleaning one leaky
document and quarantining six items, the same dashboard reads **46/100 — Cluttered** and the
reclaimable number drops by 63 MB — because the score is re-counted from what is actually
still active, not frozen at scan time.

## What Prune finds

| Check | What it looks for | Good to know |
|---|---|---|
| **Files** | Exact duplicates, files ≥ 100 MB, installers older than 180 days, empty folders | Duplicates are confirmed by size → 64 KB head hash → SHA-256; the oldest copy is suggested to keep |
| **Photos** | Exact copies, near-duplicates, blurry shots | dHash + BK-tree clustering. Keeps the sharpest, highest-resolution copy; look-alikes are only pre-ticked when they are nearly identical |
| **Leaky files** | PDF, Office (`.docx/.xlsx/.pptx` + macro variants), JPEG and PNG metadata | Author, company, software, edit history, GPS, XMP, PDF attachments and annotations, PNG text chunks, Office comments and tracked changes |
| **Inbox** | Top senders, newsletter lists, bulk mail, senders you have not heard from in a year | Read-only: reads `.mbox` / `.eml` exports. Never signs in, sends, deletes or unsubscribes |

Every finding carries a plain-language reason. Nothing is quarantined or pre-selected unless
Prune is confident; fuzzy calls (near-duplicate photos, blurry photos, cleaned documents) are
shown as suggestions or information only.

### Files

![Files tab — duplicate groups with keep/extras choice](docs/screenshots/files.png)

Duplicate groups are expanded so you can see exactly which copy is kept (the oldest one) and
which extras are ticked. You can swap the keeper or select extras by hand before quarantining.

### Photos

![Photos tab — photo groups with thumbnails and the kept shot marked](docs/screenshots/photos.png)

Thumbnails are generated locally and cached in `state/thumbs/`. For each group Prune marks the
keeper and explains why: sharpness first (shots within 8% of the top sharpness count as tied),
then resolution, then file size, then age. Blurry photos are listed separately and never
pre-selected.

### Leaky files

![Leaky files tab — findings and one cleaned copy](docs/screenshots/leaks.png)

Prune shows the exact fields found in each file. **Clean** writes a stripped copy to
`state/cleaned/` and leaves the original untouched. PDF comment annotations and attachments are
removed from the cleaned copy; Office comments and tracked changes are only flagged (open the
document in Office if you want to remove those).

### Inbox

![Inbox tab — sender stats, newsletter lists and unsubscribe links](docs/screenshots/inbox.png)

Newsletter and bulk mail is detected from `List-Unsubscribe`, `List-Id` and `Precedence`
headers. Unsubscribe links are opened by *you* in your own browser; Prune never clicks them.

### Quarantine and undo

![Quarantine view — a batch of moved items with restore buttons](docs/screenshots/quarantine.png)

Quarantining moves items into `state/quarantine/<batch-id>/` and writes a `manifest.json` with
the original location of every file. **Restore** puts them back (re-creating empty folders if
needed) and makes them active again in the scan, so you can change your mind twice.

### Share card

<img src="docs/screenshots/share-card.png" alt="Prune share card — 1200x630 PNG with score, verdict and totals" width="720">

The **Share result** button renders a 1200×630 PNG in your browser with only the score, verdict
and totals — no file names, no paths, no preview — so it is safe to post.

## Quick start

**You need:** Windows 10/11 and [Python 3.10 or newer](https://www.python.org/downloads/)
(tick *Add python.exe to PATH*). Nothing else is required.

1. Download or clone this repo.
2. Double-click **`Setup.cmd`** (optional, one time). It checks Python and offers to install
   the two optional packages.
3. Double-click **`Prune.cmd`**. Your browser opens `http://127.0.0.1:8765`.
   If that port is busy Prune picks the next free one.

If Windows SmartScreen warns about the `.cmd` files, choose **More info → Run anyway**. They
are plain text files; open them in Notepad to see every line.

Then in the app:

1. Pick the folders to scan. Suggested folders are Downloads, Desktop, Documents and Pictures;
   add any other folder by pasting its path and pressing **Add**, or with **Browse**. To run
   the mail check, paste or pick a **Mailbox export** (`.mbox` / `.eml`).
2. Turn checks on or off (Files, Photos, Leaky files, Inbox — all on by default).
3. Press **Scan for clutter**.
4. Review the findings. Tick what you want gone and press **Quarantine selected** — or use
   **Quarantine safe wins** on the overview to take only the high-confidence items.
5. Not sure about a batch? Press **Undo** on the toast, or open **Quarantine** in the sidebar
   and press **Restore**.

Prefer the terminal? `PruneCLI.cmd` or `python prune.py ...` — see [CLI](#cli).

> Prefer reading first? `START-HERE.txt` has the same steps in plain text.

## The score

The Digital Clutter Score runs from **0 to 100**; higher means more clutter.

| Score | Verdict |
|---|---|
| 0–14 | Spotless |
| 15–34 | Tidy |
| 35–54 | Cluttered |
| 55–74 | Heavy clutter |
| 75–100 | Digital hoarder |

It is the weighted average of the checks you ran, so a scan with only Files selected is scored
out of the Files points. Each area has a visible cap and a visible reason:

| Area | Max points | Reaches the cap when |
|---|---|---|
| Duplicate files | 35 | 15% of scanned bytes are exact copies |
| Large files | 10 | 40% of scanned bytes are files over 100 MB |
| Old installers | 10 | 6 installers are older than 180 days |
| Photo clutter | 20 | 25% of photo bytes are reclaimable (duplicates + blurry) |
| Leaky documents | 10 | 10 files reveal personal or hidden details |
| Inbox news noise | 15 | 60% of messages are newsletters or bulk mail |

The dashboard lists every point earned next to its reason, and the score is **re-counted
after every action**: quarantined items stop counting, restored items count again, and cleaned
copies do not hide the original (it still leaks until you deal with it).

## CLI

```
python prune.py                              open the local web app
python prune.py scan <folder> ...            scan folders and save the result
python prune.py scan <folder> --categories files,photos
python prune.py scan --inbox "C:\path\mail.mbox" --categories inbox
python prune.py scans                        list saved scans
python prune.py report latest --out report.md
python prune.py report latest --format json
python prune.py clean --safe                 dry run: show which safe items would move
python prune.py clean --safe --yes           move them into quarantine
python prune.py clean --ids id1,id2 --yes    pick specific items
python prune.py quarantine                   list quarantine batches
python prune.py undo last                    restore the newest batch
python prune.py scrub letter.pdf photo.jpg   save cleaned copies of leaky files
python prune.py --port 8800 --no-browser     web app on another port, do not open a browser
python prune.py --version
```

Useful flags: `scan --no-save` for a one-off look, `scan --json` for machine-readable output,
`serve --port N` to run the web app explicitly. `clean` never moves anything without `--yes`.
`scrub` writes cleaned copies into `state/cleaned/` as `<name>-cleaned.<ext>` and leaves the
original untouched.

## Where your data lives

Everything Prune remembers is inside `state/` next to `prune.py` (override with the
`PRUNE_STATE_DIR` environment variable):

```
state/
  scans/        saved scan results (JSON, one per scan)
  quarantine/   batches you moved, each with a manifest.json
  cleaned/      cleaned copies of leaky files
  thumbs/       cached thumbnails for the Photos tab
```

- Delete `state/scans` and `state/thumbs` any time to forget past scans.
- Do **not** delete `state/quarantine` until you have restored what you want: that is where
  the quarantined files live.
- Scans record file names, paths and metadata values (author, GPS coordinates and similar)
  because that is what the leak report is about. Treat `state/` as private to your PC.

## Privacy and safety

What Prune **never** does:

- **Never deletes your files.** Quarantine is a move into `state/quarantine/` with a manifest;
  restore is one click, per item or for the whole batch.
- **Never overwrites an original.** Cleaned copies of leaky files go to `state/cleaned/`.
- **Never touches your mailbox.** The inbox check only reads `.mbox` / `.eml` files you point
  it at; it does not log in, send, delete or unsubscribe.
- **Never calls the network.** No CDNs, no web fonts, no analytics, no update checks, no AI
  APIs at runtime. The web server listens on `127.0.0.1` only and rejects other `Host` names.
- **Never modifies folders you did not scan.** The shared walker skips `state/`, `.git/`,
  `node_modules/` and similar system folders; shortcuts/symlinks are not followed.

The only time Prune uses the internet is `Setup.cmd`, if you ask it to `pip install` the
optional packages from PyPI.

## Optional packages

Core checks (files, metadata inspection without PDF parsing, inbox) need only Python.
Two packages from `requirements-optional.txt` make the rest stronger:

| Package | Unlocks | Without it |
|---|---|---|
| `Pillow` | Photo duplicates, blur detection, photo thumbnails | Photos tab says it is skipped |
| `pypdf` | Full PDF inspection (Info, XMP, annotations, attachments) and cleaned PDF copies | PDFs still get a basic check, but cannot be cleaned |

Install them with `Setup.cmd` or `pip install -r requirements-optional.txt`. Prune checks at
runtime and tells you in the UI when something needs a missing package.

## Screenshots

| | |
|---|---|
| ![Scan builder home](docs/screenshots/home.png) | ![Dashboard after quarantine](docs/screenshots/dashboard-after.png) |
| Home — pick folders, checks, and an optional mailbox export | Dashboard after the batch — score 85 → 46, live totals |
| ![Files](docs/screenshots/files.png) | ![Photos](docs/screenshots/photos.png) |
| Files — duplicates, large files, old installers, empty folders | Photos — groups with thumbnails, keeper marked |
| ![Leaks](docs/screenshots/leaks.png) | ![Inbox](docs/screenshots/inbox.png) |
| Leaky files — findings and cleaned copies | Inbox — senders, newsletters, quiet senders |
| ![Quarantine](docs/screenshots/quarantine.png) | ![Home after](docs/screenshots/home-after.png) |
| Quarantine — restore a whole batch or one item | Home after — the latest scan carries its live score |

Every screenshot comes from the synthetic demo PC (`python tools/make_screenshots.py`); all
names, companies, addresses and coordinates in it are invented.

## Tests and development

```
python -m unittest discover -s tests -v
```

15 `unittest` tests build throwaway fixture folders (duplicates, large files, synthetic
photos, leaky PDF/DOCX/XLSX/JPEG/PNG, a mock `.mbox`) and cover scanning, scoring, the live
re-count after quarantine/restore, undo semantics, cross-category dedupe, cleaning
idempotency, reports and the HTTP API. No third-party test runner is needed.

Developer tools:

| Command | What it does |
|---|---|
| `python tools/make_demo.py --force --scan` | Build a synthetic messy PC under `%PUBLIC%\PruneDemo` (safe to delete) and scan it into `demo/state` |
| `python tools/make_screenshots.py` | Rebuild the demo, apply the demo story (one clean + one quarantine batch) and re-capture `docs/screenshots/` with headless Edge/Chrome |
| `node tools/capture_share_card.js <url> <out.png>` | Render just the share card (Node 22+) |

Both tools keep everything inside `demo/` (gitignored) and `%PUBLIC%\PruneDemo`, never your
real folders. Set `PRUNE_STATE_DIR` to put runtime state somewhere else.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the code map and the rules a pull request must keep.

## Limits

Prune is deliberately small. It does not:

- shred, delete or overwrite anything — emptying the quarantine is left to you in Explorer;
- edit Office files in place (Word comments and tracked changes are flagged, not removed);
- scan iCloud/Google Drive cloud-only placeholders, network shares or inside archives
  (`.zip`, `.7z`, `.rar`);
- read Outlook `.pst`/`.olm` mailboxes — export to `.mbox` / `.eml` first;
- run on macOS or Linux as a first-class target (the Python core is portable; the `.cmd`
  launchers and screenshots target Windows).

## FAQ

**Is my data uploaded anywhere?**
No. There is no server but the one on your own machine, and it only answers on `127.0.0.1`.

**Does it use AI?**
No. Every check is a deterministic rule or hash you can read in `lib/scanners/`.

**What happens if I quarantine something I need?**
Open **Quarantine** in the sidebar and press **Restore** (or `python prune.py undo last`). The
file returns to its original folder and becomes active in the scan again.

**Why does the score change after I quarantine something?**
Because it is recomputed from the active items after every action. Quarantining clutter lowers
the score; restoring it raises the score back.

**Can I scan more than one folder?**
Yes — add as many as you like, or pass several to `python prune.py scan`. Folders that overlap
are merged so nothing is scanned twice.

**A scan is slow or stops early.**
Prune caps very large libraries (for example 200,000 files walked and 4,000 photos analysed
per scan). Scan the folders that matter most, or use `--categories` to skip a check.

**Photos tab says "skipped".**
Install Pillow: run `Setup.cmd` and accept the optional packages, or
`pip install -r requirements-optional.txt`.

**How do I remove Prune completely?**
Restore any quarantine batches you still want (or copy the files out of
`state/quarantine/`), then delete the Prune folder. Nothing is installed elsewhere and no
registry keys or services are created.

## License

MIT — see [LICENSE](LICENSE). Third-party components are listed in [CREDITS.md](CREDITS.md).
