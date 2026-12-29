"""Leaky files scanner: what a PDF / Office file / photo reveals before you share it.

Read-only inspection. ``clean_file`` writes a *cleaned copy* — originals are never touched.
"""

from __future__ import annotations

import os
import re
import struct
import zipfile
import zlib
import xml.etree.ElementTree as ET
from pathlib import Path

from ..store import make_item_id

try:  # optional dependency — needed for PDF clean and EXIF values
    from PIL import Image

    HAVE_PIL = True
except Exception:  # pragma: no cover
    HAVE_PIL = False

try:  # optional dependency — needed for reliable PDF inspection + cleaning
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import ArrayObject, NameObject

    HAVE_PYPDF = True
except Exception:  # pragma: no cover
    HAVE_PYPDF = False

OOXML_EXTS = {".docx", ".xlsx", ".pptx", ".docm", ".xlsm", ".pptm"}
PDF_EXTS = {".pdf"}
JPEG_EXTS = {".jpg", ".jpeg"}
PNG_EXTS = {".png"}
LEAK_EXTS = OOXML_EXTS | PDF_EXTS | JPEG_EXTS | PNG_EXTS
MAX_LEAK_ITEMS = 300

SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3}

CLEAN_NOTES = {
    "pdf": "Cleaned copy removes document properties, XMP metadata, comment annotations and attachments. Links stay; form fields may not carry over.",
    "office": "Cleaned copy strips document properties (author, company, template, dates). Comments and tracked changes stay — remove them in Office.",
    "jpeg": "Cleaned copy strips EXIF, GPS, XMP, IPTC and JPEG comments without recompressing the pixels.",
    "png": "Cleaned copy drops text, EXIF and timestamp chunks. The picture itself is unchanged.",
}


def _finding(field: str, label: str, value: str, severity: str) -> dict:
    return {"field": field, "label": label, "value": str(value), "severity": severity}


def _hidden(label: str, detail: str, auto_removed: bool = False) -> dict:
    return {"label": label, "detail": detail, "auto_removed": auto_removed}


def _dedupe(findings: list[dict]) -> list[dict]:
    seen = set()
    out = []
    for f in findings:
        key = (f["field"], f["value"])
        if key in seen:
            continue
        seen.add(key)
        out.append(f)
    return out


# =========================================================================== PDF


_PDF_INFO = [
    ("/Author", "Author", "high"),
    ("/Creator", "Creator app", "medium"),
    ("/Producer", "Producer", "low"),
    ("/Title", "Document title", "medium"),
    ("/Subject", "Subject", "medium"),
    ("/Keywords", "Keywords", "low"),
    ("/CreationDate", "Created", "low"),
    ("/ModDate", "Modified", "low"),
]

_PDF_XMP = [
    ("dc_creator", "dc:creator", "XMP author", "high"),
    ("xmp_creator_tool", "xmp:CreatorTool", "XMP creator tool", "medium"),
    ("pdf_producer", "pdf:Producer", "XMP producer", "low"),
    ("dc_title", "dc:title", "XMP title", "medium"),
    ("dc_description", "dc:description", "XMP description", "medium"),
    ("dc_subject", "dc:subject", "XMP subject", "low"),
    ("pdf_keywords", "pdf:keywords", "XMP keywords", "low"),
    ("xmp_create_date", "xmp:CreateDate", "XMP created", "low"),
    ("xmp_modify_date", "xmp:ModifyDate", "XMP modified", "low"),
    ("xmp_metadata_date", "xmp:MetadataDate", "XMP metadata date", "low"),
    ("xmpmm_document_id", "xmpMM:DocumentID", "XMP document id", "low"),
    ("xmpmm_instance_id", "xmpMM:InstanceID", "XMP instance id", "low"),
]

_PDF_COMMENT_SUBTYPES = {
    "/Text",
    "/FreeText",
    "/Highlight",
    "/StrikeOut",
    "/Underline",
    "/Squiggly",
    "/Stamp",
    "/Popup",
    "/Caret",
    "/FileAttachment",
    "/Sound",
    "/Redact",
}


