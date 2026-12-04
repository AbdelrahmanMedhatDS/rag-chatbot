import asyncio
import hashlib

from bson import ObjectId
from pymongo import UpdateOne
from temporalio import activity
from temporalio.exceptions import ApplicationError

from controllers import ProcessController
from models import AssetModel, ChunkModel, ProjectModel
from schemas import ChunkSchema

from .workflows import ProcessJob


class IngestionActivities:
    def __init__(self, db):
        self.db = db

    @activity.defn
    async def process_upload(self, job: ProcessJob) -> int:
        project = await ProjectModel(self.db).db_collection.find_one({"project_id": job.project_id})
        if project is None:
            raise ApplicationError("Unknown project", non_retryable=True)
        asset = await AssetModel(self.db).get_asset_record_from_db(project["_id"], job.file_id)
        if asset is None or str(asset.id) != job.asset_id:
            raise ApplicationError("Unknown asset", non_retryable=True)

        def extract():
            processor = ProcessController(job.project_id)
            documents = processor.get_file_content(job.file_id)
            return processor.process_file_content(documents, job.chunk_size, job.overlap_size) if documents else []

        try:
            chunks = await asyncio.to_thread(extract)
        except (OSError, ValueError, RuntimeError) as error:
            raise ApplicationError("Document could not be processed", non_retryable=True) from error
        if not chunks:
            raise ApplicationError("Document contains no extractable text", non_retryable=True)

        collection = (await ChunkModel.create_instance(self.db)).db_collection
        workflow_id = activity.info().workflow_id
        operations = []
        for position, chunk in enumerate(chunks, start=1):
            digest = hashlib.sha256(f"{workflow_id}:{position}".encode()).digest()
            chunk_id = ObjectId(digest[:12])
            record = ChunkSchema(
                chunk_text=chunk.page_content, chunk_metadata=chunk.metadata, chunk_order=position,
                chunk_project_id=project["_id"], chunk_asset_id=asset.id, chunk_is_indexed=False,
            ).model_dump(exclude_unset=True, by_alias=True)
            operations.append(UpdateOne({"_id": chunk_id}, {"$setOnInsert": record}, upsert=True))

        async with await self.db.client.start_session() as session:
            async def save(transaction):
                await collection.bulk_write(operations, ordered=False, session=transaction)

            await session.with_transaction(save)
        return len(chunks)
