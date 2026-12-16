import time
from uuid import uuid4

import httpx
import pymupdf

from stores.vectordb.providers.PgVectorDBProvider import PgVectorDBProvider
from stores.vectordb.providers.QdrantDBProvider import QdrantDBProvider


def scanned_pdf():
    with pymupdf.open() as native, pymupdf.open() as scanned:
        page = native.new_page()
        page.insert_text((50, 80), "Article 17 Notice period is thirty days.", fontsize=22)
        target = scanned.new_page()
        target.insert_image(target.rect, pixmap=page.get_pixmap(dpi=180))
        return scanned.tobytes(deflate=True)


def wait_for_job(client, url):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        job = client.get(url).raise_for_status().json()
        if job["status"] == "completed":
            assert job["processed_items"] > 0, job
            return
        assert job["status"] == "running", job
        time.sleep(1)
    raise TimeoutError(url)


def test_http():
    project = "review" + uuid4().hex
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=10) as client:
        client.get("/api/v1/").raise_for_status()
        for filename, value, mime in [
            ("article.txt", b"Article 17 Notice period is thirty days.", "text/plain"),
            ("article.pdf", scanned_pdf(), "application/pdf"),
            ("legal.jsonl", b'{"legal_basis":"Article 17 requires written notice."}', "application/x-ndjson"),
        ]:
            uploaded = client.post(f"/api/v1/data/upload/{project}", files={"file": (filename, value, mime)})
            assert uploaded.is_success, f"{filename}: HTTP {uploaded.status_code} {uploaded.text}"
            file_id = uploaded.json()["file_id"]
            endpoint = f"/api/v1/data/process/{project}/jobs"
            headers = {"Idempotency-Key": filename}
            body = {"file_id": file_id, "chunk_strategy": "legal_article"}
            first = client.post(endpoint, json=body, headers=headers).raise_for_status().json()
            duplicate = client.post(endpoint, json=body, headers=headers).raise_for_status().json()
            assert first["job_id"] == duplicate["job_id"]
            assert client.post(endpoint, json={**body, "chunk_size": 90}, headers=headers).status_code == 409
            wait_for_job(client, first["status_url"])
        assert client.post(f"/api/v1/nlp/index/push/{project}/jobs", headers={"Idempotency-Key": "index"}).status_code == 503


def test_store(provider, name, hybrid=False):
    provider.connect()
    try:
        assert provider.create_collection(name, 3)
        first, second = str(uuid4()), str(uuid4())
        assert provider.insert_many(name, ["Article 17", "Mixed documents"], [[1., 0., 0.], [0., 1., 0.]], record_ids=[first, second])
        assert provider.insert_many(name, ["Article 17"], [[1., 0., 0.]], record_ids=[first])
        assert provider.get_collection_info(name).points_count == 2
        assert provider.search_by_vector(name, [1., 0., 0.])[0].id == first
        page, offset = provider.scroll_collection(name, limit=1, with_vectors=True)
        assert len(page) == 1 and offset is not None
        next_page, _ = provider.scroll_collection(name, limit=1, offset=offset)
        assert next_page[0].id != page[0].id
        if hybrid:
            import asyncio
            assert asyncio.run(provider.search_hybrid([name], "Article 17", [1., 0., 0.], 2))[0].id == first
    finally:
        provider.delete_collection(name)
        provider.disconnect()


if __name__ == "__main__":
    test_http()
    test_store(QdrantDBProvider(None, "cosine", "http://qdrant:6333", hybrid=True), "review_" + uuid4().hex, True)
    test_store(PgVectorDBProvider("postgresql://reviewer:reviewer@postgres:5432/reviewer"), "review_" + uuid4().hex)
    print("Reviewer checks passed")
