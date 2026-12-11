from controllers import BaseController

from .providers import QdrantDBProvider
from .VectorDBEnums import VectorDBEnums


class VectorDBProviderFactory:
    def __init__(self, config):
        self.config = config

    def create(self, provider: str):
        if provider == VectorDBEnums.QDRANT.value:
            if self.config.RETRIEVAL_MODE == "hybrid" and not self.config.QDRANT_URL:
                raise ValueError("Hybrid retrieval requires server-backed Qdrant")
            path = None
            if not self.config.QDRANT_URL:
                path = BaseController().get_database_path(self.config.VECTOR_DB_PATH)
            return QdrantDBProvider(
                db_path=path,
                distance_method=self.config.VECTOR_DB_DISTANCE_METHOD or "cosine",
                url=self.config.QDRANT_URL,
                api_key=self.config.QDRANT_API_KEY,
                hybrid=self.config.RETRIEVAL_MODE == "hybrid",
            )
        if self.config.RETRIEVAL_MODE == "hybrid":
            raise ValueError("Hybrid retrieval requires server-backed Qdrant")
        if provider == VectorDBEnums.PGVECTOR.value:
            from .providers.PgVectorDBProvider import PgVectorDBProvider

            return PgVectorDBProvider(self.config.PGVECTOR_DSN, self.config.VECTOR_DB_DISTANCE_METHOD or "cosine")
        if provider == VectorDBEnums.PINECONE.value:
            from .providers.PineconeDBProvider import PineconeDBProvider

            return PineconeDBProvider(
                self.config.PINECONE_INDEX, self.config.PINECONE_API_KEY,
                self.config.VECTOR_DB_DISTANCE_METHOD or "cosine",
            )
        raise ValueError(f"Unsupported vector database backend: {provider}")
