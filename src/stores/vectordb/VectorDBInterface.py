import asyncio
from abc import ABC, abstractmethod
from typing import List, Optional, Any
from schemas import RetrievedDocumentSchema

class VectorDBInterface(ABC):

    @abstractmethod
    def connect(self):
        pass

    @abstractmethod
    def disconnect(self):
        pass

    @abstractmethod
    def is_collection_existed(self, collection_name: str) -> bool:
        pass

    @abstractmethod
    def list_all_collections(self) -> List:
        pass

    @abstractmethod
    def get_collection_info(self, collection_name: str) -> dict:
        pass

    @abstractmethod
    def delete_collection(self, collection_name: str):
        pass

    @abstractmethod
    def create_collection(self, collection_name: str, 
                                embedding_size: int,
                                do_reset: bool = False):
        pass

    @abstractmethod
    def insert_one(self, collection_name: str, text: str, vector: list,
                         metadata: dict = None, 
                         record_id: str = None):
        pass

    @abstractmethod
    def insert_many(self, collection_name: str, texts: list, 
                          vectors: list, metadata: list = None, 
                          record_ids: list = None, batch_size: int = 50):
        pass

    @abstractmethod
    def search_by_vector(self, collection_name: str, vector: list, limit: int) -> List[RetrievedDocumentSchema]:
        pass

    @abstractmethod
    def search_by_vector_multi_collection(self, collection_names: List[str], vector: list, limit: int) -> List[RetrievedDocumentSchema]:
        pass

    async def search_by_vector_async(self, collection_name: str, vector: list, limit: int) -> List[RetrievedDocumentSchema]:
        return await asyncio.to_thread(self.search_by_vector, collection_name, vector, limit)

    async def search_by_vector_multi_collection_async(self, collection_names: List[str], vector: list, limit: int) -> List[RetrievedDocumentSchema]:
        return await asyncio.to_thread(self.search_by_vector_multi_collection, collection_names, vector, limit)

    @abstractmethod
    def scroll_collection(
        self,
        collection_name: str,
        limit: int = 50,
        offset: Optional[Any] = None,
        with_payload: bool = True,
        with_vectors: bool = False,
    ):
        pass
    