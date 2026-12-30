from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import Any

from app.db.migrations import apply_migrations


class FakeConnection:
    def __init__(self) -> None:
        self.applied_versions: set[str] = set()
        self.executed_sql: list[str] = []

    def transaction(self) -> Any:
        return _Transaction()

    async def execute(self, query: str, *args: Any) -> str:
        self.executed_sql.append(query)
        if query.startswith("INSERT INTO graphmind_schema_migrations"):
            self.applied_versions.add(args[0])
        return "OK"

    async def fetchval(self, query: str, version: str) -> bool:
        return version in self.applied_versions


class _Transaction:
    async def __aenter__(self) -> None:
        return None

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> bool:
        return False


class FakePool:
    def __init__(self) -> None:
        self.connection = FakeConnection()

    @asynccontextmanager
    async def acquire(self):
        yield self.connection


def test_migrations_are_applied_once_and_in_filename_order() -> None:
    pool = FakePool()

    first = asyncio.run(apply_migrations(pool))
    second = asyncio.run(apply_migrations(pool))

    assert first == ["001_initial_schema", "002_graph_extraction_jobs"]
    assert second == []
    assert any(
        "CREATE TABLE IF NOT EXISTS documents" in sql for sql in pool.connection.executed_sql
    )
    assert any(
        "CREATE TABLE IF NOT EXISTS graph_extraction_jobs" in sql
        for sql in pool.connection.executed_sql
    )
    assert pool.connection.applied_versions == {"001_initial_schema", "002_graph_extraction_jobs"}
