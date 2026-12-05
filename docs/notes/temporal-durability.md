# Temporal durability audit

## Failure model

- A worker can crash after MongoDB commits but before it acknowledges the processing activity. The processing receipt commits in the same transaction as the chunks. On retry the worker checks the receipt before opening the document. The receipt adds one MongoDB document per successful processing activity and expires after seven days. Chunk IDs and upserts remain deterministic.
- A worker can lose a vector-write response or crash before it updates MongoDB. A retry checks Qdrant for points written with the same embedding model configuration and chunk text fingerprint, then embeds only the missing chunks. MongoDB acknowledges the batch under its original claim owner. Other stores keep deterministic upsert IDs and may repeat the embedding request after an ambiguous failure, since they lack this retry lookup.
- An indexing job can encounter chunks held by another worker. The workflow keeps its initial time boundary across Continue-as-New. A temporarily unavailable batch with outstanding snapshot work starts a durable backoff timer. An empty snapshot completes, and unresolved contention fails after the bounded wait. New chunks carry a creation timestamp, while chunks written by older versions remain eligible. The synchronous incremental route uses an owner token for its acknowledgments and releases.
- A worker can disappear while it is extracting, persisting, or indexing. Heartbeats let Temporal detect that loss. The job endpoint includes the current activity, attempt and safe phase while running. On an explicit final vector write failure, the worker releases only its unacknowledged claims. If it is killed or times out, the existing lease expiry remains the fallback.

The happy indexing path writes the existing MongoDB claim and acknowledgment and upserts to the selected vector store. Qdrant verification adds a lookup on retry only. Normal batch progress does not add MongoDB polling. A final empty read checks for any remaining snapshot records. Contended jobs use Temporal timers instead of keeping an activity slot occupied. The worker creates a partial owner index for retry lookups. Recovery does not imply exactly-once provider requests across every failure window.

## Compatibility and verification

The existing job IDs and terminal response shape are preserved. Version markers keep the original execution path available when Temporal replays pre-change workflow histories. Whole-project resets and dataset imports remain maintenance operations and require their existing drain procedure. A change of embedding provider, endpoint, model, or dimension requires its own reindexing procedure.

Use `python -m unittest discover -s tests -p test_temporal_durability.py` with `src` on the Python path for the embedded Qdrant and heartbeat-status checks. `tests/temporal_workflow_replay.py` exercises the workflow with a real Temporal test server and injected batch outcomes for contention and replay. It does not need Docker or model credentials. The GitHub Actions Integration workflow tests MongoDB processing and verifies that queued work survives a Temporal restart.
