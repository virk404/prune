# How the Digital Clutter Score works

The score runs from **0 to 100**; higher means more clutter. It is computed locally by
`lib/score.py` from the results of the checks you ran — nothing is random and nothing is tuned
by a model.

| Score | Verdict |
|---|---|
| 0–14 | Spotless |
| 15–34 | Tidy |
| 35–54 | Cluttered |
| 55–74 | Heavy clutter |
| 75–100 | Digital hoarder |

## Formula

Every assessed area has a cap. The score is the **weighted average of the checks you ran**:

```
available = sum of caps for the areas that were assessed
earned    = sum of points earned in each area (clamped to its cap)
score     = round(100 × earned / available)    # 0..100
```

A scan with only Files selected is therefore scored out of the Files points (55), and a scan
with only Inbox selected is scored out of 15. The score is a weighted average, not an absolute
measurement, so compare scans that ran the same checks.

| Area | Max points | Points earned | Reaches the cap when |
|---|---|---|---|
| Duplicate files | 35 | `35 × min(1, duplicate bytes / scanned bytes / 0.15)` | 15% of scanned bytes are exact copies |
| Large files | 10 | `10 × min(1, bytes in files ≥ 100 MB / scanned bytes / 0.40)` | 40% of scanned bytes are files over 100 MB |
| Old installers | 10 | `10 × min(1, installers ≥ 180 days old / 6)` | 6 old installers |
| Photo clutter | 20 | `20 × min(1, reclaimable photo bytes / photo bytes / 0.25)` | 25% of photo bytes are reclaimable |
| Leaky documents | 10 | `10 × min(1, risky files / 10)` | 10 files reveal personal or hidden details |
| Inbox news noise | 15 | `15 × min(1, newsletter or bulk messages / all messages / 0.60)` | 60% of messages are newsletters or bulk mail |

Notes on the inputs:

- **Duplicate bytes** are the extra copies only — the copy Prune suggests keeping is not
  counted as reclaimable.
- **Large bytes** are the files found by the large-file check (≥ 100 MB).
- **Reclaimable photo bytes** are extra copies from photo groups plus blurry photos.
- **Risky files** are leaky files whose metadata includes personal details (author, company,
  GPS, comments, tracked changes, hidden content) — see [FEATURES.md](FEATURES.md).
- **Newsletter/bulk messages** are messages with `List-Unsubscribe`, `List-Id` or a
  bulk/list/junk `Precedence` header.

The dashboard lists every point earned next to its plain-language reason, e.g.
`7 / 35 Duplicate files · 36.2 MB reclaimable in exact copies (11% of scanned data)`.

## The score is re-counted after every action

The saved scan is not frozen at scan time. After every quarantine, restore or cleaned copy,
`lib/recount.py` re-derives the totals from the items that are still **active**, and the score
is computed again:

- quarantined items stop counting, so the score drops;
- restored items count again, so the score climbs back;
- a cleaned copy does **not** hide the original — the original still leaks until you deal with
  it, so cleaning alone does not lower the leak score.

## Worked example (the synthetic demo PC)

`python tools/make_demo.py --force --scan` builds a made-up home folder with duplicate
archives, installers, synthetic photos, leaky documents and a mock mailbox. It starts at
**85/100 — Digital hoarder**, with **195 MB** reclaimable in 12 items.

After the demo story — cleaning one leaky document (`resume-2026.docx`) and quarantining six
items (duplicate copies, one extra photo, one old installer) — the same dashboard reads
**46/100 — Cluttered** with **132 MB** reclaimable, because the remaining active items no
longer include what was moved.

The demo GIF on the README takes a different path: it starts from a fresh demo scan, clicks
**Quarantine safe wins** (11 items, 195 MB → 157 MB) and watches the score go **85 → 36**,
then presses **Undo** and watches it return to **85**. Both stories come from the same
re-counting rule.

## Sharing your score

**Share result** renders a 1280×640 PNG in your browser (`drawShareCard` in
`app/static/scan-core.js`) containing only the score, verdict, totals and counts — no file
names, no paths, no thumbnails. The same image is committed as
`docs/screenshots/social-preview.png` and used as the repository's GitHub social preview.
