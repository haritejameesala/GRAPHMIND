from __future__ import annotations

import asyncio
import uuid
from typing import Any

from app.graph.jobs import enqueue_document_graph_job


class FakeConnection:
    def __init__(self) -> None:
        self.query = ""
        self.document_id: uuid.UUID | None = None
        self.extractor_version: str | None = None

    async def fetchrow(
        self, query: str, document_id: uuid.UUID, extractor_version: str
    ) -> dict[str, Any]:
        self.query = query
        self.document_id = document_id
        self.extractor_version = extractor_version
        return {"id": uuid.UUID("00000000-0000-4000-8000-000000000001"), "status": "queued"}


def test_enqueue_document_graph_job_has_one_assignment_per_conflict_column() -> None:
    async def scenario() -> None:
        connection = FakeConnection()
        document_id = str(uuid.uuid4())

        job_id = await enqueue_document_graph_job(
            connection, document_id, extractor_version="test-v1"
        )

        assert job_id == "00000000-0000-4000-8000-000000000001"
        assert connection.document_id == uuid.UUID(document_id)
        assert connection.extractor_version == "test-v1"
        assert connection.query.count("attempts = CASE") == 1
        assert connection.query.count("completed_at = CASE") == 1
        assert "ON CONFLICT (document_id, extractor_version) DO UPDATE" in connection.query

    asyncio.run(scenario())
