import asyncio
from typing import Any

from app.retrieval.dense import dense_search


class FakeConnection:
    def __init__(self) -> None:
        self.query = ""
        self.args: tuple[Any, ...] = ()

    async def fetch(self, query: str, *args: Any) -> list[dict[str, Any]]:
        self.query = query
        self.args = args
        return [{"chunk_id": "chunk-1", "similarity": 0.91}]


def test_dense_search_uses_exact_cosine_and_top_k() -> None:
    connection = FakeConnection()
    results = asyncio.run(dense_search(connection, [0.1] * 768, top_k=5))

    assert len(results) == 1
    assert "<=>" in connection.query
    assert "ORDER BY c.embedding <=> $1::vector" in connection.query
    assert "USING hnsw" not in connection.query.lower()
    assert connection.args[1] == 5
