import json
import logging
import os
from pathlib import Path
from typing import List, Tuple
from .base_controller import BaseController
from .project_controller import ProjectController
from langchain_community.document_loaders import TextLoader # type: ignore
import pymupdf
from langchain_core.documents import Document # type: ignore
from enums import ProcessingEnum
from helpers.legal_text import ARTICLE_HEADING, normalize_digits
from helpers.ocr_sidecar import reviewed_pages
from langchain_text_splitters import RecursiveCharacterTextSplitter # type: ignore

class ProcessController(BaseController):

    def __init__(self, project_id:str):
        super().__init__()
        self.project_id= project_id
        self.project_path = ProjectController().get_project_path(project_id=project_id)

    
    def get_file_content(self, file_id: str):
        file_path = os.path.realpath(os.path.join(self.project_path, file_id))
        if os.path.dirname(file_path) != self.project_path or not os.path.isfile(file_path):
            return None
        extension = os.path.splitext(file_id)[-1].lower()
        if extension == ProcessingEnum.JSONL.value:
            return self.load_jsonl_documents(file_path)
        if extension == ProcessingEnum.TXT.value:
            return TextLoader(file_path, encoding="utf-8").load()
        if extension == ProcessingEnum.PDF.value:
            return self.load_pdf(file_path)
        return None

    def load_pdf(self, file_path: str) -> list[Document]:
        settings = self.app_settings
        pages = []
        ocr_pages = 0
        with pymupdf.open(file_path) as pdf:
            if pdf.needs_pass:
                raise ValueError("Encrypted PDF")
            source, approved = reviewed_pages(Path(file_path), len(pdf)) if settings.OCR_ENABLED else ({}, {})
            for page in pdf:
                if page.number in approved:
                    pages.append(Document(page_content=approved[page.number], metadata={
                        **source, "source": os.path.basename(file_path), "page": page.number,
                        "source_pages": [page.number + 1], "extraction": "ocr_sidecar",
                    }))
                    continue
                text = page.get_text(sort=True).strip()
                extraction = "native"
                if settings.OCR_ENABLED and len(text) < settings.OCR_MIN_NATIVE_CHARS and page.get_image_info():
                    ocr_pages += 1
                    if ocr_pages > settings.OCR_MAX_PAGES:
                        raise ValueError("PDF exceeds the OCR page limit")
                    if page.rect.width * page.rect.height > 2_000_000:
                        raise ValueError("PDF page exceeds the OCR render limit")
                    textpage = page.get_textpage_ocr(
                        language=settings.OCR_LANGUAGES, dpi=200, full=True, tessdata=settings.OCR_TESSDATA,
                    )
                    recognized = page.get_text(textpage=textpage, sort=True).strip()
                    if len(recognized) > len(text):
                        text, extraction = recognized, "ocr"
                if text:
                    pages.append(Document(page_content=text, metadata={
                        "source": os.path.basename(file_path), "page": page.number, "extraction": extraction,
                    }))
        return pages

    def load_jsonl_records(self, file_path: str) -> List[dict]:
        records: List[dict] = []

        if not os.path.exists(file_path):
            return records

        logger = logging.getLogger(__name__)

        with open(file_path, "r", encoding="utf-8") as handle:
            for line_no, raw_line in enumerate(handle, start=1):
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as exc:
                    logger.warning("Skipping JSONL line %s: %s", line_no, exc)
                    continue

                if isinstance(record, dict):
                    records.append(record)
                else:
                    logger.warning("Skipping JSONL line %s: expected object", line_no)

        return records

    def load_jsonl_documents(self, file_path: str) -> List[Document]:
        records = self.load_jsonl_records(file_path=file_path)
        documents: List[Document] = []

        for record in records:
            structured_text = record.get("text")
            structured_metadata = record.get("metadata")
            if isinstance(structured_text, str) and structured_text.strip() and isinstance(structured_metadata, dict):
                documents.append(Document(page_content=structured_text, metadata=structured_metadata))
                continue
            legal_basis = str(record.get("legal_basis") or "").strip()
            instruction = str(record.get("instruction") or "").strip()
            page_content = legal_basis or instruction

            if not page_content:
                page_content = json.dumps(record, ensure_ascii=False)

            documents.append(
                Document(
                    page_content=page_content,
                    metadata=record,
                )
            )

        return documents

    def build_legal_dataset_documents(self, records: List[dict]) -> Tuple[List[Document], List[Document]]:
        law_documents: List[Document] = []
        qa_documents: List[Document] = []

        for record in records:
            instruction = str(record.get("instruction") or "").strip()
            output = str(record.get("output") or "").strip()
            legal_basis = str(record.get("legal_basis") or "").strip()

            article = record.get("article")
            chapter = record.get("chapter")
            question_type = record.get("question_type")

            if legal_basis:
                law_documents.append(
                    Document(
                        page_content=legal_basis,
                        metadata={
                            "question": instruction,
                            "answer": output,
                            "article": article,
                            "chapter": chapter,
                            "type": "law",
                        },
                    )
                )

            qa_text_parts = [part for part in (instruction, output) if part]
            qa_text = "\n\n".join(qa_text_parts).strip()
            if qa_text:
                qa_documents.append(
                    Document(
                        page_content=qa_text,
                        metadata={
                            "question": instruction,
                            "answer": output,
                            "article": article,
                            "chapter": chapter,
                            "question_type": question_type,
                            "type": "qa",
                        },
                    )
                )

        return law_documents, qa_documents
    
    
    def process_file_content(self, docs: list, chunk_size: int = 100, overlap_size: int = 20,
                             strategy: str = "recursive"):

        if strategy == "legal_article":
            docs = self.split_articles(docs)
        # get the splitter obj 
        # text splitter take text while loader return docs:list
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=overlap_size,
            length_function=len,
        )

        file_content_texts = [ # list compreh.
            doc.page_content
            for doc in docs
        ]

        file_content_metadata = [ # list compreh.
            doc.metadata
            for doc in docs
        ]

        chunks = text_splitter.create_documents(
            file_content_texts,
            metadatas=file_content_metadata
        )

        #                        --- OR --- 
        # The splitter is smart enough to handle the list of Documents directly.
        # chunks = text_splitter.split_documents(docs)
        
        return chunks

    @staticmethod
    def split_articles(documents: list[Document]) -> list[Document]:
        segments = []
        previous_page = None
        previous_source = None
        article = None
        for document in documents:
            if document.metadata.get("evidence_id"):
                segments.append(document)
                previous_page = previous_source = article = None
                continue
            source = document.metadata.get("source")
            page = document.metadata.get("page")
            if not isinstance(page, int) or previous_page != page - 1 or source != previous_source:
                article = document.metadata.get("article")
            text = document.page_content
            start = 0
            for match in ARTICLE_HEADING.finditer(text):
                if match.start() > start and text[start:match.start()].strip():
                    metadata = {**document.metadata}
                    if article is not None:
                        metadata["article"] = article
                    segments.append(Document(page_content=text[start:match.start()], metadata=metadata))
                article = normalize_digits(match.group(1))
                start = match.start()
            if text[start:].strip():
                metadata = {**document.metadata}
                if article is not None:
                    metadata["article"] = article
                segments.append(Document(page_content=text[start:], metadata=metadata))
            previous_source, previous_page = source, page
        return segments
