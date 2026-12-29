"""Synthetic fixture builders used by tests and the demo dataset tool."""

from __future__ import annotations

import io
import os
import random
import shutil
import time
import zipfile
from email.message import EmailMessage
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

# --------------------------------------------------------------------------- generic


def write_bytes(path: Path, data: bytes, *, mtime: float | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def write_text(path: Path, text: str, *, mtime: float | None = None) -> Path:
    return write_bytes(path, text.encode("utf-8"), mtime=mtime)


def set_mtime(path: Path, days_ago: float) -> None:
    ts = time.time() - days_ago * 86400
    os.utime(path, (ts, ts))


# --------------------------------------------------------------------------- files


def make_file_fixtures(root: Path, *, large_bytes: int = 2 * 1024 * 1024, installer_bytes: int = 300 * 1024) -> Path:
    downloads = root / "Downloads"
    desktop = root / "Desktop"
    downloads.mkdir(parents=True, exist_ok=True)
    desktop.mkdir(parents=True, exist_ok=True)

    # exact duplicates (3 copies across two folders)
    payload = (b"Prune fixture document - exact copy test. " * 400) + os.urandom(2048)
    write_bytes(downloads / "project-report.txt", payload, mtime=time.time() - 50000)
    write_bytes(downloads / "project-report (1).txt", payload, mtime=time.time() - 40000)
    write_bytes(desktop / "project-report-copy.txt", payload, mtime=time.time() - 30000)

    # same size + same head, different tail: must NOT be grouped
    write_bytes(downloads / "alpha.bin", b"A" * 70000 + b"one")
    write_bytes(downloads / "beta.bin", b"A" * 70000 + b"two")

    # old installer (and a fresh one that should be ignored)
    old_installer = write_bytes(downloads / "OldApp-Setup.exe", os.urandom(installer_bytes))
    set_mtime(old_installer, days_ago=400)
    fresh_installer = write_bytes(downloads / "FreshApp-Setup.exe", os.urandom(installer_bytes))
    set_mtime(fresh_installer, days_ago=10)

    # large file
    big = downloads / "old-video-project-backup.zip"
    with open(big, "wb") as handle:
        handle.truncate(large_bytes)
        handle.seek(0)
        handle.write(b"PK\x03\x04 large fixture")
    set_mtime(big, days_ago=200)

    # empty folders (nested chain is one item)
    (downloads / "Extracted" / "New folder").mkdir(parents=True, exist_ok=True)
    (downloads / "empty-single").mkdir(parents=True, exist_ok=True)
    # a folder with a file is not empty
    write_text(downloads / "not-empty" / "note.txt", "hello")

    # unique small files
    write_text(downloads / "todo.txt", "buy milk\n")
    write_text(desktop / "notes.txt", "meeting at 5\n")
    return root


# --------------------------------------------------------------------------- photos


def make_scene(seed: int = 1, size: tuple[int, int] = (1600, 1200)) -> Image.Image:
    """A synthetic 'photo': gradient sky, sun, hills, birds and fine texture."""
    rng = random.Random(seed)
    w, h = size
    top = (rng.randint(20, 80), rng.randint(40, 110), rng.randint(90, 160))
    bottom = (rng.randint(200, 255), rng.randint(120, 190), rng.randint(60, 120))
    grad = Image.new("RGB", (1, 256))
    for y in range(256):
        t = y / 255.0
        grad.putpixel((0, y), tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3)))
    im = grad.resize((w, h), Image.Resampling.BILINEAR)
    draw = ImageDraw.Draw(im)

    sun_x = int(w * rng.uniform(0.15, 0.75))
    sun_y = int(h * rng.uniform(0.12, 0.3))
    sun_r = int(w * 0.07)
    draw.ellipse([sun_x, sun_y, sun_x + sun_r * 2, sun_y + sun_r * 2], fill=(255, rng.randint(190, 235), rng.randint(110, 150)))

    for layer in range(3):
        pts = [(0, h)]
        base = h * (0.55 + 0.12 * layer)
        n = 14
        for i in range(n + 1):
            x = w * i / n
            y = base + rng.randint(-h // 16, h // 16)
            pts.append((x, y))
        pts.append((w, h))
        shade = 26 + layer * 22
        draw.polygon(pts, fill=(shade, shade + rng.randint(10, 30), shade + 24))

    # fine texture in the foreground gives the scene a realistic sharpness score
    for _ in range(4000):
        x = rng.randint(0, w - 1)
        y = rng.randint(int(h * 0.55), h - 1)
        col = (rng.randint(10, 110), rng.randint(20, 120), rng.randint(30, 110))
        draw.point((x, y), fill=col)
    for _ in range(260):
        x0 = rng.randint(0, w - 30)
        y0 = rng.randint(int(h * 0.6), h - 3)
        draw.line([(x0, y0), (x0 + rng.randint(6, 22), y0 + rng.randint(-2, 2))], fill=(rng.randint(40, 140),) * 3, width=1)
        draw.line([(x0, y0 + 1), (x0 + rng.randint(4, 16), y0 + 1)], fill=(rng.randint(15, 90),) * 3, width=1)

    # birds
    for _ in range(10):
        x = rng.randint(0, w - 50)
        y = rng.randint(0, int(h * 0.34))
        span = rng.randint(14, 30)
        draw.arc([x, y, x + span, y + span // 2], 200, 340, fill=(15, 15, 20), width=2)
        draw.arc([x + span, y, x + span * 2, y + span // 2], 200, 340, fill=(15, 15, 20), width=2)

    # sun reflection streaks + horizon detail
    for i in range(60):
        yy = int(h * 0.56) + i * 2
        half = rng.randint(10, 160)
        draw.line([(sun_x - half, yy), (sun_x + half, yy)], fill=(230, rng.randint(150, 200), rng.randint(80, 130)), width=1)
    return im


def save_jpeg(image: Image.Image, path: Path, *, quality: int = 92, exif=None, mtime: float | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    kwargs = {"quality": quality, "optimize": True}
    if exif is not None:
        kwargs["exif"] = exif
    image.save(path, "JPEG", **kwargs)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def make_photo_fixtures(root: Path) -> Path:
    pictures = root / "Pictures"
    pictures.mkdir(parents=True, exist_ok=True)
    now = time.time()

    # scene 1: original + resized/recompressed near-duplicate + exact copy
    scene1 = make_scene(11)
    original = save_jpeg(scene1, pictures / "IMG_2025_holiday_01.jpg", quality=94, mtime=now - 86400 * 30)
    resized = ImageOps.fit(scene1, (1280, 960), method=Image.Resampling.LANCZOS)
    save_jpeg(resized, pictures / "IMG_2025_holiday_01_small.jpg", quality=80, mtime=now - 86400 * 29)
    shutil.copyfile(original, pictures / "copy of IMG_2025_holiday_01.jpg")

    # scene 2: a singleton sharp photo
    scene2 = make_scene(22)
    save_jpeg(scene2, pictures / "IMG_2025_holiday_02.jpg", quality=93, mtime=now - 86400 * 28)

    # scene 3: blurry photo (flagged)
    scene3 = make_scene(33)
    blurry = scene3.filter(ImageFilter.GaussianBlur(9))
    save_jpeg(blurry, pictures / "IMG_2025_blurry_03.jpg", quality=90, mtime=now - 86400 * 27)

    # scene 4: another sharp singleton
    save_jpeg(make_scene(44), pictures / "IMG_2025_holiday_04.jpg", quality=93, mtime=now - 86400 * 26)
    return root


# --------------------------------------------------------------------------- leaky docs


def make_leaky_pdf(path: Path) -> Path:
    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, TextStringObject

    path.parent.mkdir(parents=True, exist_ok=True)
    writer = PdfWriter()
    page = writer.add_blank_page(width=420, height=300)
    comment = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Text"),
            NameObject("/Contents"): TextStringObject("Please check the salary before sending"),
            NameObject("/T"): TextStringObject("Reviewer"),
            NameObject("/Rect"): ArrayObject([FloatObject(20), FloatObject(20), FloatObject(44), FloatObject(44)]),
        }
    )
    ref = writer._add_object(comment)
    page[NameObject("/Annots")] = ArrayObject([ref])
    writer.add_metadata(
        {
            "/Author": "Aarav Sharma",
            "/Creator": "Microsoft Word",
            "/Producer": "Microsoft Word 2024",
            "/Title": "Offer Letter — Confidential",
            "/Subject": "Employment offer",
            "/Keywords": "salary, offer, confidential",
            "/CreationDate": "D:20260101120000+05'30'",
            "/ModDate": "D:20260102120000+05'30'",
        }
    )
    with open(path, "wb") as handle:
        writer.write(handle)
    return path


def _zip_write(path: Path, entries: dict[str, bytes | str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data.encode("utf-8") if isinstance(data, str) else data)
    return path


DOCX_CORE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:title>Resume 2026</dc:title>
  <dc:subject>Job application</dc:subject>
  <dc:creator>Aarav Sharma</dc:creator>
  <cp:keywords>resume, private</cp:keywords>
  <dc:description>Draft resume with notes</dc:description>
  <cp:lastModifiedBy>Aarav Sharma</cp:lastModifiedBy>
  <cp:revision>7</cp:revision>
  <dcterms:created xsi:type="dcterms:W3CDTF">2026-01-03T10:00:00Z</dcterms:created>
  <dcterms:modified xsi:type="dcterms:W3CDTF">2026-01-04T11:30:00Z</dcterms:modified>
</cp:coreProperties>
"""

DOCX_APP = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <Template>C:\\Users\\Aarav\\AppData\\Roaming\\Microsoft\\Templates\\Custom Resume.dotx</Template>
  <TotalTime>42</TotalTime>
  <Application>Microsoft Office Word</Application>
  <AppVersion>16.0000</AppVersion>
  <Company>Virk Digital Solutions</Company>
  <Manager>Harpreet Kaur</Manager>
  <HyperlinkBase>C:\\Users\\Aarav\\Projects\\Resume</HyperlinkBase>
</Properties>
"""

DOCX_DOCUMENT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>Resume — draft</w:t></w:r></w:p>
    <w:p><w:r><w:t xml:space="preserve">Old phone: </w:t></w:r><w:del w:id="1" w:author="Aarav Sharma" w:date="2026-01-04T11:00:00Z"><w:r><w:delText>+91-99999-00000</w:delText></w:r></w:del><w:ins w:id="2" w:author="Aarav Sharma" w:date="2026-01-04T11:05:00Z"><w:r><w:t>+91-98765-43210</w:t></w:r></w:ins></w:p>
    <w:p><w:commentRangeStart w:id="0"/><w:r><w:t>Salary expectation: negotiable</w:t></w:r><w:commentRangeEnd w:id="0"/><w:r><w:commentReference w:id="0"/></w:r></w:p>
  </w:body>
</w:document>
"""

DOCX_COMMENTS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:comment w:id="0" w:author="Harpreet Kaur" w:date="2026-01-04T11:10:00Z" w:initials="HK">
    <w:p><w:r><w:t>Ask for 18 LPA, not less.</w:t></w:r></w:p>
  </w:comment>
</w:comments>
"""


def make_leaky_docx(path: Path) -> Path:
    return _zip_write(
        path,
        {
            "[Content_Types].xml": """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
  <Override PartName="/word/_rels/document.xml.rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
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
            "word/document.xml": DOCX_DOCUMENT,
            "word/comments.xml": DOCX_COMMENTS,
            "docProps/core.xml": DOCX_CORE,
            "docProps/app.xml": DOCX_APP,
        },
    )


def make_leaky_xlsx(path: Path) -> Path:
    core = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:creator>Accounts Team</dc:creator>
  <cp:lastModifiedBy>Aarav Sharma</cp:lastModifiedBy>
  <dc:title>Salary sheet 2026</dc:title>
  <dcterms:created xsi:type="dcterms:W3CDTF">2026-02-01T09:00:00Z</dcterms:created>
</cp:coreProperties>"""
    app = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>Microsoft Excel</Application><Company>Virk Digital Solutions</Company></Properties>"""
    comments = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<comments xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><authors><author>Harpreet</author></authors><commentList><comment ref="B2" authorId="0"><text><t>Do not share outside the team</t></text></comment></commentList></comments>"""
    sheet = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Name</t></is></c></row></sheetData></worksheet>"""
    workbook = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Salaries" sheetId="1" r:id="rId1"/></sheets></workbook>"""
    return _zip_write(
        path,
        {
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
            "xl/workbook.xml": workbook,
            "xl/_rels/workbook.xml.rels": """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments1.xml"/>
</Relationships>""",
            "xl/worksheets/sheet1.xml": sheet,
            "xl/comments1.xml": comments,
            "docProps/core.xml": core,
            "docProps/app.xml": app,
        },
    )


def make_exif_jpeg(path: Path, *, with_gps: bool = True) -> Path:
    image = make_scene(77, (900, 640))
    exif = Image.Exif()
    exif[0x013B] = "Aarav Sharma"  # Artist
    exif[0x8298] = "© Aarav Sharma"  # Copyright
    exif[0x0110] = "TestCam X100"  # Model
    exif[0x010F] = "TestCam"  # Make
    exif[0x0131] = "PruneTest 1.0"  # Software
    exif[0x0132] = "2026:01:05 10:20:30"  # DateTime
    if with_gps:
        exif[0x8825] = {1: "N", 2: (12.0, 58.0, 0.0), 3: "E", 4: (77.0, 35.0, 0.0)}
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "JPEG", quality=90, exif=exif)
    return path


def make_leaky_png(path: Path) -> Path:
    from PIL import PngImagePlugin

    path.parent.mkdir(parents=True, exist_ok=True)
    image = make_scene(88, (640, 480))
    info = PngImagePlugin.PngInfo()
    info.add_text("Author", "Aarav Sharma")
    info.add_text("Software", "PruneTest")
    info.add_text("Comment", "Internal draft — do not share")
    image.save(path, "PNG", pnginfo=info)
    return path


def make_leaky_docs(root: Path) -> Path:
    docs = root / "Documents"
    make_leaky_pdf(docs / "offer-letter.pdf")
    make_leaky_docx(docs / "resume-2026.docx")
    make_leaky_xlsx(docs / "salary-sheet.xlsx")
    make_exif_jpeg(docs / "passport-photo.jpg")
    make_leaky_png(docs / "id-card-scan.png")
    # a clean file that should NOT be flagged
    clean_pptx = _zip_write(
        docs / "clean-deck.pptx",
        {
            "docProps/core.xml": """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator></dc:creator></cp:coreProperties>""",
            "docProps/app.xml": """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>Microsoft PowerPoint</Application></Properties>""",
            "ppt/presentation.xml": """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"/>""",
        },
    )
    _ = clean_pptx
    return root


# --------------------------------------------------------------------------- inbox


def _rfc2822(date_header: str) -> str:
    """Accept ISO timestamps and produce a proper RFC 2822 Date header."""
    if "T" not in date_header:
        return date_header
    from datetime import datetime
    from email.utils import format_datetime

    return format_datetime(datetime.fromisoformat(date_header))


def build_email(sender_name: str, sender_email: str, subject: str, date_header: str, *, unsub: str | None = None, body: str = "Hello") -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = f"{sender_name} <{sender_email}>" if sender_name else sender_email
    msg["To"] = "friend@example.com"
    msg["Subject"] = subject
    msg["Date"] = _rfc2822(date_header)
    msg["Message-ID"] = f"<{abs(hash((sender_email, subject, date_header)))}@example.com>"
    if unsub:
        msg["List-Unsubscribe"] = unsub
    msg.set_content(body)
    return msg


def make_inbox_fixtures(root: Path) -> Path:
    import mailbox

    mail_dir = root / "Mail"
    mail_dir.mkdir(parents=True, exist_ok=True)
    mbox_path = mail_dir / "Gmail-Takeout.mbox"
    box = mailbox.mbox(str(mbox_path))
    box.lock()
    try:
        newsletters = [
            ("TechDaily", "news@techdaily.example", "<https://techdaily.example/unsubscribe?u=abc>, <mailto:unsub@techdaily.example>", "2026-12-20T08:00:00+00:00", 12),
            ("DealDrop Offers", "offers@dealdrop.example", "<https://dealdrop.example/unsub/42>", "2026-12-22T18:30:00+00:00", 9),
            ("Course Weekly", "hello@courses.example", "<mailto:leave@courses.example?subject=unsubscribe>", "2026-12-18T12:00:00+00:00", 5),
            ("Job Alerts", "alerts@jobs.example", "<https://jobs.example/settings/email>", "2026-12-21T09:15:00+00:00", 4),
        ]
        for name, email, unsub, date_header, count in newsletters:
            for i in range(count):
                day = (i % 27) + 1
                month = (i % 12) + 1
                date = date_header.replace("2026-12-", f"2026-{month:02d}-").replace("T08:00", f"T{i % 24:02d}:00")
                msg = build_email(name, email, f"{name} update #{i + 1}", date, unsub=unsub)
                box.add(msg)
        # a personal thread
        for i in range(3):
            msg = build_email("Aman", "aman.friend@example.com", f"Trip plan {i + 1}", f"2026-11-0{i + 1}T10:00:00+00:00")
            box.add(msg)
        # an old sender (no newsletters, nothing for > 1 year)
        for i in range(4):
            msg = build_email("Old Gym", "hello@oldgym.example", f"Membership reminder {i + 1}", f"2024-03-0{i + 1}T09:00:00+00:00")
            box.add(msg)
    finally:
        box.flush()
        box.unlock()
        box.close()

    # an .eml file in a subfolder
    eml_dir = mail_dir / "single"
    eml_dir.mkdir(exist_ok=True)
    msg = build_email("Bank Statements", "statements@bank.example", "Your monthly statement", "2026-12-01T07:00:00+00:00", unsub="<https://bank.example/unsub>")
    (eml_dir / "statement.eml").write_bytes(msg.as_bytes())
    return root


# --------------------------------------------------------------------------- everything


def make_all_fixtures(root: Path, *, large_bytes: int = 2 * 1024 * 1024) -> Path:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    make_file_fixtures(root, large_bytes=large_bytes)
    make_photo_fixtures(root)
    make_leaky_docs(root)
    make_inbox_fixtures(root)
    return root
