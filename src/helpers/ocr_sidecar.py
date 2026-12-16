import hashlib
import json
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)
ASSETS = Path(__file__).resolve().parents[1] / "assets" / "agent-ocr-layer"
MARKER = re.compile(r"^\{(\d+)\}-{10,}[ \t]*$", re.MULTILINE)


def sha256_file(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def reviewed_pages(pdf: Path, page_count: int, source_dir: Path = ASSETS) -> tuple[dict, dict[int, str]]:
    try:
        registry = json.loads((source_dir / "aviation-review.json").read_text(encoding="utf-8"))
        if (pdf.stat().st_size != registry["pdf_size"] or page_count != registry["page_count"]
                or sha256_file(pdf) != registry["pdf_sha256"]):
            return {}, {}
        markdown, = source_dir.glob("the-output-ecaa_*.md")
        data = markdown.read_bytes()
        if hashlib.sha256(data).hexdigest() != registry["markdown_sha256"]:
            raise ValueError("OCR sidecar fingerprint mismatch")
        content = data.decode("utf-8-sig")
        matches = list(MARKER.finditer(content))
        if [int(match[1]) for match in matches] != list(range(page_count)):
            raise ValueError("OCR page markers do not match the scan")

        pages = {}
        for number, edits in registry["reviewed_pages"].items():
            index = int(number) - 1
            if not 0 <= index < page_count:
                raise ValueError("Reviewed OCR page is out of range")
            end = matches[index + 1].start() if index + 1 < page_count else len(content)
            page = content[matches[index].end():end]
            heading = edits.get("first_heading")
            if heading:
                before, after = page.split(heading, maxsplit=1)
                page = heading + after.strip("\n") + "\n\n" + before.strip("\n")
            for original, corrected in edits["replacements"]:
                if original not in page:
                    raise ValueError(f"Missing source text for correction on PDF page {number}")
                page = page.replace(original, corrected)
            page = re.sub(r"</?sup>", "", page)
            page = re.sub(r"^#{1,6}[ \t]+", "", page, flags=re.MULTILINE)
            pages[index] = "\n".join(
                line.rstrip() for line in page.splitlines() if line.strip() not in edits["printed_pages"]
            ).strip()
        return {"source_id": registry["source_id"], "source_title": registry["title"]}, pages
    except (OSError, ValueError, TypeError, KeyError):
        logger.warning("Trusted OCR sidecar unavailable or invalid; using standard PDF extraction")
        return {}, {}
