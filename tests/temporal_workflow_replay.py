import asyncio
import sys
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

from temporalio import activity, workflow
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, Worker

from jobs.workflows import BatchOutcome, IndexBatch, IndexJob, IndexProject, RETRY


@workflow.defn(name="IndexProject")
class LegacyIndexProject:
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


@activity.defn(name="index_batch")
async def legacy_batch(project_id: str) -> int:
    return 0


class BatchProbe:
    def __init__(self):
        self.cutoffs = []
        self.continued = []

    @activity.defn(name="index_snapshot_batch")
    async def run(self, job: IndexBatch) -> BatchOutcome:
        if job.project_id == "continue":
            self.continued.append((job.cutoff, activity.info().workflow_run_id))
            return BatchOutcome(indexed=1) if len(self.continued) <= 100 else BatchOutcome()
        self.cutoffs.append(job.cutoff)
        if len(self.cutoffs) == 1:
            return BatchOutcome(remaining_claimed=True)
        if len(self.cutoffs) == 2:
            return BatchOutcome(indexed=2)
        return BatchOutcome()


async def main(directory):
    async with await WorkflowEnvironment.start_time_skipping(download_dest_dir=directory) as env:
        queue = "audit-" + uuid4().hex
        async with Worker(env.client, task_queue=queue, workflows=[LegacyIndexProject], activities=[legacy_batch]):
            legacy = await env.client.start_workflow(LegacyIndexProject.run, IndexJob("legacy"), id=queue, task_queue=queue)
            assert await legacy.result() == 0
            history = await legacy.fetch_history()
        await Replayer(workflows=[IndexProject]).replay_workflow(history)

        probe = BatchProbe()
        async with Worker(env.client, task_queue=queue, workflows=[IndexProject], activities=[probe.run]):
            handle = await env.client.start_workflow(IndexProject.run, IndexJob("busy"), id=queue + "-busy", task_queue=queue)
            assert await handle.result() == 2
            history = await handle.fetch_history()
            assert any(event.HasField("timer_started_event_attributes") for event in history.events)
            assert len(set(probe.cutoffs)) == 1
            continued = await env.client.execute_workflow(
                IndexProject.run, IndexJob("continue"), id=queue + "-continue", task_queue=queue,
            )
            assert continued == 100
            assert len({item[0] for item in probe.continued}) == 1
            assert len({item[1] for item in probe.continued}) == 2
        print("Temporal replay, contention timer, stable cutoff, and Continue-As-New verified")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
