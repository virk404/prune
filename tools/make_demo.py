#!/usr/bin/env python3
"""Build a realistic *synthetic* messy PC for demos, screenshots and manual testing.

    python tools/make_demo.py                 # -> %PUBLIC%\\PruneDemo
    python tools/make_demo.py --force --scan  # rebuild, then scan into demo/state

Nothing here touches real user folders. Every name, company, email and coordinate
is fictional. The demo folder is gitignored and never shipped in the repo.
"""

from __future__ import annotations

import argparse
import io
import os
import random
import shutil
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests import fixtures  # noqa: E402
from tests.fixtures import build_email, make_scene, save_jpeg, set_mtime, write_bytes, write_text  # noqa: E402

DEMO_NAME = "Aarav Sharma"
DEMO_FIRST = "Aarav"
DEMO_COMPANY = "Northwind Labs"
DEMO_MANAGER = "Priya Nair"
DEMO_CITY = "Bengaluru"
DEMO_EMAIL = "aarav.sharma@example.com"


def default_out() -> Path:
    public = os.environ.get("PUBLIC") or r"C:\Users\Public"
    return Path(public) / "PruneDemo"


def make_clean_pdf(path: Path, title_pages: int = 1) -> Path:
    from pypdf import PdfWriter

    path.parent.mkdir(parents=True, exist_ok=True)
    writer = PdfWriter()
    for _ in range(title_pages):
        writer.add_blank_page(width=420, height=595)
    with open(path, "wb") as handle:
        writer.write(handle)
    return path


def make_leaky_pdf(path: Path, *, title: str, subject: str, keywords: str, comment: str, author: str = DEMO_NAME) -> Path:
    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, TextStringObject

    path.parent.mkdir(parents=True, exist_ok=True)
    writer = PdfWriter()
    page = writer.add_blank_page(width=420, height=595)
    note = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Text"),
            NameObject("/Contents"): TextStringObject(comment),
            NameObject("/T"): TextStringObject(DEMO_MANAGER),
            NameObject("/Rect"): ArrayObject([FloatObject(24), FloatObject(24), FloatObject(48), FloatObject(48)]),
        }
    )
    ref = writer._add_object(note)
    page[NameObject("/Annots")] = ArrayObject([ref])
    writer.add_metadata(
        {
            "/Author": author,
            "/Creator": "Google Docs",
            "/Producer": "Skia/PDF m128",
            "/Title": title,
            "/Subject": subject,
            "/Keywords": keywords,
            "/CreationDate": "D:20261118103000+05'30'",
            "/ModDate": "D:20261120184500+05'30'",
        }
    )
    with open(path, "wb") as handle:
        writer.write(handle)
    return path


def make_leaky_docx(path: Path) -> Path:
    core = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:title>Resume 2026 — {DEMO_NAME}</dc:title>
  <dc:subject>Job application</dc:subject>
  <dc:creator>{DEMO_NAME}</dc:creator>
  <cp:keywords>resume, private, {DEMO_CITY}</cp:keywords>
  <dc:description>Draft resume with notes</dc:description>
  <cp:lastModifiedBy>{DEMO_NAME}</cp:lastModifiedBy>
  <cp:revision>7</cp:revision>
  <dcterms:created xsi:type="dcterms:W3CDTF">2026-11-02T10:00:00Z</dcterms:created>
  <dcterms:modified xsi:type="dcterms:W3CDTF">2026-11-04T11:30:00Z</dcterms:modified>
