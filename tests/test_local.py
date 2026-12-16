import asyncio
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from langchain_core.documents import Document

from controllers.process_controller import ProcessController
from controllers.reranking import Reranker
from controllers.semantic_cache import SemanticCache
from schemas import RetrievedDocumentSchema
from stores.vectordb.providers.QdrantDBProvider import QdrantDBProvider


class LocalChecks(unittest.TestCase):
    def test_embedded_qdrant_round_trip(self):
        with TemporaryDirectory() as folder:
            qdrant = QdrantDBProvider(folder, "cosine")
            key = str(uuid4())
            for _ in range(2):
                qdrant.connect()
                try:
                    self.assertTrue(qdrant.create_collection("test", 2))
                    self.assertFalse(qdrant.create_collection("test", 3))
                    self.assertTrue(qdrant.insert_one("test", "article", [1.0, 0.0], {"article": "17"}, key))
                    self.assertEqual(qdrant.search_by_vector("test", [1.0, 0.0])[0].id, key)
                    self.assertEqual(qdrant.get_collection_info("test").points_count, 1)
                finally:
                    qdrant.disconnect()

    def test_native_arabic_pdf_and_article_continuation(self):
        fixture = next(Path("src/assets/files").rglob("*.pdf"))
        controller = ProcessController.__new__(ProcessController)
        from helpers.config import Settings

        controller.app_settings = Settings(_env_file="tests/local.env")
        pages = controller.load_pdf(str(fixture))
        self.assertEqual(len(pages), 170)
        self.assertTrue(all(p.metadata["extraction"] == "native" for p in pages))
        page = Document(page_content="المادة ٣١\nنص", metadata={"source": "act", "page": 0})
        following = Document(page_content="تابع\nArticle 32\nNext", metadata={"source": "act", "page": 1})
        documents = ProcessController.split_articles([page, following])
        self.assertEqual([document.metadata["article"] for document in documents], ["31", "31", "32"])

    def test_reviewed_aviation_scan_and_canonical_evidence(self):
        from helpers.config import Settings

        controller = ProcessController.__new__(ProcessController)
        controller.app_settings = Settings(_env_file="tests/local.env", OCR_ENABLED=True, OCR_MIN_NATIVE_CHARS=0)
        scan, = Path("src/assets/agent-ocr-layer").glob("the-input-ecaa_*.pdf")
        pages = controller.load_pdf(str(scan))
        self.assertEqual([page.metadata["source_pages"] for page in pages], [[11], [12], [23]])
        self.assertTrue(all(page.metadata["extraction"] == "ocr_sidecar" for page in pages))
        self.assertTrue(pages[-1].page_content.startswith("مادة ٦٦"))

        passages = controller.load_jsonl_documents("eval/datasets/egyptian_law_v1/passages.jsonl")
        chunks = controller.process_file_content(passages, chunk_size=1500, overlap_size=100, strategy="legal_article")
        keys = {chunk.metadata["evidence_id"] for chunk in chunks}
        self.assertEqual(keys, {doc.metadata["evidence_id"] for doc in passages})
        self.assertIn("eg-aviation-28-1981:20-bis", keys)

    def test_semantic_cache_isolation_and_reranking(self):
        cache = SemanticCache(capacity=2)
        scope = cache.scope("first", "model", "Article 17 applies before 2025", ["evidence"], "policy")
        cache.put(scope, [1.0, 0.0], "answer")
        self.assertEqual(cache.get(scope, [1.0, 0.01]), "answer")
        for project, query, evidence in [
            ("second", "Article 17 applies before 2025", ["evidence"]),
            ("first", "Article 17 applies after 2025", ["evidence"]),
            ("first", "Article 18 applies before 2025", ["evidence"]),
            ("first", "Article 17 applies before 2025", ["other"]),
        ]:
            self.assertIsNone(cache.get(cache.scope(project, "model", query, evidence, "policy"), [1., 0.]))
        docs = [RetrievedDocumentSchema(text="Article 18", score=1), RetrievedDocumentSchema(text="Article 17", score=0.8)]
        result = asyncio.run(Reranker("legal_reference", None, None, None).rank("Article 17", docs))
        self.assertEqual(result[0].text, "Article 17")