def _decode_pdf_string(raw: bytes) -> str:
    raw = raw.strip()
    if raw.startswith(b"<") and raw.endswith(b">"):
        hex_chars = re.sub(rb"\s+", b"", raw[1:-1])
        try:
            data = bytes.fromhex(hex_chars.decode("ascii"))
        except ValueError:
            return ""
    elif raw.startswith(b"(") and raw.endswith(b")"):
        body = raw[1:-1]
        out = bytearray()
        i = 0
        while i < len(body):
            ch = body[i]
            if ch == 0x5C and i + 1 < len(body):  # backslash
                nxt = body[i + 1]
                mapping = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}
                if nxt in mapping:
                    out.append(mapping[nxt])
                    i += 2
                    continue
                if 0x30 <= nxt <= 0x37:
                    digits = body[i + 1 : i + 4]
                    octal = bytes(d for d in digits if 0x30 <= d <= 0x37)
                    out.append(int(octal, 8) & 0xFF)
                    i += 1 + len(octal)
                    continue
                if nxt in (10, 13):
                    i += 2
                    if nxt == 13 and i < len(body) and body[i] == 10:
                        i += 1
                    continue
                out.append(nxt)
                i += 2
                continue
            out.append(ch)
            i += 1
        data = bytes(out)
    else:
        return ""
    if data.startswith(b"\xfe\xff"):
        return data[2:].decode("utf-16-be", "replace").replace("\x00", "").strip()
    try:
        return data.decode("utf-8").strip()
    except UnicodeDecodeError:
        return data.decode("latin-1", "replace").strip()


def _pdf_inspect_fallback(path: str) -> tuple[list[dict], list[dict]]:
    data = Path(path).read_bytes()
    findings: list[dict] = []
    for match in re.finditer(
        rb"/(Author|Creator|Producer|Title|Subject|Keywords|CreationDate|ModDate)\s*(\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]+>)",
        data,
    ):
        key = "/" + match.group(1).decode("ascii")
        value = _decode_pdf_string(match.group(2))
        if not value:
            continue
        label, severity = next(((lab, sev) for k, lab, sev in _PDF_INFO if k == key), (key, "low"))
        findings.append(_finding("pdf" + key, label, value, severity))
    for match in re.finditer(rb"<dc:creator>\s*(?:<rdf:Seq>\s*)?<rdf:li[^>]*>([^<]+)</rdf:li>", data):
        value = match.group(1).decode("utf-8", "replace").strip()
        if value:
            findings.append(_finding("xmp:dc_creator", "XMP author", value, "high"))
    findings = _dedupe(findings)
    hidden: list[dict] = []
    if b"/EmbeddedFile" in data or b"/FileAttachment" in data:
        hidden.append(_hidden("Embedded content detected", "This PDF may carry attachments. Install pypdf to see and remove them in a cleaned copy."))
    return findings, hidden


def _pdf_inspect(path: str) -> tuple[list[dict], list[dict], dict]:
    meta = {
        "format": "PDF",
        "cleanable": HAVE_PYPDF,
        "clean_note": CLEAN_NOTES["pdf"] if HAVE_PYPDF else "Install pypdf to save cleaned PDF copies: pip install -r requirements-optional.txt",
    }
    if not HAVE_PYPDF:
        findings, hidden = _pdf_inspect_fallback(path)
        return findings, hidden, meta

    reader = PdfReader(path)
    findings: list[dict] = []
    info = reader.metadata or {}
    for key, label, severity in _PDF_INFO:
        value = info.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            findings.append(_finding("pdf" + key, label, text, severity))

    try:
        xmp = reader.xmp_metadata
    except Exception:
        xmp = None
    if xmp is not None:
        known_values = {f["value"] for f in findings}
        for attr, xml_name, label, severity in _PDF_XMP:
            try:
                value = getattr(xmp, attr, None)
            except Exception:
                value = None
            if isinstance(value, (list, tuple)):
                value = ", ".join(str(v) for v in value if v)
            if not value:
                continue
            text = str(value).strip()
            if not text:
                continue
            if text in known_values and xml_name in ("dc:creator", "xmp:CreatorTool", "pdf:Producer", "dc:title", "pdf:keywords"):
                continue
            findings.append(_finding("xmp:" + attr, label, text, severity))
            known_values.add(text)

    hidden: list[dict] = []
    comment_subtypes = _PDF_COMMENT_SUBTYPES
    comments = 0
    annots_total = 0
    for page in reader.pages:
        try:
            annots = page.get("/Annots")
        except Exception:
            annots = None
        if not annots:
            continue
        try:
            raw = annots.get_object() if hasattr(annots, "get_object") else annots
            entries = list(raw)
        except Exception:
            continue
        for entry in entries:
            try:
                obj = entry.get_object()
                annots_total += 1
                if str(obj.get("/Subtype", "")) in comment_subtypes:
                    comments += 1
            except Exception:
                continue
    if comments:
        hidden.append(
            _hidden(
                f"{comments} comment/annotation(s)",
                "Sticky notes, highlights and markup can reveal reviewers. The cleaned copy removes comment annotations (links are kept).",
                auto_removed=True,
            )
        )
    if annots_total - comments > 0:
        hidden.append(
            _hidden(
                f"{annots_total - comments} link(s) / form field(s)",
                "Interactive elements stay in the cleaned copy.",
                auto_removed=False,
            )
        )
    try:
        names = [str(name) for name in reader.attachments.keys()]
    except Exception:
        names = []
    if names:
        shown = ", ".join(names[:8]) + ("…" if len(names) > 8 else "")
        hidden.append(
            _hidden(
                f"{len(names)} embedded attachment(s)",
                f"Attached files: {shown}. Document-level attachments are dropped from the cleaned copy.",
                auto_removed=True,
            )
        )
    return _dedupe(findings), hidden, meta