</cp:coreProperties>"""
    app = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <Template>C:\\Users\\{DEMO_FIRST}\\AppData\\Roaming\\Microsoft\\Templates\\Custom Resume.dotx</Template>
  <TotalTime>48</TotalTime>
  <Application>Microsoft Office Word</Application>
  <AppVersion>16.0000</AppVersion>
  <Company>{DEMO_COMPANY}</Company>
  <Manager>{DEMO_MANAGER}</Manager>
  <HyperlinkBase>C:\\Users\\{DEMO_FIRST}\\Projects\\Resume</HyperlinkBase>
</Properties>"""
    document = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>Resume — draft</w:t></w:r></w:p>
    <w:p><w:r><w:t xml:space="preserve">Old phone: </w:t></w:r><w:del w:id="1" w:author="Aarav Sharma" w:date="2026-11-04T11:00:00Z"><w:r><w:delText>+91-90000-11111</w:delText></w:r></w:del><w:ins w:id="2" w:author="Aarav Sharma" w:date="2026-11-04T11:05:00Z"><w:r><w:t>+91-90000-22222</w:t></w:r></w:ins></w:p>
    <w:p><w:commentRangeStart w:id="0"/><w:r><w:t>Expected CTC: 22 LPA</w:t></w:r><w:commentRangeEnd w:id="0"/><w:r><w:commentReference w:id="0"/></w:r></w:p>
  </w:body>
</w:document>"""
    comments = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:comment w:id="0" w:author="{DEMO_MANAGER}" w:date="2026-11-04T11:10:00Z" w:initials="PN">
    <w:p><w:r><w:t>Ask for 26 LPA, do not settle for less.</w:t></w:r></w:p>
  </w:comment>
</w:comments>"""
    entries = {
        "[Content_Types].xml": """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>""",
        "_rels/.rels": """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>""",
        "word/_rels/document.xml.rels": """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>
</Relationships>""",
        "word/document.xml": document,
        "word/comments.xml": comments,
        "docProps/core.xml": core,
        "docProps/app.xml": app,
    }
    return fixtures._zip_write(path, entries)


def make_leaky_xlsx(path: Path) -> Path:
    core = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:creator>Finance Team</dc:creator>
  <cp:lastModifiedBy>{DEMO_NAME}</cp:lastModifiedBy>
  <dc:title>Salary sheet 2026 — {DEMO_COMPANY}</dc:title>
  <dcterms:created xsi:type="dcterms:W3CDTF">2026-10-01T09:00:00Z</dcterms:created>
</cp:coreProperties>"""
    app = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>Microsoft Excel</Application><Company>{DEMO_COMPANY}</Company><Manager>{DEMO_MANAGER}</Manager></Properties>"""
    comments = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<comments xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><authors><author>Priya</author></authors><commentList><comment ref="B2" authorId="0"><text><t>Do not share outside the team</t></text></comment></commentList></comments>"""
    entries = {
        "[Content_Types].xml": """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/comments1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.comments+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>""",
        "_rels/.rels": """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>""",
        "xl/workbook.xml": """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Salaries" sheetId="1" r:id="rId1"/></sheets></workbook>""",
        "xl/_rels/workbook.xml.rels": """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments1.xml"/>
</Relationships>""",
        "xl/worksheets/sheet1.xml": """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Name</t></is></c></row></sheetData></worksheet>""",
        "xl/comments1.xml": comments,
        "docProps/core.xml": core,
        "docProps/app.xml": app,
    }
    return fixtures._zip_write(path, entries)


def make_leaky_jpeg(path: Path) -> Path:
    from PIL import Image

    image = make_scene(707, (900, 640))
    exif = Image.Exif()
    exif[0x013B] = DEMO_NAME
    exif[0x8298] = f"© {DEMO_NAME}"
    exif[0x0110] = "Pixel 8 Pro"
    exif[0x010F] = "Google"
    exif[0x0131] = "Android 16"
    exif[0x0132] = "2026:11:08 09:42:11"
    exif[0x8825] = {1: "N", 2: (12.0, 58.0, 17.0), 3: "E", 4: (77.0, 35.0, 40.0)}
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "JPEG", quality=90, exif=exif)
    return path


def make_leaky_png(path: Path) -> Path:
    from PIL import PngImagePlugin

    image = make_scene(808, (720, 480))
    info = PngImagePlugin.PngInfo()
    info.add_text("Author", DEMO_NAME)
    info.add_text("Software", "ScanFlow 2.1")
    info.add_text("Comment", "Identity document — do not share")
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "PNG", pnginfo=info)
    return path


