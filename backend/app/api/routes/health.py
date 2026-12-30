from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.core.config import settings
from app.graph.neo4j_store import graph_status

router = APIRouter(tags=["health"])


@router.get("/health/live")
async def liveness() -> dict[str, str]:
    """Indicate that the API process is running."""
    return {"status": "alive"}


@router.get("/health/ready")
async def readiness(request: Request) -> dict[str, Any]:
    """Require PostgreSQL and, in production, the managed GraphRAG dependency."""
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Database connection is not configured")

    try:
        async with pool.acquire() as connection:
            await connection.fetchval("SELECT 1")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database is unavailable") from exc

    result: dict[str, Any] = {"status": "ready", "database": "ok"}
    driver = getattr(request.app.state, "neo4j_driver", None)
    if driver is not None:
        try:
            await driver.verify_connectivity()
            status = await graph_status(driver, request.app.state.graph_database)
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Neo4j is unavailable") from exc
        result["graph"] = status
        if status["vector_index_state"] != "ONLINE" or status["fulltext_index_state"] != "ONLINE":
            raise HTTPException(
                status_code=503,
                detail={"message": "Neo4j required indexes are not ready", "graph": status},
            )
    elif settings.app_env.lower() == "production":
        raise HTTPException(status_code=503, detail="Neo4j is not configured")

    worker = getattr(request.app.state, "graph_worker_task", None)
    if settings.app_env.lower() == "production" and (worker is None or worker.done()):
        raise HTTPException(status_code=503, detail="Graph extraction worker is not running")
    result["graph_worker"] = "running" if worker is not None and not worker.done() else "disabled"
    return result
