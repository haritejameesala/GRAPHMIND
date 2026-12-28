import asyncpg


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
    """Create the application pool and register the pgvector codec on each connection."""
    if not database_url:
        return None
    return await asyncpg.create_pool(
        database_url,
        min_size=1,
        max_size=5,
        init=configure_pgvector_codec,
    )