def make_clean_office(path: Path, app_name: str = "Microsoft Office Word") -> Path:
    core = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator></dc:creator><cp:lastModifiedBy></cp:lastModifiedBy></cp:coreProperties>"""
    app = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>{app_name}</Application></Properties>"""
    return fixtures._zip_write(path, {"docProps/core.xml": core, "docProps/app.xml": app, "word/document.xml": "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'/>"})


def make_zip_payload(path: Path, size_bytes: int, seed: int = 1) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    with open(path, "wb") as handle:
        handle.write(b"PK\x03\x04")
        remaining = size_bytes - 4
        chunk = 1024 * 1024
        while remaining > 0:
            n = min(chunk, remaining)
            handle.write(rng.randbytes(n))
            remaining -= n
    return path


def grainy(scene, seed: int = 1, amount: float = 0.22, sigma: int = 42):
    """Add film-like sensor grain so the demo JPEGs have realistic file sizes."""
    from PIL import Image

    noise = Image.effect_noise(scene.size, sigma).convert("RGB")
    return Image.blend(scene, noise, amount)


def make_photos(pictures: Path, now: float) -> None:
    from PIL import Image, ImageFilter, ImageOps

    trip = pictures / "Trip 2026"
    trip.mkdir(parents=True, exist_ok=True)

    scene1 = grainy(make_scene(101), 101)
    original = save_jpeg(scene1, trip / "IMG_2041.jpg", quality=94, mtime=now - 86400 * 42)
    shutil.copyfile(original, trip / "IMG_2041 (1).jpg")
    set_mtime(trip / "IMG_2041 (1).jpg", 35)
    resized = ImageOps.fit(scene1, (1280, 960), method=Image.Resampling.LANCZOS)
    save_jpeg(resized, trip / "IMG_2041_small.jpg", quality=80, mtime=now - 86400 * 33)

    scene2 = grainy(make_scene(102), 102)
    save_jpeg(scene2, trip / "IMG_2042.jpg", quality=94, mtime=now - 86400 * 30)
    edit = ImageOps.fit(scene2, (1440, 1080), method=Image.Resampling.LANCZOS)
    save_jpeg(edit, trip / "IMG_2042_edit.jpg", quality=86, mtime=now - 86400 * 29)

    blurry = grainy(make_scene(103), 103).filter(ImageFilter.GaussianBlur(9))
    save_jpeg(blurry, trip / "IMG_2043_blurry.jpg", quality=90, mtime=now - 86400 * 28)

    for i, seed in enumerate(range(104, 111)):
        save_jpeg(grainy(make_scene(seed), seed), trip / f"IMG_{seed + 1940}.jpg", quality=92, mtime=now - 86400 * (27 - i))


