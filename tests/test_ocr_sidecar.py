import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.legal_text import article_references
from helpers.ocr_sidecar import ASSETS, reviewed_pages


class OcrSidecarChecks(unittest.TestCase):
    def setUp(self):
        self.pdf, = ASSETS.glob("the-input-ecaa_*.pdf")

    def test_reviewed_pages_use_pdf_order_and_corrected_articles(self):
        source, pages = reviewed_pages(self.pdf, 51)
        self.assertEqual(source["source_id"], "eg-aviation-28-1981")
        self.assertEqual(set(pages), {10, 11, 22})
        self.assertTrue(pages[22].startswith("مادة ٦٦ - الأوامر الحكومية"))
        self.assertLess(pages[22].index("مادة ٦٨"), pages[22].index("مادة ٦٩"))
        self.assertNotIn("مادة ٣٢", pages[22])
        self.assertIn("مادة ٢٠ مكرراً", pages[11])
        self.assertEqual(article_references("المادة ٢٠ مكرراً و Article 20"), {"20-bis", "20"})

    def test_unmatched_or_missing_sidecar_uses_default_path(self):
        self.assertEqual(reviewed_pages(self.pdf, 50), ({}, {}))
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(reviewed_pages(self.pdf, 51, Path(directory)), ({}, {}))
            unrelated = Path(directory) / "unrelated.pdf"
            unrelated.write_bytes(b"other")
            self.assertEqual(reviewed_pages(unrelated, 51), ({}, {}))

    def test_changed_sidecar_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "aviation-review.json").write_bytes((ASSETS / "aviation-review.json").read_bytes())
            (folder / "the-output-ecaa_invalid.md").write_text("{0}----------\nwrong", encoding="utf-8")
            self.assertEqual(reviewed_pages(self.pdf, 51, folder), ({}, {}))

    def test_incomplete_page_mapping_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            sidecar, = ASSETS.glob("the-output-ecaa_*.md")
            forged = sidecar.read_bytes().replace(b"{50}", b"{51}", 1)
            self.assertNotEqual(forged, sidecar.read_bytes())
            (folder / sidecar.name).write_bytes(forged)
            registry = json.loads((ASSETS / "aviation-review.json").read_text(encoding="utf-8"))
            registry["markdown_sha256"] = hashlib.sha256(forged).hexdigest()
            (folder / "aviation-review.json").write_text(json.dumps(registry), encoding="utf-8")
            self.assertEqual(reviewed_pages(self.pdf, 51, folder), ({}, {}))
