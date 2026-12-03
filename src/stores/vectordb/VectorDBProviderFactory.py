from controllers import BaseController

from .providers import QdrantDBProvider
from .VectorDBEnums import VectorDBEnums


class VectorDBProviderFactory:
    def __init__(self, config):
        self.config = config

    def create(self, provider: str):
        if provider == VectorDBEnums.QDRANT.value:
            path = None
            if not self.config.QDRANT_URL:
                path = BaseController().get_database_path(self.config.VECTOR_DB_PATH)
            return QdrantDBProvider(
                db_path=path,
                distance_method=self.config.VECTOR_DB_DISTANCE_METHOD or "cosine",
                url=self.config.QDRANT_URL,
                api_key=self.config.QDRANT_API_KEY,
            )
        raise ValueError(f"Unsupported vector database backend: {provider}")
