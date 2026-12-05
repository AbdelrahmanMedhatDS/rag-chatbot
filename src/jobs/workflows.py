from dataclasses import dataclass, replace
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

RETRY = RetryPolicy(initial_interval=timedelta(seconds=2), maximum_attempts=4)


@dataclass
class ProcessJob:
    project_id: str
    asset_id: str
    file_id: str
    chunk_size: int
    overlap_size: int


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


@workflow.defn
class IndexProject:
    @workflow.run
    async def run(self, job: IndexJob) -> int:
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
