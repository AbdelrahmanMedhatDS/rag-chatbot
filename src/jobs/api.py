import asyncio
import hashlib
import json
from dataclasses import asdict
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from temporalio.client import Client, WorkflowExecutionStatus
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.service import RPCError, RPCStatusCode

from helpers.collections import allow_reserved_writes, is_reserved_project_id
from helpers.config import get_settings
from models import AssetModel, ProjectModel
from schemas.requests.data_schema import ChunkStrategy

from .progress import public_progress
from .workflows import IndexJob, IndexProject, ProcessJob, ProcessUpload

jobs_router = APIRouter(prefix="/api/v1", tags=["ingestion jobs"])
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]


class ProcessJobRequest(BaseModel):
    file_id: str = Field(min_length=1, max_length=255)
    chunk_size: int = Field(default=100, gt=0, le=8000)
    overlap_size: int = Field(default=20, ge=0)
    chunk_strategy: ChunkStrategy = "recursive"

    @model_validator(mode="after")
    def check_overlap(self):
        if self.overlap_size >= self.chunk_size:
            raise ValueError("overlap_size must be smaller than chunk_size")
        return self


async def temporal_client(request: Request):
    settings = get_settings()
    if not settings.TEMPORAL_ADDRESS:
        raise HTTPException(503, "Temporal jobs are disabled")
    async with request.app.temporal_lock:
        if request.app.temporal_client is None:
            try:
                request.app.temporal_client = await asyncio.wait_for(
                    Client.connect(settings.TEMPORAL_ADDRESS, namespace=settings.TEMPORAL_NAMESPACE), timeout=5
                )
            except (RuntimeError, TimeoutError, RPCError) as error:
                raise HTTPException(503, "Temporal service is unavailable") from error
    return request.app.temporal_client


def job_prefix(project_id: str) -> str:
    return hashlib.sha256(project_id.encode()).hexdigest() + "-"


async def submit(request: Request, project_id: str, key: str, kind: str, workflow, job):
    if is_reserved_project_id(project_id) and not allow_reserved_writes():
        raise HTTPException(403, "Project is reserved")
    identifier = job_prefix(project_id) + hashlib.sha256(f"{kind}:{key}".encode()).hexdigest()
    inputs = {name: value for name, value in asdict(job).items() if value is not None}
    fingerprint = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
    client = await temporal_client(request)
    try:
        try:
            await client.start_workflow(
                workflow, job, id=identifier, task_queue=get_settings().TEMPORAL_TASK_QUEUE,
                id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
                memo={"fingerprint": fingerprint},
                rpc_timeout=timedelta(seconds=5),
            )
        except WorkflowAlreadyStartedError:
            description = await client.get_workflow_handle(identifier).describe(rpc_timeout=timedelta(seconds=5))
            if await description.memo_value("fingerprint") != fingerprint:
                raise HTTPException(409, "Idempotency-Key was already used for different inputs")
    except RPCError as error:
        raise HTTPException(503, "Temporal service is unavailable") from error
    return {"job_id": identifier, "status_url": str(request.url_for("get_job", project_id=project_id, job_id=identifier))}


@jobs_router.post("/nlp/index/push/{project_id}/jobs", status_code=202)
async def enqueue_indexing(request: Request, project_id: str, idempotency_key: IdempotencyKey):
    if request.app.embedding_client is None:
        raise HTTPException(503, "Embedding provider is disabled")
    if not await ProjectModel(request.app.db_client).db_collection.find_one({"project_id": project_id}, {"_id": 1}):
        raise HTTPException(404, "Unknown project")
    return await submit(request, project_id, idempotency_key, "index", IndexProject.run, IndexJob(project_id))


@jobs_router.post("/data/process/{project_id}/jobs", status_code=202)
async def enqueue_processing(request: Request, project_id: str, body: ProcessJobRequest, idempotency_key: IdempotencyKey):
    if is_reserved_project_id(project_id) and not allow_reserved_writes():
        raise HTTPException(403, "Project is reserved")
    project = await ProjectModel(request.app.db_client).db_collection.find_one({"project_id": project_id})
    asset = None if project is None else await AssetModel(request.app.db_client).get_asset_record_from_db(
        project["_id"], body.file_id
    )
    if asset is None:
        raise HTTPException(404, "Unknown asset")
    return await submit(request, project_id, idempotency_key, "process", ProcessUpload.run, ProcessJob(
        project_id, str(asset.id), body.file_id, body.chunk_size, body.overlap_size, body.chunk_strategy
    ))


@jobs_router.get("/data/jobs/{project_id}/{job_id}", name="get_job")
async def get_job(request: Request, project_id: str, job_id: str):
    if not job_id.startswith(job_prefix(project_id)):
        raise HTTPException(404, "Unknown job")
    client = await temporal_client(request)
    handle = client.get_workflow_handle(job_id)
    try:
        description = await handle.describe(rpc_timeout=timedelta(seconds=5))
        status = description.status
        result = {"job_id": job_id, "status": status.name.lower()}
        if status == WorkflowExecutionStatus.COMPLETED:
            result["processed_items"] = await handle.result(rpc_timeout=timedelta(seconds=5))
        elif status == WorkflowExecutionStatus.RUNNING:
            result["progress"] = await public_progress(description, client.data_converter)
        elif status == WorkflowExecutionStatus.FAILED:
            result["error"] = "Job failed. Review the worker logs."
        return result
    except RPCError as error:
        if error.status == RPCStatusCode.NOT_FOUND:
            raise HTTPException(404, "Unknown job") from error
        raise HTTPException(503, "Temporal service is unavailable") from error
