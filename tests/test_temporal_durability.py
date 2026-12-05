import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from uuid import uuid4

from temporalio.api.enums.v1 import PendingActivityState
from temporalio.api.workflow.v1 import PendingActivityInfo
from temporalio.converter import DataConverter

from jobs.progress import public_progress
from stores.vectordb.providers.QdrantDBProvider import QdrantDBProvider


class DurabilityChecks(unittest.IsolatedAsyncioTestCase):
    async def test_status_reports_only_known_heartbeat_phases(self):
        converter = DataConverter.default
        details = await converter.encode_wrapper(["writing_vectors"])
        pending = PendingActivityInfo(state=PendingActivityState.PENDING_ACTIVITY_STATE_STARTED, attempt=2)
        pending.activity_type.name = "index_snapshot_batch"
        pending.heartbeat_details.CopyFrom(details)
        description = SimpleNamespace(raw_description=SimpleNamespace(pending_activities=[pending]))
        progress = await public_progress(description, converter)
        self.assertEqual(progress, {"phase": "writing_vectors", "activity": "index_snapshot_batch", "attempt": 2})
        pending.heartbeat_details.CopyFrom(await converter.encode_wrapper(["unexpected payload"]))
        self.assertEqual((await public_progress(description, converter))["phase"], "running")
        pending.state = PendingActivityState.PENDING_ACTIVITY_STATE_SCHEDULED
        self.assertEqual((await public_progress(description, converter))["phase"], "retrying")

    def test_qdrant_recovery_only_accepts_the_same_fingerprint(self):
        with TemporaryDirectory() as directory:
            store = QdrantDBProvider(str(Path(directory)), "cosine")
            first, second, missing = (str(uuid4()) for _ in range(3))
            store.connect()
            try:
                self.assertTrue(store.create_collection("receipts", 2))
                self.assertTrue(store.insert_one("receipts", "text", [1., 0.], {"rag_embedding_fingerprint": "old"}, first))
                self.assertTrue(store.insert_one("receipts", "legacy", [0., 1.], None, second))
                self.assertEqual(store.matching_written_vectors(
                    "receipts", {first: "old", second: "new", missing: "new"}
                ), {first})
                self.assertFalse(store.matching_written_vectors("receipts", {first: "different-model"}))
            finally:
                store.disconnect()
