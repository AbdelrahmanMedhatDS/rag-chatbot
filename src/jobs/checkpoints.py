from datetime import datetime, timedelta, timezone


class ProcessingReceipts:
    def __init__(self, database):
        self.collection = database["ingestion_receipts"]

    async def initialize(self):
        await self.collection.create_index("expires_at", expireAfterSeconds=0)

    async def lookup(self, key):
        record = await self.collection.find_one({"_id": key}, {"processed_chunks": 1})
        return record["processed_chunks"] if record is not None else None

    async def save(self, key, count, session):
        await self.collection.update_one(
            {"_id": key},
            {"$setOnInsert": {
                "processed_chunks": count,
                "expires_at": datetime.now(timezone.utc) + timedelta(days=7),
            }},
            upsert=True,
            session=session,
        )
