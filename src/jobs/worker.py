import asyncio

from motor.motor_asyncio import AsyncIOMotorClient
from temporalio.client import Client
from temporalio.worker import Worker

from controllers import NLPController
from helpers.config import get_settings
from models import ChunkModel
from stores.llm.LLMProviderFactory import LLMProviderFactory
from stores.vectordb.VectorDBProviderFactory import VectorDBProviderFactory

from .activities import IngestionActivities
from .workflows import IndexProject, ProcessUpload


async def main():
    settings = get_settings()
    if not settings.TEMPORAL_ADDRESS:
        raise ValueError("TEMPORAL_ADDRESS is required")
    client = await Client.connect(settings.TEMPORAL_ADDRESS, namespace=settings.TEMPORAL_NAMESPACE)
    mongo = AsyncIOMotorClient(settings.MONGODB_URL, serverSelectionTimeoutMS=3000)
    vectors = None
    try:
        indexing = None
        if settings.EMBEDDING_ENABLED:
            if not settings.QDRANT_URL and settings.VECTOR_DB_BACKEND == "QDRANT":
                raise ValueError("Indexing workers require server-backed Qdrant")
            vectors = VectorDBProviderFactory(settings).create(settings.VECTOR_DB_BACKEND)
            vectors.connect()
            embedder = LLMProviderFactory(settings).create(settings.EMBEDDING_BACKEND)
            embedder.set_embedding_model(settings.EMBEDDING_MODEL_ID, settings.EMBEDDING_MODEL_SIZE)
            indexing = NLPController(vectors, None, embedder, None)
        db = mongo[settings.MONGODB_DATABASE]
        if indexing is not None:
            await ChunkModel(db).db_collection.create_index(
                [("chunk_project_id", 1), ("chunk_processing_owner", 1)],
                name="chunk_index_claim_owner",
                partialFilterExpression={"chunk_processing_owner": {"$exists": True}},
            )
        activities = IngestionActivities(db, indexing)
        await activities.receipts.initialize()
        worker = Worker(
            client, task_queue=settings.TEMPORAL_TASK_QUEUE,
            workflows=[ProcessUpload, IndexProject],
            activities=[activities.process_upload, activities.index_batch, activities.index_snapshot_batch],
            max_concurrent_activities=4,
        )
        await worker.run()
    finally:
        if vectors is not None:
            vectors.disconnect()
        mongo.close()


if __name__ == "__main__":
    asyncio.run(main())
