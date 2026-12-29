# Command line

The web app and the CLI are the same program. Run it from the Prune folder:

```bat
python prune.py ...
```

`Prune.exe` accepts exactly the same commands (for example `Prune.exe scan C:\Users\you\Downloads`).
With `Prune.exe`, `state/` lives next to the exe unless you set `PRUNE_STATE_DIR`.

## Everyday commands

```text
python prune.py                              open the local web app (http://127.0.0.1:8765)
python prune.py serve --port 8800 --no-browser   start the web app explicitly, no browser tab
python prune.py --port 8800 --no-browser     same, as top-level flags
python prune.py --version                    print "Prune 0.1.0"
```

If port 8765 is busy, the web app picks the next free port and prints the URL.

## Scanning

```text
python prune.py scan <folder> ...            scan folders and save the result
python prune.py scan <folder> --categories files,photos
python prune.py scan --inbox "C:\path\mail.mbox" --categories inbox
python prune.py scan <folder> --no-save      one-off look, nothing written to state/
python prune.py scan <folder> --json         print the full scan as JSON
```

- `paths` may be any number of folders; overlapping folders are merged so nothing is scanned
  twice.
- `--categories` is a comma list of `files`, `photos`, `leaks`, `inbox` (default `all`).
- `--inbox` accepts an `.mbox` file, a single `.eml` file or a folder of `.eml` files. It is
  read-only; Prune never logs in, sends, deletes or unsubscribes.
- Without `--no-save` the scan is saved to `state/scans/<id>.json` and the command prints
  the scan id plus hints for the next step.

## Reviewing scans

```text
python prune.py scans                        list saved scans (id, date, score, reclaimable, folders)
python prune.py report latest                print a Markdown report
python prune.py report latest --out report.md
python prune.py report latest --format json  print the raw scan JSON
python prune.py report <scan-id> --format json --out scan.json
```

## Quarantine and undo

```text
python prune.py clean --safe                 dry run: show which high-confidence items would move
python prune.py clean --safe --yes           move them into quarantine
python prune.py clean --ids id1,id2 --yes    pick specific items from the latest scan
python prune.py clean --scan <scan-id> --safe --yes
python prune.py quarantine                   list quarantine batches and what is still inside
python prune.py undo last                    restore the newest batch
python prune.py undo <quarantine-id>         restore a specific batch
```

- `clean` never moves anything without `--yes`. A dry run prints every selected item and exits.
- Files are **moved** to `state/quarantine/<batch-id>/`, never deleted; a `manifest.json`
  records every original path.
- `undo` puts the files back (re-creating empty folders if needed) and makes them active in
  the scan again.

## Cleaning leaky copies

```text
python prune.py scrub letter.pdf photo.jpg   save cleaned copies of leaky files
```

`scrub` writes stripped copies to `state/cleaned/` as `<name>-cleaned.<ext>` and leaves the
original untouched. PDF, Office (`.docx/.xlsx/.pptx` and macro variants), JPEG and PNG are
supported where the corresponding optional package is installed for PDFs (`pypdf`).

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success (including a `clean` dry run) |
| 1 | A scan or action failed (bad folder, write error, missing file for `scrub`) |
| 2 | Bad usage (unknown category, missing `--safe`/`--ids`, unknown scan) |
| 130 | Interrupted with Ctrl+C |
