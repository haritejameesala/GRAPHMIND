import asyncpg

from app.db.migrations import apply_migrations


async def configure_pgvector_codec(connection: asyncpg.Connection) -> None:
    """Register pgvector's text representation for asyncpg connections."""
    await connection.set_type_codec(
        "vector",
        schema="public",
        encoder=str,
        decoder=str,
        format="text",
    )


async def create_database_pool(database_url: str | None) -> asyncpg.Pool | None:
    """Prepare pgvector, apply schema migrations, and create the shared pool."""
    if not database_url:
        return None

    # The type must exist before asyncpg registers a codec for it.
    bootstrap = await asyncpg.connect(database_url, timeout=15)
    try:
        await bootstrap.execute("CREATE EXTENSION IF NOT EXISTS vector")
    finally:
        await bootstrap.close()

    pool = await asyncpg.create_pool(
        database_url,
        min_size=1,
        max_size=5,
        timeout=15,
        command_timeout=60,
        init=configure_pgvector_codec,
    )
    try:
        await apply_migrations(pool)
    except Exception:
        await pool.close()
        raise
    return pool
