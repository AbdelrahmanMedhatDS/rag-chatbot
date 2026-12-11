import asyncio
import json
from urllib.parse import quote
from uuid import uuid4

import httpx

from schemas import RetrievedDocumentSchema

from ..records import StoredPoint, collection_info, collections_response
from ..VectorDBInterface import VectorDBInterface


class PineconeDBProvider(VectorDBInterface):
    def __init__(self, index, key, distance):
        if not index or not key:
            raise ValueError("PINECONE_INDEX and PINECONE_API_KEY are required")
        self.index = index
        self.key = key
        self.distance = {"dot": "dotproduct", "cosine": "cosine"}[distance]
        self.client = None

    def connect(self):
        self.client = httpx.Client(headers={"Api-Key": self.key, "X-Pinecone-Api-Version": "2025-10"}, timeout=8)
        try:
            response = self.client.get(f"https://api.pinecone.io/indexes/{quote(self.index, safe='')}")
            index = response.raise_for_status().json()
            if "serverless" not in index["spec"] or index["metric"] != self.distance or not index["status"]["ready"]:
                raise ValueError("Pinecone requires a ready serverless index with the configured distance metric")
            self.host = "https://" + index["host"]
            self.dimension = index["dimension"]
        except Exception:
            self.disconnect()
            raise

    def disconnect(self):
        if self.client:
            self.client.close()
            self.client = None

    def _call(self, method, path, missing=False, conflict=False, **options):
        response = self.client.request(method, self.host + path, **options)
        if (missing and response.status_code == 404) or (conflict and response.status_code == 409):
            return None
        response.raise_for_status()
        return response.json() if response.content else {}

    def _namespace(self, name):
        return "/namespaces/" + quote(name, safe="")

    def is_collection_existed(self, collection_name):
        return self._call("GET", self._namespace(collection_name), missing=True) is not None

    def list_all_collections(self):
        names = []
        token = None
        while True:
            result = self._call("GET", "/namespaces", params={"paginationToken": token} if token else {})
            names.extend(entry["name"] for entry in result.get("namespaces", []))
            token = result.get("pagination", {}).get("next")
            if not token:
                return collections_response(names)

    def get_collection_info(self, collection_name):
        result = self._call("GET", self._namespace(collection_name), missing=True)
        return None if result is None else collection_info(self.dimension, int(result.get("record_count", 0)))

    def delete_collection(self, collection_name):
        return self._call("DELETE", self._namespace(collection_name), missing=True) is not None

    def create_collection(self, collection_name, embedding_size, do_reset=False):
        if embedding_size != self.dimension:
            return False
        if do_reset:
            self.delete_collection(collection_name)
            self._call("POST", "/namespaces", json={"name": collection_name})
        return True

    def insert_one(self, collection_name, text, vector, metadata=None, record_id=None):
        return self.insert_many(collection_name, [text], [vector], [metadata], [record_id or str(uuid4())])

    def insert_many(self, collection_name, texts, vectors, metadata=None, record_ids=None, batch_size=50):
        metadata = metadata if metadata is not None else [None] * len(texts)
        record_ids = record_ids if record_ids is not None else [str(uuid4()) for _ in texts]
        if not len(texts) == len(vectors) == len(metadata) == len(record_ids):
            return False

        def send(batch):
            result = self._call("POST", "/vectors/upsert", json={"namespace": collection_name, "vectors": batch})
            return result.get("upsertedCount") == len(batch)

        batch, size = [], 0
        for key, text, vector, meta in zip(record_ids, texts, vectors, metadata):
            payload = {"text": text, "source_json": json.dumps(meta)}
            record = {"id": str(key), "values": vector, "metadata": payload}
            if len(vector) != self.dimension or len(json.dumps(payload).encode()) > 40_000:
                return False
            length = len(json.dumps(record, allow_nan=False).encode())
            if batch and (len(batch) >= batch_size or size + length > 1_900_000):
                if not send(batch):
                    return False
                batch, size = [], 0
            batch.append(record)
            size += length
        return not batch or send(batch)

    def search_by_vector(self, collection_name, vector, limit=5):
        result = self._call("POST", "/query", missing=True, json={
            "namespace": collection_name, "vector": vector, "topK": limit, "includeMetadata": True,
        })
        return [
            RetrievedDocumentSchema(id=item["id"], collection=collection_name, score=item["score"],
                                    text=item["metadata"]["text"], metadata=json.loads(item["metadata"].get("source_json", "null")))
            for item in (result or {}).get("matches", []) if "text" in item.get("metadata", {})
        ]

    def search_by_vector_multi_collection(self, collection_names, vector, limit=5):
        return self._merge([self.search_by_vector(name, vector, limit) for name in collection_names], limit)

    async def search_by_vector_multi_collection_async(self, collection_names, vector, limit=5):
        groups = await asyncio.gather(*(self.search_by_vector_async(name, vector, limit) for name in collection_names))
        return self._merge(groups, limit)

    @staticmethod
    def _merge(groups, limit):
        return sorted((item for group in groups for item in group), key=lambda item: (-item.score, item.id))[:limit]

    def scroll_collection(self, collection_name, limit=50, offset=None, with_payload=True, with_vectors=False):
        params = {"namespace": collection_name, "limit": min(limit, 100)}
        if offset is not None:
            params["paginationToken"] = str(offset)
        page = self._call("GET", "/vectors/list", params=params, missing=True) or {}
        ids = [entry["id"] for entry in page.get("vectors", [])]
        token = page.get("pagination", {}).get("next")
        if not ids or not (with_payload or with_vectors):
            return [StoredPoint(key, None, None) for key in ids], token
        vectors = self._call("GET", "/vectors/fetch", params=[("namespace", collection_name), *[("ids", key) for key in ids]])
        points = []
        for key in ids:
            record = vectors.get("vectors", {}).get(key)
            if record is None:
                continue
            metadata = record.get("metadata", {})
            payload = {"text": metadata.get("text"), "metadata": json.loads(metadata.get("source_json", "null"))}
            points.append(StoredPoint(key, payload if with_payload else None, record.get("values") if with_vectors else None))
        return points, token
