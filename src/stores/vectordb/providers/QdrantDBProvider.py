from qdrant_client import models, QdrantClient # type: ignore
from qdrant_client.http.exceptions import UnexpectedResponse
from ..VectorDBInterface import VectorDBInterface
from ..VectorDBEnums import DistanceMethodEnums
import logging
import asyncio
from schemas import RetrievedDocumentSchema
from typing import List, Optional, Any, Tuple

class QdrantDBProvider(VectorDBInterface):

    def __init__(self, db_path: str | None, distance_method: str, url: str | None = None, api_key: str | None = None):

        self.client = None
        self.db_path = db_path
        self.url = url
        self.api_key = api_key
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
            config = self.client.get_collection(collection_name).config.params.vectors
            return isinstance(config, models.VectorParams) and (
                config.size == embedding_size and config.distance == self.distance_method
            )
        return self.client.create_collection(
            collection_name=collection_name,
            vectors_config=models.VectorParams(size=embedding_size, distance=self.distance_method),
        )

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

    def search_by_vector(self, collection_name: str, vector: list, limit: int = 5):

        results = self.client.query_points(
            collection_name=collection_name, query=vector, limit=limit, with_payload=True
        ).points

        if not results or len(results) == 0:
            self.logger.warning(f"No results found for collection: {collection_name}")
            return None
        

        return [
            RetrievedDocumentSchema(**{
                "text" : result.payload["text"],
                "score" : result.score
            })
            for result in results
        ]

    def search_by_vector_multi_collection(self, collection_names: List[str], vector: list, limit: int = 5):
        if not collection_names or len(collection_names) == 0:
            return None

        all_results: List[RetrievedDocumentSchema] = []

        for collection_name in collection_names:
            if not self.is_collection_existed(collection_name=collection_name):
                self.logger.warning(f"Collection not found: {collection_name}")
                continue

            collection_results = self.search_by_vector(
                collection_name=collection_name,
                vector=vector,
                limit=limit
            )

            if collection_results:
                all_results.extend(collection_results)

        if len(all_results) == 0:
            return None

        all_results.sort(key=lambda item: item.score, reverse=True)
        return all_results[:limit]

    async def search_by_vector_async(self, collection_name: str, vector: list, limit: int = 5):
        return await asyncio.to_thread(
            self.search_by_vector,
            collection_name,
            vector,
            limit
        )

    async def search_by_vector_multi_collection_async(self, collection_names: List[str], vector: list, limit: int = 5):
        if not collection_names or len(collection_names) == 0:
            return None

        tasks = []

        for collection_name in collection_names:
            if not self.is_collection_existed(collection_name=collection_name):
                self.logger.warning(f"Collection not found: {collection_name}")
                continue

            tasks.append(
                self.search_by_vector_async(
                    collection_name=collection_name,
                    vector=vector,
                    limit=limit
                )
            )

        if len(tasks) == 0:
            return None

        results = await asyncio.gather(*tasks)

        all_results: List[RetrievedDocumentSchema] = []
        for collection_results in results:
            if collection_results:
                all_results.extend(collection_results)

        if len(all_results) == 0:
            return None

        all_results.sort(key=lambda item: item.score, reverse=True)
        return all_results[:limit]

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