# =========================================================================== JPEG


_JPEG_SKIP_MARKERS = {0xE1, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9, 0xEA, 0xEB, 0xEC, 0xED, 0xFE}

_EXIF_MAP = {
    "Artist": ("Artist", "high"),
    "Copyright": ("Copyright", "high"),
    "ImageDescription": ("Image description", "medium"),
    "Software": ("Software", "low"),
    "Make": ("Camera make", "low"),
    "Model": ("Camera model", "low"),
    "HostComputer": ("Computer name", "high"),
    "DocumentName": ("Document name", "medium"),
    "OwnerName": ("Owner name", "high"),
    "CameraOwnerName": ("Camera owner", "high"),
    "BodySerialNumber": ("Camera serial number", "high"),
    "LensSerialNumber": ("Lens serial number", "high"),
    "LensModel": ("Lens model", "low"),
    "SerialNumber": ("Serial number", "high"),
    "DateTime": ("File modified", "low"),
    "DateTimeOriginal": ("Taken", "low"),
    "DateTimeDigitized": ("Digitized", "low"),
    "XPAuthor": ("Author (XP)", "high"),
    "XPComment": ("Comment (XP)", "medium"),
    "XPCompany": ("Company (XP)", "high"),
    "XPTitle": ("Title (XP)", "medium"),
    "UserComment": ("User comment", "medium"),
}

_EXIF_SKIP = {"ExifOffset", "GPSInfo", "InteropOffset", "Orientation", "ExifVersion", "ComponentsConfiguration",
              "FlashPixVersion", "ColorSpace", "PixelXDimension", "PixelYDimension", "SceneCaptureType",
              "ExposureTime", "FNumber", "ISOSpeedRatings", "FocalLength", "ExifImageWidth", "ExifImageHeight",
              "WhiteBalance", "MeteringMode", "Flash", "ExposureProgram", "ShutterSpeedValue", "ApertureValue",
              "BrightnessValue", "ExposureBiasValue", "MaxApertureValue", "SubjectDistance", "LightSource",
              "MakerNote", "UserComment"}


def _jpeg_parse(data: bytes) -> tuple[list[tuple[int, bytes]], bytes]:
    if len(data) < 4 or data[0:2] != b"\xff\xd8":
        raise ValueError("Not a JPEG file")
    segments: list[tuple[int, bytes]] = []
    i = 2
    while i < len(data):
        start = i
        if data[i] != 0xFF:
            raise ValueError("Corrupt JPEG marker")
        while i < len(data) and data[i] == 0xFF:
            i += 1
        if i >= len(data):
            raise ValueError("Truncated JPEG")
        marker = data[i]
        i += 1
        if marker == 0xDA:  # start of scan — everything after belongs to the image
            return segments, data[start:]
        if marker == 0xD9:
            segments.append((marker, data[start:i]))
            return segments, b""
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            segments.append((marker, data[start:i]))
            continue
        if i + 2 > len(data):
            raise ValueError("Truncated JPEG segment")
        length = int.from_bytes(data[i : i + 2], "big")
        end = i + length
        if length < 2 or end > len(data):
            raise ValueError("Bad JPEG segment length")
        segments.append((marker, data[start:end]))
        i = end
    raise ValueError("JPEG has no image data")


