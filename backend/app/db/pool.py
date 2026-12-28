import asyncpg


async def create_database_pool(database_url: str | None) -> asyncpg.Pool | None:
    """Create the application connection pool when DATABASE_URL is configured."""
    if not database_url:
        return None
    return await asyncpg.create_pool(database_url, min_size=1, max_size=5)
