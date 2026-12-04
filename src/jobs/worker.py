import asyncio

from motor.motor_asyncio import AsyncIOMotorClient
from temporalio.client import Client
from temporalio.worker import Worker

from helpers import get_settings

from .activities import IngestionActivities
from .workflows import ProcessUpload


async def main():
    settings = get_settings()
    if not settings.TEMPORAL_ADDRESS:
        raise ValueError("TEMPORAL_ADDRESS is required")
    client = await Client.connect(settings.TEMPORAL_ADDRESS, namespace=settings.TEMPORAL_NAMESPACE)
    mongo = AsyncIOMotorClient(settings.MONGODB_URL, serverSelectionTimeoutMS=3000)
    try:
        activities = IngestionActivities(mongo[settings.MONGODB_DATABASE])
        worker = Worker(
            client, task_queue=settings.TEMPORAL_TASK_QUEUE,
            workflows=[ProcessUpload], activities=[activities.process_upload], max_concurrent_activities=4,
        )
        await worker.run()
    finally:
        mongo.close()


if __name__ == "__main__":
    asyncio.run(main())