def _decode_exif_value(value) -> str:
    if isinstance(value, bytes):
        if value.startswith(b"\xff\xfe") or b"\x00" in value[:20]:
            return value.decode("utf-16-le", "replace").strip("\x00 ").strip()
        try:
            return value.decode("utf-8").strip("\x00 ").strip()
        except UnicodeDecodeError:
            return value.decode("latin-1").strip("\x00 ").strip()
    if isinstance(value, (tuple, list)):
        return ", ".join(str(v) for v in value if v is not None)
    text = str(value).strip().strip("\x00")
    if text.startswith("charset=") or text.startswith("ASCII\x00"):
        text = text.split("\x00", 1)[-1]
    return text


def _gps_coord(value, ref) -> float | None:
    if not value:
        return None
    try:
        degrees, minutes, seconds = (float(part) for part in value[:3])
        result = degrees + minutes / 60.0 + seconds / 3600.0
        if str(ref).upper() in ("S", "W"):
            result = -result
        return result
    except Exception:
        return None


def _jpeg_inspect(path: str, data: bytes | None = None) -> tuple[list[dict], list[dict], dict]:
    if data is None:
        data = Path(path).read_bytes()
    findings: list[dict] = []
    try:
        segments, _tail = _jpeg_parse(data)
    except ValueError:
        segments = []
    for marker, segment in segments:
        if marker == 0xE1 and len(segment) > 4:
            payload = segment[4:]
            if payload.startswith(b"http://ns.adobe.com/xap/1.0/") or payload.startswith(b"http://ns.adobe.com/xmp/extension/"):
                findings.append(_finding("jpeg:xmp", "XMP metadata", "Adobe XMP packet is embedded", "high"))
        elif marker == 0xED and b"Photoshop 3.0" in segment[:24]:
            findings.append(_finding("jpeg:iptc", "IPTC / Photoshop metadata", "Photoshop resource block (captions, credits, author)", "medium"))
        elif marker == 0xFE:
            text = segment[4:].decode("utf-8", "replace").strip()
            if text:
                findings.append(_finding("jpeg:comment", "JPEG comment", text[:200], "medium"))

    if HAVE_PIL:
        try:
            with Image.open(path) as image:
                exif = image.getexif()
                mapped = 0
                for tag, value in exif.items():
                    name = Image.ExifTags.TAGS.get(tag, str(tag))
                    if name in _EXIF_MAP and value not in (None, "", b""):
                        label, severity = _EXIF_MAP[name]
                        text = _decode_exif_value(value)
                        if text:
                            findings.append(_finding("exif:" + name, label, text, severity))
                            mapped += 1
                try:
                    exif_ifd = exif.get_ifd(0x8769)
                except Exception:
                    exif_ifd = {}
                for tag, value in (exif_ifd or {}).items():
                    name = Image.ExifTags.TAGS.get(tag, str(tag))
                    if name in _EXIF_MAP and value not in (None, "", b""):
                        label, severity = _EXIF_MAP[name]
                        text = _decode_exif_value(value)
                        if text and not any(f["label"] == label and f["value"] == text for f in findings):
                            findings.append(_finding("exif:" + name, label, text, severity))
                            mapped += 1
                try:
                    gps = exif.get_ifd(0x8825)
                except Exception:
                    gps = {}
                if gps:
                    lat = _gps_coord(gps.get(2), gps.get(1))
                    lon = _gps_coord(gps.get(4), gps.get(3))
                    if lat is not None and lon is not None:
                        findings.append(
                            _finding(
                                "exif:GPS",
                                "GPS location",
                                f"{lat:.6f}, {lon:.6f}",
                                "high",
                            )
                        )
                    else:
                        findings.append(_finding("exif:GPS", "GPS data", "Location tags are present", "high"))
                if exif and mapped == 0 and not gps:
                    findings.append(_finding("exif:block", "EXIF block", "Camera settings and timestamps may be embedded", "low"))
        except Exception:
            pass
    meta = {"format": "JPEG", "cleanable": True, "clean_note": CLEAN_NOTES["jpeg"]}
    return _dedupe(findings), [], meta


def _jpeg_clean_bytes(data: bytes) -> tuple[bytes, int]:
    segments, tail = _jpeg_parse(data)
    out = bytearray(b"\xff\xd8")
    removed = 0
    for marker, segment in segments:
        if marker in _JPEG_SKIP_MARKERS:
            removed += 1
            continue
        out += segment
    if not tail:
        raise ValueError("JPEG has no scan data")
    out += tail
    return bytes(out), removed


# =========================================================================== PNG


