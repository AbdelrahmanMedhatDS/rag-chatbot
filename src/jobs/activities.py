import asyncio
import hashlib
import uuid

from bson import ObjectId
from pymongo import UpdateOne
from temporalio import activity
from temporalio.exceptions import ApplicationError

from controllers import NLPController, ProcessController
from models import AssetModel, ChunkModel, ProjectModel
from schemas import ChunkSchema, ProjectSchema

from .checkpoints import ProcessingReceipts
from .progress import heartbeat_while
from .workflows import ProcessJob


class IngestionActivities:
    def __init__(self, db, indexing: NLPController | None = None):
        self.db = db
        self.indexing = indexing
        self.receipts = ProcessingReceipts(db)

    @activity.defn
    async def process_upload(self, job: ProcessJob) -> int:
        info = activity.info()
        receipt_key = f"{info.workflow_run_id}:{info.activity_id}"
        if info.attempt > 1:
            processed = await self.receipts.lookup(receipt_key)
            if processed is not None:
                return processed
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
            chunks = await heartbeat_while(asyncio.to_thread(extract), "extracting")
        except (OSError, ValueError, RuntimeError) as error:
            raise ApplicationError("Document could not be processed", non_retryable=True) from error
        if not chunks:
            raise ApplicationError("Document contains no extractable text", non_retryable=True)

        collection = (await ChunkModel.create_instance(self.db)).db_collection
        workflow_id = info.workflow_id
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
                await self.receipts.save(receipt_key, len(chunks), transaction)

            await heartbeat_while(session.with_transaction(save), "saving_chunks")
        return len(chunks)

    @activity.defn
    async def index_batch(self, project_id: str) -> int:
        if self.indexing is None:
            raise ApplicationError("Embedding provider is disabled", non_retryable=True)
        record = await ProjectModel(self.db).db_collection.find_one({"project_id": project_id})
        if record is None:
            raise ApplicationError("Unknown project", non_retryable=True)
        project = ProjectSchema(**record)
        model = ChunkModel(self.db)
        info = activity.info()
        owner = f"{info.workflow_run_id}:{info.activity_id}"
        completed = 0
        pending = []
        if info.attempt > 1:
            previous = await model.db_collection.find({
                "chunk_project_id": project.id, "chunk_processing_owner": owner,
            }).to_list(length=50)
            completed = sum(bool(chunk.get("chunk_is_indexed")) for chunk in previous)
            pending = [ChunkSchema(**chunk) for chunk in previous if not chunk.get("chunk_is_indexed")]
        if not pending and not completed:
            pending = await model.get_and_lock_unindexed_chunks(project.id, owner=owner, lock_timeout_minutes=20)
        if not pending:
            return completed
        ids = [chunk.id for chunk in pending]
        vectors = [str(uuid.uuid5(uuid.NAMESPACE_OID, str(chunk_id))) for chunk_id in ids]
        if not await asyncio.to_thread(self.indexing.index_into_vector_db, project, pending, vectors):
            raise ApplicationError("Vector write failed")
        acknowledged = await model.mark_chunks_indexed(ids, owner=owner)
        if acknowledged != len(ids):
            raise ApplicationError("Indexing claim changed before acknowledgement")
        return completed + acknowledged
