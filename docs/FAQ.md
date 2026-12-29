# FAQ and limits

## Downloading and running

**Which download do I need?**

| Download | Needs | Best for |
|---|---|---|
| [`Prune.exe`](https://github.com/virk404/prune/releases/latest) | Windows 10/11, nothing else | Just running Prune. One file, includes Python, Pillow and pypdf |
| `prune-windows.zip` | Windows 10/11 and [Python 3.10+](https://www.python.org/downloads/) | Reading the source, running the `.cmd` launchers, hacking on Prune |

Both are on the [latest release](https://github.com/virk404/prune/releases/latest) together
with `SHA256SUMS.txt`. With the zip, run `Setup.cmd` once if you want the optional packages,
then double-click `Prune.cmd`.

**Why does Windows SmartScreen say "Windows protected your PC"?**

`Prune.exe` is not code-signed (a code-signing certificate costs money every year), so
Windows shows the standard warning for an unsigned app that has not built up a download
reputation yet. If you downloaded it from the releases page:

1. Click **More info**.
2. Click **Run anyway**.

The `.cmd` files in the source zip are plain text batch scripts and can trigger the same
"unrecognized app" prompt; choose **More info → Run anyway**, or right-click them and pick
**Edit** to read every line in Notepad. If you would rather not trust a binary, run Prune from
source (`python prune.py`) or build it yourself with `python tools/build_release.py`.

You can also verify the download against `SHA256SUMS.txt` in PowerShell:

```powershell
Get-FileHash .\Prune.exe -Algorithm SHA256
```

**Do I need Python?**

Not for `Prune.exe`. Yes for the source zip (`Prune.cmd`, `PruneCLI.cmd`, `python prune.py`):
Python 3.10 or newer, with *Add python.exe to PATH* ticked in the installer. `Setup.cmd`
offers to install the two optional packages, Pillow and pypdf.

**Where does `Prune.exe` keep its data?**

In a `state/` folder next to `Prune.exe` (or wherever `PRUNE_STATE_DIR` points). Deleting
`Prune.exe` and that folder removes Prune completely. See [PRIVACY.md](PRIVACY.md).

**Does Prune auto-update or phone home?**

No. There is no update checker, no telemetry, no analytics and no network call at runtime.
New versions are announced on the releases page only.

## Using Prune

**Is my data uploaded anywhere?**

No. There is no server but the one on your own machine, and it only answers on `127.0.0.1`.

**Does it use AI?**

No. Every check is a deterministic rule or hash you can read in `lib/scanners/`. There is no
model, no API and no training data.

**What happens if I quarantine something I need?**

Open **Quarantine** in the sidebar and press **Restore** (or `python prune.py undo last`).
The file returns to its original folder and becomes active in the scan again. Nothing is
deleted.

**Why does the score change after I quarantine something?**

Because it is recomputed from the active items after every action. Quarantining clutter lowers
the score; restoring it raises the score back. See [SCORE.md](SCORE.md).

**Can I scan more than one folder?**

Yes — add as many as you like, or pass several to `python prune.py scan`. Folders that overlap
are merged so nothing is scanned twice, and the scan copy of Prune's own `state/` folder is
always skipped.

**Can I scan my whole drive?**

You can, but a full drive includes Windows folders and application data that are noisy and
slow. Prune is happiest pointed at Downloads, Desktop, Documents, Pictures, or folders you
have dumped installers and duplicates into.

**A scan is slow or stops early.**

Prune caps very large libraries (200,000 files walked and 4,000 photos analysed per scan).
Scan the folders that matter most, or use `--categories` to skip a check.

**Photos tab says "skipped".**

Pillow is not installed. With the source zip, run `Setup.cmd` and accept the optional packages,
or `pip install -r requirements-optional.txt`. `Prune.exe` already includes it.

**PDF files are listed but cannot be cleaned.**

pypdf is not installed. Same fix as above. `Prune.exe` already includes it.

**Does Prune work on macOS or Linux?**

Not as a first-class target. The Python core is portable and may run from source, but the
`.cmd` launchers, SmartScreen notes, screenshots and CI target Windows.

**How do I remove Prune completely?**

Restore any quarantine batches you still want (or copy the files out of
`state/quarantine/`), then delete the Prune folder (or `Prune.exe` plus its `state/` folder).
Nothing is installed elsewhere, and no registry keys, services or scheduled tasks are created.

## Limits

Prune is deliberately small. It does **not**:

- shred, delete or overwrite anything — emptying the quarantine is left to you in Explorer;
- edit Office files in place (Word comments and tracked changes are flagged, not removed);
- scan iCloud/Google Drive cloud-only placeholders, network shares or inside archives
  (`.zip`, `.7z`, `.rar`);
- read Outlook `.pst`/`.olm` mailboxes — export to `.mbox` / `.eml` first;
- detect every kind of duplicate (for example one song encoded at two bitrates) — duplicates
  are exact copies, and photos also get perceptual near-duplicate detection;
- guarantee that a cleaned copy is safe to publish: Prune strips the metadata it knows about
  and shows what it found, but you should still check a document before sharing it;
- run on macOS or Linux as a first-class target.
