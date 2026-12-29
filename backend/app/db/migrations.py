from __future__ import annotations

import logging
from pathlib import Path

import asyncpg

logger = logging.getLogger(__name__)
MIGRATIONS_DIR = Path(__file__).with_name("migrations")
MIGRATION_LOCK_KEY = 7_314_202


async def apply_migrations(pool: asyncpg.Pool) -> list[str]:
    """Apply checked-in SQL migrations once, in filename order.

    The advisory transaction lock prevents two API replicas from applying the same
    migration concurrently. Each migration and its version record commit together.
    """
    applied: list[str] = []

    async with pool.acquire() as connection:
        async with connection.transaction():
            await connection.execute(
                """
                CREATE TABLE IF NOT EXISTS graphmind_schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )

    migration_files = sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9]_*.sql"))
    if not migration_files:
        raise RuntimeError(f"No SQL migrations found in {MIGRATIONS_DIR}")

    for migration_file in migration_files:
        version = migration_file.stem
        sql = migration_file.read_text(encoding="utf-8")

        async with pool.acquire() as connection:
            async with connection.transaction():
                await connection.execute(
                    "SELECT pg_advisory_xact_lock($1)",
                    MIGRATION_LOCK_KEY,
                )
                already_applied = await connection.fetchval(
                    """
                    SELECT EXISTS(
                        SELECT 1 FROM graphmind_schema_migrations WHERE version = $1
                    )
                    """,
                    version,
                )
                if already_applied:
                    continue

                await connection.execute(sql)
                await connection.execute(
                    "INSERT INTO graphmind_schema_migrations(version) VALUES ($1)",
                    version,
                )
                applied.append(version)
                logger.info("Applied database migration %s", version)

    return applied
