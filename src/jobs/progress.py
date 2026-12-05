import asyncio

from temporalio import activity
from temporalio.api.enums.v1 import PendingActivityState

PHASES = frozenset({"extracting", "saving_chunks", "claiming_chunks", "writing_vectors", "confirming_vectors"})


async def heartbeat_while(operation, phase):
    activity.heartbeat(phase)
    task = asyncio.ensure_future(operation)
    try:
        while True:
            done, _ = await asyncio.wait((task,), timeout=10)
            if done:
                return task.result()
            activity.heartbeat(phase)
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


async def public_progress(description, converter):
    pending = description.raw_description.pending_activities
    if not pending:
        return {"phase": "waiting_for_worker"}
    current = pending[0]
    if current.state == PendingActivityState.PENDING_ACTIVITY_STATE_SCHEDULED:
        phase = "retrying" if current.attempt > 1 or current.HasField("last_failure") else "waiting_for_worker"
    else:
        phase = "running"
        if current.HasField("heartbeat_details"):
            values = await converter.decode_wrapper(current.heartbeat_details)
            if values and isinstance(values[0], str) and values[0] in PHASES:
                phase = values[0]
    return {"phase": phase, "activity": current.activity_type.name, "attempt": current.attempt}
