from qdrant_client import models, QdrantClient
from qdrant_client.http.exceptions import UnexpectedResponse
from ..VectorDBInterface import VectorDBInterface
from ..VectorDBEnums import DistanceMethodEnums
import logging
import asyncio
from schemas import RetrievedDocumentSchema
from typing import List, Optional, Any, Tuple

class QdrantDBProvider(VectorDBInterface):

    def __init__(self, db_path: str | None, distance_method: str, url: str | None = None, api_key: str | None = None, hybrid: bool = False):

        self.client = None
        self.db_path = db_path
        self.url = url
        self.api_key = api_key
        self.hybrid = hybrid
        self.distance_method = None

        if distance_method == DistanceMethodEnums.COSINE.value:
            self.distance_method = models.Distance.COSINE
        elif distance_method == DistanceMethodEnums.DOT.value:
            self.distance_method = models.Distance.DOT

        self.logger = logging.getLogger(__name__)

    def connect(self):
        self.client = (QdrantClient(url=self.url, api_key=self.api_key, timeout=5)
                       if self.url else QdrantClient(path=self.db_path))

    def disconnect(self):
        if self.client is not None:
            self.client.close()
        self.client = None

    def is_collection_existed(self, collection_name: str) -> bool:
        return self.client.collection_exists(collection_name=collection_name)
    
    def list_all_collections(self) -> List:
        return self.client.get_collections()
    
    def get_collection_info(self, collection_name: str) -> dict:
        return self.client.get_collection(collection_name=collection_name)
    
    def delete_collection(self, collection_name: str):
        if self.is_collection_existed(collection_name):
            return self.client.delete_collection(collection_name=collection_name)
        
    def create_collection(self, collection_name: str, embedding_size: int, do_reset: bool = False):
        exists = self.is_collection_existed(collection_name)
        if exists and do_reset:
            if not self.delete_collection(collection_name):
                return False
            exists = False
        if exists:
            info = self.client.get_collection(collection_name)
            config = info.config.params.vectors
            if not isinstance(config, models.VectorParams) or config.size != embedding_size or config.distance != self.distance_method:
                return False
            if self.hybrid and "text" not in info.payload_schema:
                self.prepare_hybrid(collection_name)
            return True
        created = self.client.create_collection(
            collection_name=collection_name,
            vectors_config=models.VectorParams(size=embedding_size, distance=self.distance_method),
        )
        if created and self.hybrid:
            self.prepare_hybrid(collection_name)
        return created

    def prepare_hybrid(self, collection_name: str):
        if not self.url:
            raise ValueError("BM25 requires server-backed Qdrant")
        result = self.client.create_payload_index(
            collection_name, field_name="text",
            field_schema=models.TextIndexParams(type="text", tokenizer="multilingual", lowercase=True, scoring=True),
            wait=True,
        )
        if result.status != models.UpdateStatus.COMPLETED:
            raise RuntimeError("BM25 payload index was not acknowledged")

    def insert_one(self, collection_name, text, vector, metadata=None, record_id=None):
        ids = [record_id] if record_id is not None else None
        return self.insert_many(collection_name, [text], [vector], [metadata], ids)

    def insert_many(self, collection_name, texts, vectors, metadata=None, record_ids=None, batch_size=50):
        if metadata is None:
            metadata = [None] * len(texts)
        if record_ids is None:
            record_ids = list(range(len(texts)))
        if not len(texts) == len(vectors) == len(metadata) == len(record_ids):
            return False

        for start in range(0, len(texts), batch_size):
            end = start + batch_size
            points = [
                models.PointStruct(id=record_id, vector=vector, payload={"text": text, "metadata": meta})
                for record_id, vector, text, meta in zip(
                    record_ids[start:end], vectors[start:end], texts[start:end], metadata[start:end]
                )
            ]
            result = self.client.upsert(collection_name, points=points, wait=True)
            if result.status != models.UpdateStatus.COMPLETED:
                return False
        return True

    def _query(self, collection_name, limit, **options):
        try:
            results = self.client.query_points(collection_name, limit=limit, with_payload=True, **options).points
        except UnexpectedResponse as error:
            if error.status_code != 404:
                raise
            return []
        except ValueError:
            if self.url or self.is_collection_existed(collection_name):
                raise
            return []
        return [
            RetrievedDocumentSchema(
                id=str(result.id), collection=collection_name, score=result.score,
                text=result.payload["text"], metadata=result.payload.get("metadata"),
            )
            for result in results if result.payload and "text" in result.payload
        ]

    def search_by_vector(self, collection_name, vector, limit=5):
        return self._query(collection_name, limit, query=vector)

    def search_by_vector_multi_collection(self, collection_names, vector, limit=5):
        groups = [self.search_by_vector(name, vector, limit) for name in collection_names]
        return self._merge(groups, limit)

    async def search_by_vector_async(self, collection_name, vector, limit=5):
        return await asyncio.to_thread(self.search_by_vector, collection_name, vector, limit)

    async def search_by_vector_multi_collection_async(self, collection_names, vector, limit=5):
        groups = await asyncio.gather(*(
            self.search_by_vector_async(name, vector, limit) for name in collection_names
        ))
        return self._merge(groups, limit)

    async def search_hybrid(self, collection_names, text, vector, limit):
        depth = min(100, max(20, limit * 3))
        prefetch = [
            models.Prefetch(query=vector, limit=depth),
            models.Prefetch(query=models.TextQuery(text=text), using="text", limit=depth),
        ]
        groups = await asyncio.gather(*(
            asyncio.to_thread(self._query, name, limit, query=models.RrfQuery(rrf=models.Rrf(k=60)), prefetch=prefetch)
            for name in collection_names
        ))
        return self._merge(groups, limit)

    @staticmethod
    def _merge(groups, limit):
        results = [result for group in groups for result in group]
        return sorted(results, key=lambda item: (-item.score, item.collection, item.id))[:limit]

    def matching_written_vectors(self, collection_name, expected):
        try:
            points = self.client.retrieve(collection_name, ids=list(expected), with_payload=True, with_vectors=False)
        except UnexpectedResponse as error:
            if error.status_code != 404:
                raise
            return set()
        return {
            str(point.id) for point in points
            if ((point.payload or {}).get("metadata") or {}).get("rag_embedding_fingerprint") == expected.get(str(point.id))
        }

    def scroll_collection(
        self,
        collection_name: str,
        limit: int = 50,
        offset: Optional[Any] = None,
        with_payload: bool = True,
        with_vectors: bool = False,
    ) -> Tuple[List[models.Record], Optional[Any]]:
        if not self.is_collection_existed(collection_name=collection_name):
            self.logger.warning(f"Collection not found: {collection_name}")
            return [], None

        try:
            points, next_offset = self.client.scroll(
                collection_name=collection_name,
                limit=limit,
                offset=offset,
                with_payload=with_payload,
                with_vectors=with_vectors,
            )
        except Exception as e:
            self.logger.error(f"Error while scrolling collection {collection_name}: {e}")
            return [], None

        return points, next_offset
