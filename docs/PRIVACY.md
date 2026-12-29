# Privacy, safety and your data

Prune is local-first by design: the program, the analysis, the results and the quarantine
all stay on your PC.

## What Prune never does

- **Never deletes your files.** Quarantine is a move into `state/quarantine/` with a manifest;
  restore is one click, per item or for the whole batch. Emptying the quarantine is left to
  you in Explorer.
- **Never overwrites an original.** Cleaned copies of leaky files go to `state/cleaned/`.
- **Never touches your mailbox.** The inbox check only reads `.mbox` / `.eml` files you point
  it at; it does not log in, send, delete or unsubscribe.
- **Never calls the network at runtime.** No CDNs, no web fonts, no analytics, no update
  checks, no AI APIs. The web server listens on `127.0.0.1` only and rejects other `Host`
  names (DNS rebinding protection).
- **Never modifies folders you did not scan.** The shared walker skips Prune's own `state/`
  folder plus `.git`, `node_modules`, virtualenvs, caches, `$RECYCLE.BIN` and similar system
  folders; shortcuts, symlinks and junctions are not followed.
- **Never puts file names on the share card.** **Share result** renders a 1280×640 PNG with
  only the score, verdict, totals and counts.

The only time Prune uses the internet is `Setup.cmd`, if you ask it to `pip install` the
optional packages from PyPI (or when you install Python itself).

## Where your data lives

Everything Prune remembers is inside `state/`:

| Run as | Default `state/` location |
|---|---|
| `python prune.py` / `Prune.cmd` (from source) | `state/` next to `prune.py` |
| `Prune.exe` (single-file release download) | `state/` next to `Prune.exe` |
| Anything, with `PRUNE_STATE_DIR` set | the folder named in `PRUNE_STATE_DIR` |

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
- Scans record file names, paths and metadata values (author, company, GPS coordinates and
  similar) because that is what the leak report is about. Inbox scans record sender addresses
  and counts. Treat `state/` as private to your PC, and never attach it to a bug report.
- Cleaned copies in `state/cleaned/` are stripped of the metadata Prune knows how to remove,
  but they are still copies of your documents — review before sharing them.

## Removing Prune completely

1. Restore any quarantine batches you still want (or copy the files out of
   `state/quarantine/`).
2. Delete the Prune folder — or, for the single-file download, `Prune.exe` and the `state/`
   folder next to it.
3. Done. Nothing is installed elsewhere; no registry keys, services or scheduled tasks are
   created.

## The release downloads

- `Prune.exe` is built from this repository's source with PyInstaller (one file, no Python
  needed). It is **not code-signed**, so Windows SmartScreen may warn the first time you run
  it; see the SmartScreen section in the README for exact clicks and for checking the
  SHA-256 hash.
- `prune-windows.zip` contains the plain source files — every `.cmd` is a text file you can
  open in Notepad, and every Python file is readable. It needs Python 3.10+ (see the README).
- Both are published on the [releases page](https://github.com/virk404/prune/releases/latest)
  together with `SHA256SUMS.txt`.

## Network surface, in detail

- The web app binds `127.0.0.1` only and rejects requests whose `Host` header is not the local
  address. It serves local static files and a JSON API; there is no outbound HTTP client in
  the codebase.
- Prune has no account system, no telemetry, no crash reporting, no update checker, no
  remote fonts and no third-party scripts. The interface is hand-written HTML/CSS/JS with
  inline SVG icons.
- The inbox view shows unsubscribe links from your own mail headers. They open only when
  **you** click them in your browser; Prune itself never requests them.
