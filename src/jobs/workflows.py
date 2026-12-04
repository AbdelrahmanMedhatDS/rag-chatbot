from dataclasses import dataclass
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
        return await workflow.execute_activity(
            "process_upload", job, result_type=int,
            start_to_close_timeout=timedelta(minutes=5),
            schedule_to_close_timeout=timedelta(minutes=25),
            retry_policy=RETRY,
        )
