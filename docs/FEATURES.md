# What each check does

Every finding carries a plain-language reason. Nothing is quarantined or pre-selected unless
Prune is confident; fuzzy calls (near-duplicate photos, blurry photos, cleaned documents) are
shown as suggestions or information only.

| Check | What it looks for | Good to know |
|---|---|---|
| **Files** | Exact duplicates, files ≥ 100 MB, installers older than 180 days, empty folders | Duplicates are confirmed by size → 64 KB head hash → SHA-256; the oldest copy is suggested to keep |
| **Photos** | Exact copies, near-duplicates, blurry shots | dHash + BK-tree clustering. Keeps the sharpest, highest-resolution copy; look-alikes are only pre-ticked when they are nearly identical |
| **Leaky files** | PDF, Office (`.docx/.xlsx/.pptx` + macro variants), JPEG and PNG metadata | Author, company, software, edit history, GPS, XMP, PDF attachments and annotations, PNG text chunks, Office comments and tracked changes |
| **Inbox** | Top senders, newsletter lists, bulk mail, senders you have not heard from in a year | Read-only: reads `.mbox` / `.eml` exports. Never signs in, sends, deletes or unsubscribes |

All four checks share one read-only walker (`lib/walk.py`). It skips Prune's `state/` folder,
`.git`, `node_modules`, virtualenvs, caches, `$RECYCLE.BIN` and similar system folders; it
does not follow shortcuts, symlinks or junctions, and stops at 200,000 files with a visible
note.

## Files

![Files tab — duplicate groups with keep/extras choice](screenshots/files.png)

- **Exact duplicates** are grouped by size first, then by a 64 KB head hash, then by full
  SHA-256. No hash shortcut can produce a false "duplicate". The oldest copy is suggested as
  the keeper; you can swap the keeper or tick extras by hand.
- **Large files** are single files of 100 MB or more.
- **Old installers** are `.exe`, `.msi`, `.msix` or `.msp` files at least 180 days old.
- **Empty folders** are folders with no files anywhere below them; only the top-most one is
  listed, so a nested empty tree is one item.
- Reclaimable bytes count only the extra copies, never the keeper.

## Photos

![Photos tab — photo groups with thumbnails and the kept shot marked](screenshots/photos.png)

Photos need Pillow. Without it the Photos tab says it was skipped and the score leaves photo
clutter out.

- **Exact copies** are found like any other duplicate.
- **Near-duplicates** use a 64-bit difference hash (dHash) clustered with a BK-tree, so
  look-alike shots (resizes, re-saves, slightly different crops) are grouped even when their
  bytes differ.
- **Keeper choice:** sharpness first (shots within 8% of the top sharpness count as tied),
  then resolution, then file size, then age. Thumbnails are generated locally and cached in
  `state/thumbs/`.
- **Blurry photos** are measured with Laplacian variance and listed separately. They are
  never pre-selected.
- Near-duplicates are only pre-ticked when their visual distance is ≤ 2 of 64 bits; looser
  look-alikes stay informational.
- At most 4,000 photos are analysed per scan; the note in the scan says when the cap was hit.

## Leaky files

![Leaky files tab — findings and one cleaned copy](screenshots/leaks.png)

| Format | What Prune reads | What a cleaned copy removes |
|---|---|---|
| PDF | Info dictionary, XMP, annotations, attachments (needs `pypdf` for the full check) | Document properties, XMP, comment annotations and attachments. Links stay; form fields may not carry over |
| Office `.docx/.xlsx/.pptx` (+ `.docm/.xlsm/.pptm`) | Core and extended properties, comments, tracked changes | Document properties (author, company, template, dates). Comments and tracked changes **stay** — remove them in Office |
| JPEG | EXIF (including GPS), XMP, IPTC, comments | EXIF, GPS, XMP, IPTC and comment segments, without recompressing the pixels |
| PNG | Text chunks, EXIF and timestamp chunks | Text, EXIF and timestamp chunks; the picture itself is unchanged |

- **Clean** writes a stripped copy to `state/cleaned/` as `<name>-cleaned.<ext>` and leaves the
  original untouched.
- Word comments and tracked changes are **flagged, not removed** — open the document in
  Office if you want to accept/delete them.
- A cleaned copy does not hide the original: the original still counts until you deal with it.

## Inbox

![Inbox tab — sender stats, newsletter lists and unsubscribe links](screenshots/inbox.png)

- Point the check at a Gmail Takeout `.mbox`, a single `.eml`, or a folder of `.eml` files.
- Prune reads sender, date, subject and list headers only; it never parses bodies for content
  and never connects to a mail server.
- **Newsletter and bulk mail** is detected from `List-Unsubscribe`, `List-Id` and
  `Precedence` headers. Unsubscribe links are shown so **you** can open them in your own
  browser; Prune never clicks them, sends anything or unsubscribes you.
- **Quiet senders** are addresses you have not heard from in a year.
- Up to 150,000 messages are read per scan; the scan notes when the cap was hit.

## Quarantine and undo

![Quarantine view — a batch of moved items with restore buttons](screenshots/quarantine.png)

- **Quarantine** moves the items you pick into `state/quarantine/<batch-id>/` and writes a
  `manifest.json` with the original location of every file and folder.
- **Quarantine safe wins** on the overview selects only the high-confidence items. The
  confirmation dialog lists every item and its size before anything moves.
- **Restore** puts files back (re-creating empty folders if needed) and makes them active in
  the scan again, so you can change your mind twice: per item or for the whole batch, from
  the web app or with `python prune.py undo last`.
- Nothing is ever deleted by Prune. When you are sure, delete the batch folder yourself in
  Explorer.

## Share card

<img src="screenshots/share-card.png" alt="Prune share card — 1280x640 PNG with score, verdict and totals" width="720">

**Share result** renders a 1280×640 PNG in your browser with only the score, verdict, totals
and counts — no file names, no paths, no preview — so it is safe to post. The same 1280×640
image is committed as `docs/screenshots/social-preview.png` and used as GitHub's social
preview for the repository.

## Reports

The dashboard's **Report** button (or `python prune.py report latest --out report.md`) writes a
Markdown report of the scan: score breakdown, reclaimable totals and the findings per
category. `--format json` gives the raw scan JSON for scripts.

## Limits

- No shredding, deleting or overwriting — quarantine is a move with a receipt.
- No cloud-only placeholder files, network shares or archive contents (`.zip`, `.7z`, `.rar`).
- No Outlook `.pst`/`.olm` — export to `.mbox` / `.eml` first.
- Office comments and tracked changes are flagged, not removed.
- Cleaning strips known metadata from a copy; it cannot promise a document is anonymous.
  Review before sharing.
