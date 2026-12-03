import argparse
import os
import shutil
import tempfile
from contextlib import closing
from pathlib import Path

from qdrant_client import QdrantClient, models


def migrate(source: QdrantClient, target: QdrantClient, name: str, batch_size: int):
    config = source.get_collection(name).config.params.vectors
    if not target.collection_exists(name):
        target.create_collection(name, vectors_config=config)
    elif target.get_collection(name).config.params.vectors != config:
        raise ValueError(f"Target collection {name} has incompatible vector settings")

    offset = None
    expected_count = 0
    sample = None
    while True:
        page, offset = source.scroll(name, limit=batch_size, offset=offset, with_vectors=True)
        if page:
            result = target.upsert(name, points=[
                models.PointStruct(id=p.id, vector=p.vector, payload=p.payload) for p in page
            ], wait=True)
            if result.status != models.UpdateStatus.COMPLETED:
                raise RuntimeError(f"Target write failed for {name}")
            expected_count += len(page)
            sample = sample or page[0]
        if offset is None:
            break

    if target.count(name, exact=True).count != expected_count:
        raise RuntimeError(f"Point count differs for {name}")
    if sample is not None:
        stored, = target.retrieve(name, ids=[sample.id], with_vectors=True)
        if stored.payload != sample.payload:
            raise RuntimeError(f"Sample payload differs for {name}")
        expected = source.query_points(name, query=sample.vector, limit=1).points[0]
        observed = target.query_points(name, query=sample.vector, limit=1).points[0]
        if abs(expected.score - observed.score) > 0.0001:
            raise RuntimeError(f"Sample query score differs for {name}")
    print(f"{name}: verified {expected_count} points")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("target")
    parser.add_argument("collections", nargs="+")
    parser.add_argument("--batch-size", type=int, default=100)
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("batch size must be positive")
    with tempfile.TemporaryDirectory() as directory:
        copied = Path(directory) / "source"
        shutil.copytree(args.source, copied)
        with (
            closing(QdrantClient(path=str(copied))) as source,
            closing(QdrantClient(url=args.target, api_key=os.getenv("QDRANT_API_KEY"), timeout=30)) as target,
        ):
            for name in args.collections:
                migrate(source, target, name, args.batch_size)


if __name__ == "__main__":
    main()
