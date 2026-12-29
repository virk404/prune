"""Smoke tests for Prune — run with: python -m unittest discover -s tests -v"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PIL import Image, ImageChops  # noqa: E402

from lib.actions import cleaning as cleaning_actions  # noqa: E402
from lib.actions import quarantine as quarantine_actions  # noqa: E402
from lib.actions.report import markdown_report  # noqa: E402
from lib.scanners import files as files_scanner  # noqa: E402
from lib.scanners import inbox as inbox_scanner  # noqa: E402
from lib.scanners import leaks as leaks_scanner  # noqa: E402
from lib.scanners import photos as photos_scanner  # noqa: E402
from lib.scanners import run_scan  # noqa: E402
from lib.store import list_scans, load_scan  # noqa: E402
from lib.walk import normalize_roots, walk_tree  # noqa: E402
from tests import fixtures  # noqa: E402


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PruneTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._base = tempfile.TemporaryDirectory()
        cls.base_fixture = fixtures.make_all_fixtures(Path(cls._base.name) / "Messy PC")

    @classmethod
    def tearDownClass(cls):
        cls._base.cleanup()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "PC"
        shutil.copytree(self.base_fixture, self.root)
        self.state = Path(self._tmp.name) / "state"
        self._old_state = os.environ.get("PRUNE_STATE_DIR")
        os.environ["PRUNE_STATE_DIR"] = str(self.state)
        self.addCleanup(self._restore_state)

    def _restore_state(self):
        if self._old_state is None:
            os.environ.pop("PRUNE_STATE_DIR", None)
        else:
            os.environ["PRUNE_STATE_DIR"] = self._old_state

    def tree(self):
        roots, errors = normalize_roots([str(self.root)])
        self.assertEqual(errors, [])
        return walk_tree(roots)


class TestWalk(PruneTestCase):
    def test_normalize_roots_dedupes_and_denests(self):
        roots, errors = normalize_roots([str(self.root), str(self.root), str(self.root / "Downloads"), str(self.root / "nope")])
        self.assertEqual(len(roots), 1)
        self.assertEqual(roots[0], self.root.resolve())
        self.assertEqual(len(errors), 1)

    def test_state_folder_is_skipped(self):
        inside_state = self.state / "keep.txt"
        inside_state.parent.mkdir(parents=True, exist_ok=True)
        inside_state.write_text("never scan our own state", encoding="utf-8")
        roots, _ = normalize_roots([str(Path(self._tmp.name))])
        tree = walk_tree(roots)
        paths = [f["path"] for f in tree["files"]]
        self.assertNotIn(str(inside_state), paths)


class TestFilesScanner(PruneTestCase):
    def test_duplicates_large_installers_and_empty_folders(self):
        tree = self.tree()
        with mock.patch.object(files_scanner, "LARGE_BYTES", 1024 * 1024):
            result = files_scanner.scan(tree)
        items = result["items"]
        summary = result["summary"]
        # two groups: the text report (3 copies) + the exact photo copy in Pictures (2 copies)
        self.assertEqual(summary["duplicate_groups"], 2)
        self.assertEqual(summary["duplicate_removable"], 3)

        dupes = [i for i in items if i["kind"] == "duplicate_file"]
        self.assertEqual(len(dupes), 5)
        report_dupes = [i for i in dupes if i["title"].startswith("project-report") or i["title"] == "project-report-copy.txt"]
        self.assertEqual(len(report_dupes), 3)
        keep = [i for i in report_dupes if i["keep"]]
        self.assertEqual(len(keep), 1)
        self.assertEqual(Path(keep[0]["path"]).name, "project-report.txt")
        self.assertEqual(keep[0]["action"], "keep")
        self.assertFalse(keep[0]["safe"])
        removable = [i for i in report_dupes if not i["keep"]]
        self.assertTrue(all(i["safe"] and i["action"] == "quarantine" for i in removable))
        self.assertEqual(len({i["group"] for i in report_dupes}), 1)
        # same head + size but different tail must not be grouped
        self.assertFalse(any(i["title"] in ("alpha.bin", "beta.bin") for i in dupes))

        installers = [i for i in items if i["kind"] == "old_installer"]
        self.assertEqual([i["title"] for i in installers], ["OldApp-Setup.exe"])
        large = [i for i in items if i["kind"] == "large_file"]
        self.assertEqual([i["title"] for i in large], ["old-video-project-backup.zip"])

        empties = sorted(i["title"] for i in items if i["kind"] == "empty_folder")
        self.assertEqual(empties, ["Extracted", "empty-single"])
        self.assertTrue(all(i["is_dir"] and i["safe"] for i in items if i["kind"] == "empty_folder"))

        expected_reclaim = summary["duplicate_bytes"] + summary["installer_bytes"] + summary["large_bytes"]
        self.assertEqual(summary["reclaimable_bytes"], expected_reclaim)

    def test_repeated_scan_is_deterministic(self):
        tree = self.tree()
        with mock.patch.object(files_scanner, "LARGE_BYTES", 1024 * 1024):
            first = files_scanner.scan(tree)
            second = files_scanner.scan(tree)
        self.assertEqual([i["id"] for i in first["items"]], [i["id"] for i in second["items"]])


class TestPhotosScanner(PruneTestCase):
    def test_photo_groups_and_blurry(self):
        tree = self.tree()
        result = photos_scanner.scan(tree)
        self.assertTrue(result["assessed"])
        summary = result["summary"]
        items = result["items"]
        self.assertEqual(summary["duplicate_groups"], 1)

        group_items = [i for i in items if i["kind"] in ("photo_duplicate", "photo_similar")]
        self.assertEqual(len(group_items), 3)
        keep = [i for i in group_items if i["keep"]]
        self.assertEqual(len(keep), 1)
        self.assertIn(Path(keep[0]["path"]).name, ("IMG_2025_holiday_01.jpg", "copy of IMG_2025_holiday_01.jpg"))
        self.assertEqual(Path(keep[0]["path"]).name, "IMG_2025_holiday_01.jpg")
        removable = [i for i in group_items if not i["keep"]]
        self.assertEqual(len(removable), 2)
        self.assertTrue(any(i["kind"] == "photo_duplicate" and i["details"]["exact"] for i in removable))
        self.assertTrue(any(i["kind"] == "photo_similar" for i in removable))
        self.assertTrue(all(i["safe"] for i in removable))

        blurry = [i for i in items if i["kind"] == "blurry_photo"]
        self.assertEqual([Path(i["path"]).name for i in blurry], ["IMG_2025_blurry_03.jpg"])
        # singleton sharp photos are never flagged
        flagged = {Path(i["path"]).name for i in items}
        self.assertNotIn("IMG_2025_holiday_02.jpg", flagged)
        self.assertNotIn("IMG_2025_holiday_04.jpg", flagged)


class TestLeaksScanner(PruneTestCase):
    def test_findings_for_every_format(self):
        tree = self.tree()
        result = leaks_scanner.scan(tree)
        items = result["items"]
        by_name = {i["title"]: i for i in items}

        self.assertNotIn("clean-deck.pptx", by_name)
        for expected in ("offer-letter.pdf", "resume-2026.docx", "salary-sheet.xlsx", "passport-photo.jpg", "id-card-scan.png"):
            self.assertIn(expected, by_name)

        pdf = by_name["offer-letter.pdf"]["details"]
        fields = {f["label"]: f["value"] for f in pdf["findings"]}
        self.assertEqual(fields.get("Author"), "Aarav Sharma")
        self.assertEqual(fields.get("Creator app"), "Microsoft Word")
        self.assertTrue(pdf["cleanable"])
        hidden_labels = " ".join(h["label"] for h in pdf["hidden"])
        self.assertIn("comment", hidden_labels.lower())

        docx = by_name["resume-2026.docx"]["details"]
        labels = {f["label"]: f["value"] for f in docx["findings"]}
        self.assertEqual(labels.get("Author"), "Aarav Sharma")
        self.assertEqual(labels.get("Company"), "Virk Digital Solutions")
        self.assertEqual(labels.get("Manager"), "Harpreet Kaur")
        self.assertIn("Template path", labels)
        hidden_text = " ".join(h["label"] for h in docx["hidden"]).lower()
        self.assertIn("comment", hidden_text)
        self.assertIn("tracked change", hidden_text)
        self.assertTrue(all(h["auto_removed"] is False for h in docx["hidden"]))

        xlsx = by_name["salary-sheet.xlsx"]["details"]
        labels = {f["label"]: f["value"] for f in xlsx["findings"]}
        self.assertEqual(labels.get("Author"), "Accounts Team")
        self.assertEqual(labels.get("Last modified by"), "Aarav Sharma")
        self.assertTrue(any("comment" in h["label"].lower() for h in xlsx["hidden"]))

        jpg = by_name["passport-photo.jpg"]["details"]
        labels = {f["label"]: f["value"] for f in jpg["findings"]}
        self.assertEqual(labels.get("Artist"), "Aarav Sharma")
        self.assertTrue(labels.get("GPS location", "").startswith("12.966667, 77.583333"))
        self.assertEqual(jpg["severity"], "high")
        self.assertTrue(jpg["risky"])

        png = by_name["id-card-scan.png"]["details"]
        labels = {f["label"]: f["value"] for f in png["findings"]}
        self.assertEqual(labels.get("PNG Author"), "Aarav Sharma")

        self.assertEqual(result["summary"]["checked_files"], 12)  # 6 documents + 6 holiday JPEGs
        self.assertEqual(result["summary"]["files_flagged"], 5)

    def test_cleaned_copies_strip_metadata_and_keep_originals(self):
        scan = run_scan([str(self.root)], ["leaks"])
        by_name = {i["title"]: i for i in scan["items"]}
        originals_before = {name: _sha(Path(item["path"])) for name, item in by_name.items()}

        for name in ("offer-letter.pdf", "resume-2026.docx", "passport-photo.jpg", "id-card-scan.png"):
            item, result = cleaning_actions.clean_scan_item(scan["id"], by_name[name]["id"])
            self.assertEqual(item["status"], "cleaned")
            cleaned_path = Path(result["path"])
            self.assertTrue(cleaned_path.is_file(), name)
            self.assertNotEqual(cleaned_path, Path(by_name[name]["path"]))
            # original untouched
            self.assertEqual(_sha(Path(by_name[name]["path"])), originals_before[name])

        saved = load_scan(scan["id"])
        saved_by_name = {i["title"]: i for i in saved["items"]}
        cleaned_dir = self.state / "cleaned"

        # ---- PDF: metadata, XMP, attachments and comment annotations gone --------
        pdf_clean = Path(saved_by_name["offer-letter.pdf"]["details"]["cleaned"]["path"])
        self.assertTrue(pdf_clean.is_file())
        self.assertEqual(pdf_clean.parent, cleaned_dir)
        from pypdf import PdfReader

        reader = PdfReader(str(pdf_clean))
        meta = {k: v for k, v in (reader.metadata or {}).items() if str(v).strip()}
        self.assertEqual(meta, {})
        self.assertIsNone(reader.xmp_metadata)
        annots = reader.pages[0].get("/Annots")
        self.assertFalse(annots)
        re_inspect = leaks_scanner.inspect_file(str(pdf_clean))
        self.assertFalse(any(f["severity"] in ("high", "medium") for f in re_inspect["findings"]))
        self.assertFalse(re_inspect["hidden"])

        # ---- DOCX: personal props gone, comments/tracked changes stay and are honest
        docx_clean = Path(saved_by_name["resume-2026.docx"]["details"]["cleaned"]["path"])
        with zipfile.ZipFile(docx_clean) as archive:
            self.assertIsNone(archive.testzip())
            core = archive.read("docProps/core.xml").decode("utf-8")
            app = archive.read("docProps/app.xml").decode("utf-8")
            names = set(archive.namelist())
        self.assertNotIn("Aarav Sharma", core)
        self.assertNotIn("Resume 2026", core)
        self.assertNotIn("Virk Digital Solutions", app)
        self.assertNotIn("Harpreet Kaur", app)
        self.assertNotIn("Template", app)
        self.assertIn("word/comments.xml", names)
        re_inspect = leaks_scanner.inspect_file(str(docx_clean))
        self.assertEqual([f for f in re_inspect["findings"] if f["severity"] in ("high", "medium")], [])
        self.assertTrue(re_inspect["hidden"])  # hidden content still reported honestly

        # ---- JPEG: pixels identical, EXIF/GPS stripped ---------------------------
        jpg_item = saved_by_name["passport-photo.jpg"]
        jpg_clean = Path(jpg_item["details"]["cleaned"]["path"])
        with Image.open(jpg_clean) as a, Image.open(jpg_item["path"]) as b:
            self.assertEqual(a.size, b.size)
            self.assertIsNone(ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox())
            self.assertEqual(dict(a.getexif()), {})
        re_inspect = leaks_scanner.inspect_file(str(jpg_clean))
        self.assertEqual(re_inspect["findings"], [])
        # original still has EXIF
        with Image.open(jpg_item["path"]) as original:
            self.assertIn(315, dict(original.getexif()))

        # ---- PNG: text chunks stripped, pixels identical -------------------------
        png_item = saved_by_name["id-card-scan.png"]
        png_clean = Path(png_item["details"]["cleaned"]["path"])
        with Image.open(png_clean) as a, Image.open(png_item["path"]) as b:
            self.assertIsNone(ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox())
        re_inspect = leaks_scanner.inspect_file(str(png_clean))
        self.assertEqual(re_inspect["findings"], [])

        # cleaning again reuses the existing cleaned copy
        again_item, again_result = cleaning_actions.clean_scan_item(scan["id"], jpg_item["id"])
        self.assertTrue(again_result.get("reused"))
        self.assertEqual(Path(again_result["path"]), jpg_clean)


class TestInboxScanner(PruneTestCase):
    def test_mbox_and_eml_read_only(self):
        mbox_path = self.root / "Mail" / "Gmail-Takeout.mbox"
        before = _sha(mbox_path)
        tree = self.tree()
        result = inbox_scanner.scan(tree)
        summary = result["summary"]
        self.assertTrue(result["assessed"])
        self.assertEqual(_sha(mbox_path), before, "inbox scan must not modify the mailbox")
        self.assertEqual(summary["messages"], 38)
        self.assertEqual(summary["newsletter_senders"], 5)
        self.assertEqual(summary["newsletter_messages"], 31)

        items = result["items"]
        by_title = {i["title"]: i for i in items if i["kind"] == "newsletter"}
        tech = by_title["TechDaily"]["details"]
        self.assertEqual(tech["email"], "news@techdaily.example")
        self.assertEqual(tech["count"], 12)
        self.assertIn("https://techdaily.example/unsubscribe?u=abc", tech["unsubscribe_urls"])
        self.assertTrue(any(link.startswith("mailto:unsub@techdaily.example") for link in tech["unsubscribe_mailtos"]))
        self.assertIn("Bank Statements", by_title)

        old = [i for i in items if i["kind"] == "old_sender"]
        self.assertEqual([i["title"] for i in old], ["Old Gym"])
        self.assertTrue(all(i["action"] == "info" for i in items))
        self.assertTrue(any("Read-only" in n for n in result["notes"]))

    def test_explicit_mbox_path_only(self):
        mbox_path = self.root / "Mail" / "Gmail-Takeout.mbox"
        result = inbox_scanner.scan({"files": []}, [], str(mbox_path))
        self.assertEqual(result["summary"]["messages"], 37)
        self.assertEqual(result["summary"]["mail_files"], 1)

    def test_missing_source_is_not_assessed(self):
        result = inbox_scanner.scan({"files": []}, [], None)
        self.assertFalse(result["assessed"])
        self.assertEqual(result["items"], [])


class TestQuarantineUndo(PruneTestCase):
    def test_quarantine_then_undo(self):
        tree = self.tree()
        with mock.patch.object(files_scanner, "LARGE_BYTES", 1024 * 1024):
            files_result = files_scanner.scan(tree)
        scan = run_scan([str(self.root)], ["files"])
        # run_scan uses the real threshold, so re-derive safe items from its own result
        safe = [i for i in scan["items"] if i["safe"] and i["action"] == "quarantine"]
        keep = [i for i in scan["items"] if i["action"] == "keep"]
        self.assertTrue(safe)
        self.assertEqual(len(keep), 2)  # one suggested keep per duplicate group

        target = next(i for i in safe if i["kind"] == "duplicate_file")
        original_bytes = Path(target["path"]).read_bytes()
        manifest = quarantine_actions.quarantine_items(scan["id"], [i["id"] for i in safe])
        self.assertEqual(manifest["count"], len(safe))
        self.assertFalse(Path(target["path"]).exists())
        moved = next(m for m in manifest["items"] if m["item_id"] == target["id"])
        self.assertTrue(Path(moved["quarantined_path"]).is_file())
        self.assertTrue(Path(moved["quarantined_path"]).read_bytes() == original_bytes)
        self.assertEqual(Path(moved["quarantined_path"]).parent, self.state / "quarantine" / manifest["id"] / "files")

        after = load_scan(scan["id"])
        status = {i["id"]: i.get("status") for i in after["items"]}
        self.assertEqual(status[target["id"]], "quarantined")
        self.assertEqual(status[keep[0]["id"]], "active")
        # the score and reclaimable total track what is still in the folders
        self.assertLess(after["summary"]["reclaimable_bytes"], scan["summary"]["reclaimable_bytes"])
        self.assertEqual(after["summary"]["quarantined_count"], len(safe))
        self.assertLess(after["score"]["value"], scan["score"]["value"])
        self.assertEqual(after["category_summary"]["files"]["duplicate_bytes"], 0)
        batches = quarantine_actions.list_manifests()
        self.assertEqual(batches[0]["id"], manifest["id"])
        self.assertEqual(batches[0]["remaining"], len(safe))

        # elevating a keep item or a already-quarantined item is refused
        with self.assertRaises(ValueError):
            quarantine_actions.quarantine_items(scan["id"], [keep[0]["id"]])
        with self.assertRaises(ValueError):
            quarantine_actions.quarantine_items(scan["id"], [target["id"]])

        restored = quarantine_actions.restore(manifest["id"])
        self.assertEqual(restored["restored_count"], len(safe))
        self.assertEqual(restored["remaining"], 0)
        self.assertTrue(Path(target["path"]).is_file())
        self.assertEqual(Path(target["path"]).read_bytes(), original_bytes)
        self.assertTrue(restored["manifest"]["restored"])
        after = load_scan(scan["id"])
        status = {i["id"]: i.get("status") for i in after["items"]}
        self.assertEqual(status[target["id"]], "active")  # undo restores the item to a selectable state
        self.assertEqual(after["summary"]["reclaimable_bytes"], scan["summary"]["reclaimable_bytes"])
        self.assertEqual(after["score"]["value"], scan["score"]["value"])
        self.assertEqual(after["category_summary"]["files"]["duplicate_bytes"], scan["category_summary"]["files"]["duplicate_bytes"])
        self.assertFalse(any((self.state / "quarantine" / manifest["id"] / "files").iterdir()))


class TestFullScanAndReport(PruneTestCase):
    def test_full_scan_json_shape_and_report(self):
        scan = run_scan([str(self.root)], ["files", "photos", "leaks", "inbox"])
        self.assertIn("id", scan)
        self.assertEqual(scan["categories"], ["files", "photos", "leaks", "inbox"])
        self.assertEqual(scan["category_summary"]["inbox"]["messages"], 38)
        self.assertTrue(0 <= scan["score"]["value"] <= 100)
        self.assertEqual(scan["score"]["assessed_count"], 6)
        for part in scan["score"]["parts"]:
            self.assertLessEqual(part["points"], part["max"])
            self.assertTrue(part["detail"])
        self.assertEqual(scan["summary"]["items"], len(scan["items"]))
        self.assertGreater(scan["summary"]["reclaimable_bytes"], 0)
        self.assertGreater(scan["summary"]["safe_count"], 0)
        self.assertEqual(scan["summary"]["reclaimable_count"], sum(
            1 for i in scan["items"] if i["action"] == "quarantine" and i["reclaimable"] > 0
        ))
        # A duplicate photo is claimed once — by Photos, not by both Files and Photos.
        movable_paths = [
            i["path"] for i in scan["items"]
            if i["category"] in ("files", "photos") and i["action"] == "quarantine"
        ]
        self.assertEqual(len(movable_paths), len(set(movable_paths)))
        self.assertEqual(scan["category_summary"]["files"]["duplicate_groups"], 1)
        self.assertEqual(scan["category_summary"]["files"]["duplicate_removable"], 2)  # three copies of a text report
        self.assertTrue(any(i["category"] == "photos" and i["kind"] in ("photo_duplicate", "photo_similar") for i in scan["items"]))
        # JSON round trip
        json.loads(json.dumps(scan))
        self.assertIn("score", scan)
        self.assertEqual(list_scans()[0]["id"], scan["id"])
        report = markdown_report(scan)
        for heading in ("# Prune report", "## Score breakdown", "## Files", "## Photos", "## Leaky files", "## Inbox"):
            self.assertIn(heading, report)
        self.assertIn("TechDaily", report)
        self.assertIn("offer-letter.pdf", report)

    def test_scan_only_inbox_works_without_folders(self):
        mbox = self.root / "Mail" / "Gmail-Takeout.mbox"
        scan = run_scan([], ["inbox"], str(mbox))
        self.assertEqual(scan["summary"]["total_files"], 0)
        self.assertEqual(scan["category_summary"]["inbox"]["messages"], 37)
        self.assertEqual(scan["score"]["assessed_count"], 1)

    def test_scan_needs_a_folder(self):
        with self.assertRaises(ValueError):
            run_scan([], ["files"])
        with self.assertRaises(ValueError):
            run_scan([str(self.root / "missing")], ["files"])

    def test_cli_scan_json_no_save(self):
        import prune

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = prune.main(["scan", str(self.root), "--categories", "files,leaks", "--no-save", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(buffer.getvalue())
        self.assertEqual(data["categories"], ["files", "leaks"])
        self.assertEqual(list_scans(), [])


if __name__ == "__main__":
    unittest.main()