def make_mail(mail_dir: Path) -> Path:
    import mailbox

    mail_dir.mkdir(parents=True, exist_ok=True)
    mbox_path = mail_dir / "Gmail-Takeout.mbox"
    if mbox_path.exists():
        mbox_path.unlink()
    box = mailbox.mbox(str(mbox_path))
    box.lock()
    try:
        newsletters = [
            ("TechDaily Digest", "digest@techdaily.example", "<https://techdaily.example/unsubscribe?u=aarav&t=9f2c>, <mailto:unsub@techdaily.example>", 11, 2),
            ("DealDrop Offers", "offers@dealdrop.example", "<https://dealdrop.example/unsub/7d1a>", 9, 3),
            ("Course Weekly", "hello@courses.example", "<mailto:leave@courses.example?subject=unsubscribe>", 6, 5),
            ("Job Alerts", "alerts@jobs.example", "<https://jobs.example/settings/email>", 5, 4),
            ("Wanderly Travel Deals", "deals@wanderly.example", "<https://wanderly.example/unsubscribe?token=ab12>", 4, 7),
            ("Bank Statements", "statements@bank.example", "<https://bank.example/email/preferences>", 2, 26),
        ]
        base = datetime(2026, 12, 22, 9, 15, tzinfo=timezone.utc)
        for name, email, unsub, count, step in newsletters:
            for i in range(count):
                dt = base - timedelta(days=i * step + (i % 3))
                msg = build_email(name, email, f"{name}: update #{i + 1}", dt.isoformat(), unsub=unsub)
                box.add(msg)
        for i, (sender, email, subject) in enumerate(
            [
                ("Aman Verma", "aman.verma@example.com", "Weekend trip plan"),
                ("Aman Verma", "aman.verma@example.com", "Re: Weekend trip plan"),
                ("Priya Nair", "priya.nair@example.com", "Portfolio review notes"),
                ("Aman Verma", "aman.verma@example.com", "Photos from Saturday"),
                ("Priya Nair", "priya.nair@example.com", "Re: Portfolio review notes"),
                ("Aman Verma", "aman.verma@example.com", "Re: Photos from Saturday"),
            ]
        ):
            dt = datetime(2026, 11, 28, 18, 5, tzinfo=timezone.utc) - timedelta(days=i * 3, hours=i)
            box.add(build_email(sender, email, subject, dt.isoformat(), body="See you soon!"))
        for i in range(4):
            dt = datetime(2024, 3, 4, 8, 0, tzinfo=timezone.utc) + timedelta(days=i * 9)
            box.add(build_email("Old Gym", "hello@oldgym.example", f"Membership renewal reminder {i + 1}", dt.isoformat()))
        for i in range(3):
            dt = datetime(2024, 7, 12, 17, 30, tzinfo=timezone.utc) + timedelta(days=i * 14)
            box.add(build_email("Book Club", "club@readingcircle.example", f"July pick: book #{i + 1}", dt.isoformat()))
    finally:
        box.flush()
        box.unlock()
        box.close()
    return mbox_path


