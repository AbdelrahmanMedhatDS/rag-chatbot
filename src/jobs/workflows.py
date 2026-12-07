from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ApplicationError

RETRY = RetryPolicy(initial_interval=timedelta(seconds=2), maximum_attempts=4)


@dataclass
class ProcessJob:
    project_id: str
    asset_id: str
    file_id: str
    chunk_size: int
    overlap_size: int
    chunk_strategy: str = "recursive"


@workflow.defn
class ProcessUpload:
    @workflow.run
    async def run(self, job: ProcessJob) -> int:
        heartbeat = timedelta(seconds=30) if workflow.patched("process-activity-heartbeats") else None
        return await workflow.execute_activity(
            "process_upload", job, result_type=int,
            start_to_close_timeout=timedelta(minutes=5),
            schedule_to_close_timeout=timedelta(minutes=25), heartbeat_timeout=heartbeat,
            retry_policy=RETRY,
        )


@dataclass
class IndexJob:
    project_id: str
    total: int = 0
    cutoff: datetime | None = None


@dataclass
class IndexBatch:
    project_id: str
    cutoff: datetime


@dataclass
class BatchOutcome:
    indexed: int = 0
    remaining_claimed: bool = False


@workflow.defn
class IndexProject:
    @workflow.run
    async def run(self, job: IndexJob) -> int:
        if workflow.patched("index-stable-snapshot-and-recovery"):
            return await self.run_snapshot(job)
        return await self.run_legacy(job)

    async def run_legacy(self, job: IndexJob) -> int:
        total = job.total
        for _ in range(100):
            count = await workflow.execute_activity(
                "index_batch", job.project_id, result_type=int,
                start_to_close_timeout=timedelta(minutes=3),
                schedule_to_close_timeout=timedelta(minutes=15), retry_policy=RETRY,
            )
            if not count:
                return total
            total += count
        workflow.continue_as_new(replace(job, total=total))

    async def run_snapshot(self, job: IndexJob) -> int:
        cutoff = job.cutoff or workflow.now()
        total = job.total
        delay = 5
        blocked_since = None
        for _ in range(100):
            result = await workflow.execute_activity(
                "index_snapshot_batch", IndexBatch(job.project_id, cutoff), result_type=BatchOutcome,
                start_to_close_timeout=timedelta(minutes=3), heartbeat_timeout=timedelta(seconds=30),
                schedule_to_close_timeout=timedelta(minutes=15), retry_policy=RETRY,
            )
            if result.indexed:
                total += result.indexed
                delay, blocked_since = 5, None
            elif not result.remaining_claimed:
                return total
            else:
                blocked_since = blocked_since or workflow.now()
                if workflow.now() - blocked_since >= timedelta(minutes=25):
                    raise ApplicationError("Index snapshot still contains claimed chunks", non_retryable=True)
                await workflow.sleep(delay)
                delay = min(delay * 2, 60)
        workflow.continue_as_new(replace(job, total=total, cutoff=cutoff))
