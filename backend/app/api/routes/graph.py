import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.core.config import settings
from app.embeddings.bge import embed_query
from app.graph.jobs import enqueue_all_graph_jobs, graph_job_summary
from app.graph.neo4j_store import (
    get_entity_detail,
    graph_search,
    graph_status,
    search_entities,
)
from app.graph.ranking import fuse_hybrid_graph
from app.retrieval.hybrid import hybrid_search

logger = logging.getLogger(__name__)
router = APIRouter(tags=["graph"])


class GraphSearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    candidate_k: int = Field(default=20, ge=5, le=100)
    max_hops: int = Field(default=settings.graph_max_hops, ge=1, le=3)
    rrf_k: int = Field(default=60, ge=1, le=200)


def _driver(request: Request) -> Any:
    driver = getattr(request.app.state, "neo4j_driver", None)
    if driver is None:
        raise HTTPException(status_code=503, detail="Neo4j GraphRAG service is unavailable")
    return driver


async def _graph_counts(request: Request) -> dict[str, Any]:
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")
    neo4j = await graph_status(_driver(request), request.app.state.graph_database)
    jobs = await graph_job_summary(pool)
    return {
        **neo4j,
        "jobs": jobs,
        "worker_running": bool(
            getattr(request.app.state, "graph_worker_task", None)
            and not request.app.state.graph_worker_task.done()
        ),
    }


@router.get("/v1/graph/status")
async def get_graph_status(request: Request) -> dict[str, Any]:
    try:
        return await _graph_counts(request)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Could not read GraphMind graph status")
        raise HTTPException(status_code=503, detail="Could not query graph index") from exc


@router.get("/v1/graph/jobs")
async def get_graph_jobs(request: Request) -> dict[str, Any]:
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")
    try:
        return {"jobs": await graph_job_summary(pool)}
    except Exception as exc:
        raise HTTPException(
            status_code=503, detail="Could not query graph extraction jobs"
        ) from exc


@router.post("/v1/graph/reindex")
async def enqueue_graph_reindex(request: Request) -> dict[str, Any]:
    driver = _driver(request)
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")
    try:
        # Probe Neo4j before queueing work; this endpoint never deletes existing graph data.
        await driver.verify_connectivity()
        enqueued = await enqueue_all_graph_jobs(pool)
        return {
            "status": "queued",
            "documents_considered": enqueued,
            "message": (
                "Graph extraction jobs were queued. Existing graph data remains "
                "available until each document is reprojected."
            ),
            "jobs": await graph_job_summary(pool),
        }
    except Exception as exc:
        logger.exception("Could not enqueue GraphMind graph reindex")
        raise HTTPException(status_code=503, detail="Graph reindex could not be queued") from exc


@router.get("/v1/graph/entities")
async def list_graph_entities(
    request: Request,
    q: str = Query(default="", min_length=0, max_length=120),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    try:
        entities = await search_entities(
            _driver(request), request.app.state.graph_database, q, limit
        )
        return {"entities": entities, "count": len(entities)}
    except Exception as exc:
        logger.exception("Graph entity search failed")
        raise HTTPException(status_code=503, detail="Graph entity search failed") from exc


@router.get("/v1/graph/entities/{entity_id}")
async def graph_entity_detail(entity_id: str, request: Request) -> dict[str, Any]:
    try:
        entity = await get_entity_detail(
            _driver(request), request.app.state.graph_database, entity_id
        )
        if entity is None:
            raise HTTPException(status_code=404, detail="Graph entity was not found")
        return entity
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Graph entity detail failed")
        raise HTTPException(status_code=503, detail="Graph entity detail failed") from exc


@router.post("/v1/search/graph")
async def search_graph(body: GraphSearchRequest, request: Request) -> dict[str, Any]:
    driver = _driver(request)
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")
    try:
        import asyncio

        query_embedding = await asyncio.to_thread(embed_query, body.query)
        async with pool.acquire() as connection:
            hybrid_rows = await hybrid_search(
                connection,
                body.query,
                query_embedding,
                top_k=min(body.candidate_k, 20),
                candidate_k=body.candidate_k,
                rrf_k=body.rrf_k,
            )
        graph_rows = await graph_search(
            driver,
            request.app.state.graph_database,
            query_embedding,
            top_k=min(body.candidate_k, 20),
            candidate_k=body.candidate_k,
            max_hops=body.max_hops,
        )
        results = fuse_hybrid_graph(hybrid_rows, graph_rows, rrf_k=body.rrf_k, top_k=body.top_k)
        return {
            "retrieval": "neo4j_vector_graph_plus_postgres_hybrid_rrf",
            "top_k": body.top_k,
            "candidate_k": body.candidate_k,
            "max_hops": body.max_hops,
            "rrf_k": body.rrf_k,
            "hybrid_candidates": len(hybrid_rows),
            "graph_candidates": len(graph_rows),
            "graph_expanded_results": sum(bool(row.get("graph_claims")) for row in graph_rows),
            "claims_in_results": sum(len(row.get("graph_claims") or []) for row in results),
            "results": results,
        }
    except Exception as exc:
        logger.exception("GraphMind GraphRAG search failed")
        raise HTTPException(status_code=503, detail="GraphRAG retrieval failed") from exc
