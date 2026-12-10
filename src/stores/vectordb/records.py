from dataclasses import dataclass
from types import SimpleNamespace


@dataclass
class StoredPoint:
    id: str
    payload: dict | None
    vector: list[float] | None


def collections_response(names):
    return SimpleNamespace(collections=[SimpleNamespace(name=name) for name in names])


def collection_info(size, count, status="green"):
    return SimpleNamespace(
        points_count=count, status=status,
        config=SimpleNamespace(params=SimpleNamespace(vectors=SimpleNamespace(size=size))),
    )