def build_dataset(root: Path) -> dict:
    now = time.time()
    downloads = root / "Downloads"
    desktop = root / "Desktop"
    documents = root / "Documents"
    pictures = root / "Pictures"
    for d in (downloads, desktop, documents, pictures):
        d.mkdir(parents=True, exist_ok=True)

    # ---- exact duplicate group 1: a big zip in three places --------------------
    payload = make_zip_payload(downloads / "Design assets pack.zip", 16 * 1024 * 1024, seed=11)
    set_mtime(payload, 310)
    second = desktop / "Design assets pack (1).zip"
    shutil.copyfile(payload, second)
    set_mtime(second, 240)
    (documents / "Archive").mkdir(parents=True, exist_ok=True)
    third = documents / "Archive" / "Design assets pack copy.zip"
    shutil.copyfile(payload, third)
    set_mtime(third, 180)

    # ---- exact duplicate group 2: a song ---------------------------------------
    song = make_zip_payload(downloads / "roadtrip-playlist.mp3", 5 * 1024 * 1024, seed=22)
    set_mtime(song, 420)
    song2 = desktop / "roadtrip-playlist (1).mp3"
    shutil.copyfile(song, song2)
    set_mtime(song2, 390)

    # ---- exact duplicate group 3: a clean receipt PDF --------------------------
    receipt = make_clean_pdf(downloads / "college-fees-receipt.pdf")
    set_mtime(receipt, 70)
    receipt2 = desktop / "college-fees-receipt (1).pdf"
    shutil.copyfile(receipt, receipt2)
    set_mtime(receipt2, 64)

    # ---- large file (not duplicated) -------------------------------------------
    large = make_zip_payload(downloads / "old-phone-backup.zip", 112 * 1024 * 1024, seed=33)
    set_mtime(large, 260)

    # ---- old installers + one fresh one ----------------------------------------
    for name, size, days in [
        ("NodeJS-Setup-x64.exe", 26 * 1024 * 1024, 430),
        ("OldPrinter-Driver-Setup.exe", 11 * 1024 * 1024, 620),
        ("WhatsApp-Setup.exe", 8 * 1024 * 1024, 255),
        ("FreshApp-Setup.exe", 5 * 1024 * 1024, 9),
    ]:
        installer = make_zip_payload(downloads / name, size, seed=len(name))
        set_mtime(installer, days)

    # ---- empty folders ----------------------------------------------------------
    (downloads / "Extracted" / "New folder").mkdir(parents=True, exist_ok=True)
    (downloads / "empty").mkdir(parents=True, exist_ok=True)
    (desktop / "Old stuff" / "temp").mkdir(parents=True, exist_ok=True)
    (documents / "Scans").mkdir(parents=True, exist_ok=True)

    # ---- ordinary files ---------------------------------------------------------
    write_text(downloads / "todo.txt", "- renew domain\n- call Aman about the trip\n- back up laptop\n")
    write_text(downloads / "readme-first.txt", "Everything in this folder is synthetic demo data.\n")
    make_clean_office(documents / "meeting-notes.docx")
    make_clean_office(documents / "clean-deck.pptx", app_name="Microsoft PowerPoint")

    # ---- photos -----------------------------------------------------------------
    make_photos(pictures, now)

    # ---- leaky documents --------------------------------------------------------
    make_leaky_pdf(
        documents / "offer-letter.pdf",
        title="Offer Letter — Confidential",
        subject="Employment offer",
        keywords="salary, offer, confidential",
        comment="Please confirm the revised CTC before sending this out.",
    )
    make_leaky_pdf(
        documents / "rent-agreement.pdf",
        title="Rent Agreement — Indiranagar",
        subject="Tenancy contract",
        keywords="rent, deposit, address",
        comment="Landlord asked to remove the pet clause — check with Priya.",
    )
    make_leaky_docx(documents / "resume-2026.docx")
    make_leaky_xlsx(documents / "salary-sheet-2026.xlsx")
    make_leaky_jpeg(documents / "passport-photo.jpg")
    make_leaky_png(documents / "id-card-scan.png")

    # ---- mailbox export ---------------------------------------------------------
    mbox_path = make_mail(root / "Mail")

    total_bytes = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    return {"root": root, "mbox": mbox_path, "bytes": total_bytes}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Generate Prune's synthetic demo PC.")
    parser.add_argument("--out", default=str(default_out()), help="output folder (default: %%PUBLIC%%\\PruneDemo)")
    parser.add_argument("--force", action="store_true", help="replace the output folder if it already exists")
    parser.add_argument("--scan", action="store_true", help="also run a scan into <repo>/demo/state")
    args = parser.parse_args(argv)

    out = Path(args.out).expanduser().resolve()
    if out.exists():
        if not args.force:
            print(f"{out} already exists. Use --force to rebuild it.", file=sys.stderr)
            return 2
        # safety: only delete a folder that looks like ours or is empty
        if any(out.iterdir()) and not (out / "Downloads").is_dir() and not (out / "PruneDemo.marker").exists():
            print(f"Refusing to delete {out}: it does not look like a Prune demo folder.", file=sys.stderr)
            return 2
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    info = build_dataset(out)
    write_text(out / "PruneDemo.marker", "Synthetic demo data for Prune. Safe to delete.\n")
    print(f"Demo PC created: {out}")
    print(f"  files: {sum(1 for p in out.rglob('*') if p.is_file())}  ·  size: {info['bytes'] / (1024 * 1024):.1f} MB")
    print(f"  mailbox: {info['mbox']}")
    if args.scan:
        os.environ["PRUNE_STATE_DIR"] = str(ROOT / "demo" / "state")
        from lib.scanners import run_scan, describe_scan

        scan = run_scan([str(out / d) for d in ("Downloads", "Desktop", "Documents", "Pictures")], None, str(info["mbox"]), save=True)
        print()
        print(f"Scan saved to demo/state: {scan['id']}")
        print(describe_scan(scan))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