def _png_chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Not a PNG file")
    chunks: list[tuple[bytes, bytes]] = []
    i = 8
    while i + 12 <= len(data):
        (length,) = struct.unpack(">I", data[i : i + 4])
        ctype = data[i + 4 : i + 8]
        end = i + 12 + length
        if end > len(data):
            raise ValueError("Truncated PNG chunk")
        chunks.append((ctype, data[i:end]))
        i = end
        if ctype == b"IEND":
            break
    return chunks


_PNG_TEXT_TYPES = {b"tEXt", b"zTXt", b"iTXt"}


def _png_text_pairs(chunks: list[tuple[bytes, bytes]]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for ctype, raw in chunks:
        if ctype not in _PNG_TEXT_TYPES:
            continue
        payload = raw[8:-4]
        if ctype == b"tEXt":
            if b"\x00" not in payload:
                continue
            key_b, text_b = payload.split(b"\x00", 1)
            pairs.append((key_b.decode("latin-1", "replace"), text_b.decode("latin-1", "replace")))
        elif ctype == b"zTXt":
            if b"\x00" not in payload:
                continue
            key_b, rest = payload.split(b"\x00", 1)
            try:
                text = zlib.decompress(rest[1:]).decode("latin-1", "replace")
            except Exception:
                text = "(compressed text)"
            pairs.append((key_b.decode("latin-1", "replace"), text))
        elif ctype == b"iTXt":
            if b"\x00" not in payload:
                continue
            key_b, rest = payload.split(b"\x00", 1)
            if len(rest) < 2:
                continue
            compressed = rest[0] == 1
            body = rest[2:]
            try:
                _lang, body = body.split(b"\x00", 1)
                _translated, body = body.split(b"\x00", 1)
                text = (zlib.decompress(body) if compressed else body).decode("utf-8", "replace")
            except Exception:
                text = "(text)"
            pairs.append((key_b.decode("latin-1", "replace"), text))
    return pairs


def _png_severity(key: str) -> tuple[str, str]:
    low = key.lower()
    if low in ("author", "artist", "copyright", "owner", "email", "e-mail", "location", "phone", "company"):
        return "high", {"author": "Author", "artist": "Artist", "copyright": "Copyright", "owner": "Owner"}.get(low, key)
    if low in ("comment", "description", "title", "source", "disclaimer", "warning"):
        return "medium", {"comment": "Comment", "description": "Description", "title": "Title"}.get(low, key)
    return "low", key


def _png_inspect(path: str, data: bytes | None = None) -> tuple[list[dict], list[dict], dict]:
    if data is None:
        data = Path(path).read_bytes()
    chunks = _png_chunks(data)
    findings: list[dict] = []
    for key, text in _png_text_pairs(chunks):
        text = text.strip()
        if not text:
            continue
        severity, label = _png_severity(key)
        findings.append(_finding("png:" + key.lower(), f"PNG {label}", text[:300], severity))
    if any(ctype == b"eXIf" for ctype, _raw in chunks):
        findings.append(_finding("png:exif", "EXIF metadata", "EXIF block is embedded in this PNG", "high"))
    if any(ctype == b"tIME" for ctype, _raw in chunks):
        findings.append(_finding("png:time", "Last modified", "PNG tIME chunk records when the image was last changed", "low"))
    meta = {"format": "PNG", "cleanable": True, "clean_note": CLEAN_NOTES["png"]}
    return _dedupe(findings), [], meta


def _png_clean_bytes(data: bytes) -> tuple[bytes, int]:
    chunks = _png_chunks(data)
    drop = {b"tEXt", b"zTXt", b"iTXt", b"eXIf", b"tIME"}
    out = bytearray(b"\x89PNG\r\n\x1a\n")
    removed = 0
    for ctype, raw in chunks:
        if ctype in drop:
            removed += 1
            continue
        out += raw
    return bytes(out), removed


# =========================================================================== Office (OOXML)


for _prefix, _uri in {
    "cp": "http://schemas.openxmlformats.org/package/2006/metadata/core-properties",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "dcmitype": "http://purl.org/dc/dcmitype/",
    "xsi": "http://www.w3.org/2001/XMLSchema-instance",
    "vt": "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes",
}.items():
    ET.register_namespace(_prefix, _uri)

_CORE_MAP = {
    "creator": ("Author", "high"),
    "lastModifiedBy": ("Last modified by", "high"),
    "title": ("Title", "medium"),
    "subject": ("Subject", "medium"),
    "description": ("Comments property", "medium"),
    "keywords": ("Keywords", "low"),
    "category": ("Category", "low"),
    "contentStatus": ("Status", "low"),
    "identifier": ("Identifier", "low"),
    "language": ("Language", "low"),
    "revision": ("Revision", "low"),
    "created": ("Created", "low"),
    "modified": ("Modified", "low"),
    "lastPrinted": ("Last printed", "low"),
    "version": ("Version", "low"),
}
_APP_MAP = {
    "Company": ("Company", "high"),
    "Manager": ("Manager", "high"),
    "Template": ("Template", "low"),
    "HyperlinkBase": ("Hyperlink base", "medium"),
    "Application": ("Application", "low"),
    "AppVersion": ("App version", "low"),
    "TotalTime": ("Total editing time", "low"),
}
_CORE_PERSONAL = {
    "creator", "lastModifiedBy", "title", "subject", "description", "keywords", "category",
    "contentStatus", "identifier", "language", "created", "modified", "lastPrinted", "revision", "version",
}
_APP_PERSONAL = {"Company", "Manager", "Template", "HyperlinkBase"}


def _local(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def _ooxml_inspect(path: str) -> tuple[list[dict], list[dict], dict]:
    findings: list[dict] = []
    hidden: list[dict] = []
    with zipfile.ZipFile(path, "r") as archive:
        names = set(archive.namelist())

        def read_xml(name: str):
            if name not in names:
                return None
            try:
                return ET.fromstring(archive.read(name))
            except ET.ParseError:
                return None

        core = read_xml("docProps/core.xml")
        if core is not None:
            for child in core:
                local = _local(child.tag)
                if local not in _CORE_MAP:
                    continue
                text = "".join(child.itertext()).strip()
                if not text:
                    continue
                label, severity = _CORE_MAP[local]
                findings.append(_finding("core:" + local, label, text, severity))

        app = read_xml("docProps/app.xml")
        if app is not None:
            for child in app:
                local = _local(child.tag)
                if local not in _APP_MAP:
                    continue
                text = "".join(child.itertext()).strip()
                if not text:
                    continue
                label, severity = _APP_MAP[local]
                if local == "Template" and ("\\" in text or "/" in text or ":" in text) and text.lower() not in ("normal.dotm", "normal.dotx", "normal.dot"):
                    label, severity = "Template path", "high"
                findings.append(_finding("app:" + local, label, text, severity))

        # ---- hidden content -----------------------------------------------------
        comment_count = 0
        for name in names:
            base = os.path.basename(name).lower()
            if not name.lower().endswith(".xml"):
                continue
            is_comments = (
                (name.startswith("word/") and base == "comments.xml")
                or (name.startswith("xl/") and base.startswith("comments") and base.endswith(".xml"))
                or (name.startswith("ppt/comments/") and base.endswith(".xml"))
            )
            if not is_comments:
                continue
            root = read_xml(name)
            if root is None:
                continue
            for el in root.iter():
                local = _local(el.tag)
                if local in ("comment", "cm"):
                    comment_count += 1
        if comment_count:
            hidden.append(
                _hidden(
                    f"{comment_count} comment(s)",
                    "Comments can reveal names or internal notes. The cleaned copy strips document properties only — remove comments in Word/Excel/PowerPoint.",
                    auto_removed=False,
                )
            )

        if "word/document.xml" in names:
            doc = read_xml("word/document.xml")
            if doc is not None:
                inserted = deleted = 0
                for el in doc.iter():
                    local = _local(el.tag)
                    if local == "ins":
                        inserted += 1
                    elif local == "del":
                        deleted += 1
                if inserted or deleted:
                    hidden.append(
                        _hidden(
                            f"{inserted + deleted} tracked change(s)",
                            f"{inserted} insertion(s), {deleted} deletion(s) are still recorded in the file. The cleaned copy does not accept or reject them — use Review › Accept All in Word.",
                            auto_removed=False,
                        )
                    )

    meta = {"format": "Office", "cleanable": True, "clean_note": CLEAN_NOTES["office"]}
    return _dedupe(findings), hidden, meta


def _ooxml_clean(path: str, out_path: str) -> None:
    with zipfile.ZipFile(path, "r") as source, zipfile.ZipFile(out_path, "w") as target:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename == "docProps/core.xml":
                try:
                    root = ET.fromstring(data)
                    for child in list(root):
                        if _local(child.tag) in _CORE_PERSONAL:
                            root.remove(child)
                    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
                except ET.ParseError:
                    pass
            elif info.filename == "docProps/app.xml":
                try:
                    root = ET.fromstring(data)
                    for child in list(root):
                        if _local(child.tag) in _APP_PERSONAL:
                            root.remove(child)
                    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
                except ET.ParseError:
                    pass
            new_info = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            new_info.compress_type = info.compress_type
            new_info.external_attr = info.external_attr
            target.writestr(new_info, data)
    with zipfile.ZipFile(out_path, "r") as check:
        bad = check.testzip()
        if bad:
            raise ValueError(f"Cleaned archive failed its integrity check at {bad}")


# =========================================================================== public API


def inspect_file(path: str) -> dict | None:
    """Inspect one supported file. Returns dict with format/findings/hidden/cleanable."""
    ext = os.path.splitext(path)[1].lower()
    if ext in PDF_EXTS:
        kind = "pdf"
    elif ext in OOXML_EXTS:
        kind = "office"
    elif ext in JPEG_EXTS:
        kind = "jpeg"
    elif ext in PNG_EXTS:
        kind = "png"
    else:
        return None
    try:
        if kind == "pdf":
            findings, hidden, meta = _pdf_inspect(path)
        elif kind == "office":
            findings, hidden, meta = _ooxml_inspect(path)
        elif kind == "jpeg":
            findings, hidden, meta = _jpeg_inspect(path)
        else:
            findings, hidden, meta = _png_inspect(path)
        result = {"ext": ext, "findings": findings, "hidden": hidden, **meta}
        result["error"] = None
        return result
    except Exception as exc:
        return {
            "ext": ext,
            "format": {"pdf": "PDF", "office": "Office", "jpeg": "JPEG", "png": "PNG"}[kind],
            "findings": [],
            "hidden": [],
            "cleanable": False,
            "clean_note": f"Could not read this file: {exc}",
            "error": str(exc),
        }


def clean_file(path: str, out_path: str) -> dict:
    """Write a cleaned copy at out_path. Never touches the original."""
    ext = os.path.splitext(path)[1].lower()
    removed: list[str] = []
    if ext in PDF_EXTS:
        if not HAVE_PYPDF:
            raise ValueError("PDF cleaning needs pypdf. Run: pip install -r requirements-optional.txt")
        reader = PdfReader(path)
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)
        try:
            writer.metadata = None  # avoid pypdf's own /Producer entry in the cleaned copy
        except Exception:
            pass
        comment_names = {NameObject(name) for name in _PDF_COMMENT_SUBTYPES}
        for page in writer.pages:
            annots = page.get("/Annots")
            if annots is None:
                continue
            try:
                raw = annots.get_object()
                entries = list(raw)
            except Exception:
                continue
            kept = []
            for entry in entries:
                try:
                    obj = entry.get_object()
                    if obj.get("/Subtype") in comment_names:
                        removed.append("comment annotation")
                        continue
                except Exception:
                    pass
                kept.append(entry)
            if kept:
                page[NameObject("/Annots")] = ArrayObject(kept)
            else:
                try:
                    del page[NameObject("/Annots")]
                except Exception:
                    pass
        with open(out_path, "wb") as handle:
            writer.write(handle)
        removed.append("document properties + XMP")
        removed.append("attachments")
    elif ext in OOXML_EXTS:
        _ooxml_clean(path, out_path)
        removed.append("document properties (author, company, template, dates)")
    elif ext in JPEG_EXTS:
        data = Path(path).read_bytes()
        cleaned, count = _jpeg_clean_bytes(data)
        Path(out_path).write_bytes(cleaned)
        removed.append(f"metadata segments ({count})")
    elif ext in PNG_EXTS:
        data = Path(path).read_bytes()
        cleaned, count = _png_clean_bytes(data)
        Path(out_path).write_bytes(cleaned)
        removed.append(f"text/EXIF/time chunks ({count})")
    else:
        raise ValueError("Prune can clean PDF, Word/Excel/PowerPoint (OOXML), JPEG and PNG files.")
    return {"path": out_path, "removed": removed}


# =========================================================================== scanner


def scan(tree: dict, roots=None) -> dict:
    notes: list[str] = []
    errors: list[str] = []
    files = [
        f for f in tree.get("files", [])
        if f["ext"] in LEAK_EXTS and not f["name"].startswith("~$")
    ]
    if not files:
        notes.append("No PDF, Office, JPEG or PNG files found in the selected folders.")
        return {
            "assessed": True,
            "items": [],
            "summary": {
                "assessed": True,
                "checked_files": 0,
                "pdf_checked": 0,
                "office_checked": 0,
                "jpeg_checked": 0,
                "png_checked": 0,
                "files_flagged": 0,
                "risky_files": 0,
                "high_files": 0,
                "hidden_files": 0,
                "findings_total": 0,
                "cleanable_files": 0,
                "items": 0,
                "reclaimable_bytes": 0,
                "safe_count": 0,
                "safe_bytes": 0,
            },
            "notes": notes,
            "errors": errors,
        }

    checked = {"pdf": 0, "office": 0, "jpeg": 0, "png": 0}
    all_items: list[dict] = []
    for f in files:
        result = inspect_file(f["path"])
        if result is None:
            continue
        fmt = result["format"].lower()
        key = {"pdf": "pdf", "office": "office", "jpeg": "jpeg", "png": "png"}.get(fmt, fmt)
        if key in checked:
            checked[key] += 1
        if result.get("error"):
            errors.append(f"{f['name']}: {result['error']}")
        findings = result["findings"]
        hidden = result["hidden"]
        if not findings and not hidden:
            continue
        max_sev_rank = 0
        for entry in findings + hidden:
            sev = entry.get("severity") or ("high" if entry.get("auto_removed") or "comment" in entry.get("label", "").lower() or "tracked" in entry.get("label", "").lower() else "low")
            max_sev_rank = max(max_sev_rank, SEVERITY_RANK.get(sev, 1))
        max_sev = {3: "high", 2: "medium", 1: "low"}[max_sev_rank]
        if max_sev_rank < 2:
            # Only low-value details (software name, dates, camera make/model) — not worth
            # flagging every clean Office file or holiday photo. Still counted as checked.
            continue
        risky = True
        labels = [fi["label"] for fi in findings[:3]]
        if hidden:
            labels.append(hidden[0]["label"])
        reason = "Reveals: " + ", ".join(labels) + ("…" if len(labels) >= 4 else "")
        all_items.append(
            {
                "id": make_item_id("leaks", "leaky", f["path"].lower()),
                "category": "leaks",
                "kind": "leaky_file",
                "title": f["name"],
                "path": f["path"],
                "size": f["size"],
                "reclaimable": 0,
                "safe": False,
                "action": "clean",
                "keep": False,
                "group": None,
                "is_dir": False,
                "reason": reason,
                "details": {
                    "format": result["format"],
                    "ext": f["ext"],
                    "mtime": f["mtime"],
                    "findings": findings,
                    "hidden": hidden,
                    "severity": max_sev,
                    "risky": risky,
                    "cleanable": bool(result["cleanable"]),
                    "clean_note": result["clean_note"],
                    "cleaned": None,
                },
                "status": "active",
            }
        )

    sev_rank = {"high": 3, "medium": 2, "low": 1}
    all_items.sort(key=lambda i: (-sev_rank.get(i["details"]["severity"], 1), -len(i["details"]["findings"]), i["title"].lower()))
    flagged = len(all_items)
    risky_files = sum(1 for i in all_items if i["details"]["risky"])
    high_files = sum(1 for i in all_items if i["details"]["severity"] == "high")
    hidden_files = sum(1 for i in all_items if i["details"]["hidden"])
    cleanable_files = sum(1 for i in all_items if i["details"]["cleanable"])
    findings_total = sum(len(i["details"]["findings"]) + len(i["details"]["hidden"]) for i in all_items)

    items = all_items[:MAX_LEAK_ITEMS]
    if flagged > len(items):
        notes.append(f"Showing the {len(items)} most revealing files (of {flagged:,} with metadata).")

    summary = {
        "assessed": True,
        "checked_files": sum(checked.values()),
        "pdf_checked": checked["pdf"],
        "office_checked": checked["office"],
        "jpeg_checked": checked["jpeg"],
        "png_checked": checked["png"],
        "files_flagged": flagged,
        "risky_files": risky_files,
        "high_files": high_files,
        "hidden_files": hidden_files,
        "findings_total": findings_total,
        "cleanable_files": cleanable_files,
        "items": len(items),
        "reclaimable_bytes": 0,
        "safe_count": 0,
        "safe_bytes": 0,
    }
    return {"assessed": True, "items": items, "summary": summary, "notes": notes, "errors": errors}
