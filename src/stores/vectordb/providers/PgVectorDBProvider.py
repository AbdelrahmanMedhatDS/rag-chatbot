import json
from uuid import uuid4

from psycopg import sql
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from schemas import RetrievedDocumentSchema

from ..records import StoredPoint, collection_info, collections_response
from ..VectorDBInterface import VectorDBInterface


class PgVectorDBProvider(VectorDBInterface):
    def __init__(self, dsn, distance="cosine"):
        if not dsn or distance not in {"cosine", "dot"}:
            raise ValueError("pgvector needs a DSN and cosine or dot distance")
        self.dsn = dsn
        self.distance = distance
        self.pool = None

    def connect(self):
        self.pool = ConnectionPool(self.dsn, min_size=0, max_size=6, timeout=5, open=False)
        self.pool.open()
        try:
            with self.pool.connection() as connection:
                connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS rag_vector_collections (
                        name text PRIMARY KEY,
                        dimension integer NOT NULL CHECK (dimension > 0),
                        distance text NOT NULL
                    )
                """)
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS rag_vectors (
                        collection text NOT NULL REFERENCES rag_vector_collections (name) ON DELETE CASCADE,
                        point_id text NOT NULL,
                        embedding vector NOT NULL,
                        content text NOT NULL,
                        metadata jsonb,
                        PRIMARY KEY (collection, point_id)
                    )
                """)
        except Exception:
            self.disconnect()
            raise

    def disconnect(self):
        if self.pool is not None:
            self.pool.close()
            self.pool = None

    def is_collection_existed(self, collection_name):
        with self.pool.connection() as connection:
            return connection.execute(
                "SELECT 1 FROM rag_vector_collections WHERE name = %s", (collection_name,)
            ).fetchone() is not None

    def list_all_collections(self):
        with self.pool.connection() as connection:
            return collections_response(row[0] for row in connection.execute(
                "SELECT name FROM rag_vector_collections ORDER BY name"
            ))

    def get_collection_info(self, collection_name):
        with self.pool.connection() as connection:
            row = connection.execute("""
                SELECT c.dimension, COUNT(v.point_id)
                FROM rag_vector_collections c LEFT JOIN rag_vectors v ON c.name = v.collection
                WHERE c.name = %s GROUP BY c.dimension
            """, (collection_name,)).fetchone()
        return collection_info(*row) if row else None

    def delete_collection(self, collection_name):
        with self.pool.connection() as connection:
            return connection.execute(
                "DELETE FROM rag_vector_collections WHERE name = %s", (collection_name,)
            ).rowcount > 0

    def create_collection(self, collection_name, embedding_size, do_reset=False):
        with self.pool.connection() as connection:
            if do_reset:
                connection.execute("DELETE FROM rag_vector_collections WHERE name = %s", (collection_name,))
            connection.execute("""
                INSERT INTO rag_vector_collections VALUES (%s, %s, %s) ON CONFLICT DO NOTHING
            """, (collection_name, embedding_size, self.distance))
            config = connection.execute(
                "SELECT dimension, distance FROM rag_vector_collections WHERE name = %s",
                (collection_name,),
            ).fetchone()
        return config == (embedding_size, self.distance)

    def insert_one(self, collection_name, text, vector, metadata=None, record_id=None):
        return self.insert_many(collection_name, [text], [vector], [metadata], [record_id or str(uuid4())])

    def insert_many(self, collection_name, texts, vectors, metadata=None, record_ids=None, batch_size=50):
        metadata = metadata if metadata is not None else [None] * len(texts)
        record_ids = record_ids if record_ids is not None else [str(uuid4()) for _ in texts]
        if not len(texts) == len(vectors) == len(metadata) == len(record_ids):
            return False
        with self.pool.connection() as connection:
            config = connection.execute(
                "SELECT dimension, distance FROM rag_vector_collections WHERE name = %s FOR SHARE",
                (collection_name,),
            ).fetchone()
            if not config or config[1] != self.distance or any(len(vector) != config[0] for vector in vectors):
                return False
            with connection.cursor() as cursor:
                for start in range(0, len(texts), batch_size):
                    end = start + batch_size
                    cursor.executemany("""
                        INSERT INTO rag_vectors VALUES (%s, %s, %s::vector, %s, %s)
                        ON CONFLICT (collection, point_id) DO UPDATE SET
                            embedding=excluded.embedding, content=excluded.content, metadata=excluded.metadata
                        WHERE (rag_vectors.embedding, rag_vectors.content, rag_vectors.metadata)
                              IS DISTINCT FROM (excluded.embedding, excluded.content, excluded.metadata)
                    """, [
                        (collection_name, str(point_id), json.dumps(vector, allow_nan=False), text, Jsonb(meta))
                        for point_id, vector, text, meta in zip(
                            record_ids[start:end], vectors[start:end], texts[start:end], metadata[start:end]
                        )
                    ])
        return True

    def search_by_vector(self, collection_name, vector, limit=5):
        return self.search_by_vector_multi_collection([collection_name], vector, limit)

    def search_by_vector_multi_collection(self, collection_names, vector, limit=5):
        operator = sql.SQL("<=>" if self.distance == "cosine" else "<#>")
        statement = sql.SQL("""
            SELECT point_id, collection, content, metadata, embedding {} %s::vector AS distance
            FROM rag_vectors JOIN rag_vector_collections ON name = collection
            WHERE collection = ANY(%s) AND dimension = %s AND rag_vector_collections.distance = %s
            ORDER BY distance, collection, point_id LIMIT %s
        """).format(operator)
        with self.pool.connection() as connection:
            rows = connection.execute(
                statement, (json.dumps(vector, allow_nan=False), list(collection_names), len(vector), self.distance, limit)
            ).fetchall()
        return [
            RetrievedDocumentSchema(
                id=point_id, collection=collection, text=text, metadata=metadata,
                score=(1 - distance if self.distance == "cosine" else -distance),
            )
            for point_id, collection, text, metadata, distance in rows
        ]

    def scroll_collection(self, collection_name, limit=50, offset=None, with_payload=True, with_vectors=False):
        after = str(offset) if offset is not None else None
        with self.pool.connection() as connection:
            rows = connection.execute("""
                SELECT point_id, CASE WHEN %s THEN content END, CASE WHEN %s THEN metadata END,
                       CASE WHEN %s THEN embedding::text END
                FROM rag_vectors WHERE collection = %s AND (%s::text IS NULL OR point_id > %s)
                ORDER BY point_id LIMIT %s
            """, (with_payload, with_payload, with_vectors, collection_name, after, after, limit + 1)).fetchall()
        points = [
            StoredPoint(point_id, {"text": text, "metadata": meta} if with_payload else None,
                        json.loads(vector) if vector is not None else None)
            for point_id, text, meta, vector in rows[:limit]
        ]
        return points, points[-1].id if len(rows) > limit else None
