import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.graph.neo4j_store import graph_search, graph_status, reindex_graph

logger = logging.getLogger(__name__)
router = APIRouter(tags=["graph"])


class GraphSearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)


def _driver(request: Request) -> Any:
    driver = getattr(request.app.state, "neo4j_driver", None)
    if driver is None:
        raise HTTPException(status_code=503, detail="Neo4j graph service is unavailable")
    return driver


@router.get("/v1/graph/status")
async def get_graph_status(request: Request) -> dict[str, Any]:
    driver = _driver(request)
    try:
        counts = await graph_status(driver, request.app.state.graph_database)
        return {"status": "ready", **counts}
    except Exception as exc:
        logger.exception("Could not read GraphMind graph status")
        raise HTTPException(status_code=503, detail="Could not query graph index") from exc


@router.post("/v1/graph/reindex")
async def rebuild_graph_index(request: Request) -> dict[str, Any]:
    driver = _driver(request)
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")
    try:
        async with pool.acquire() as connection:
            rows = await connection.fetch(
                """
                SELECT
                    c.id AS chunk_id,
                    c.document_id,
                    c.page_number,
                    c.content,
                    d.arxiv_id,
                    d.title
                FROM chunks AS c
                JOIN documents AS d ON d.id = c.document_id
                ORDER BY d.arxiv_id, c.chunk_index
                """
            )
        result = await reindex_graph(
            driver,
            request.app.state.graph_database,
            [dict(row) for row in rows],
        )
        return {"status": "indexed", **result}
    except Exception as exc:
        logger.exception("GraphMind graph reindex failed")
        raise HTTPException(status_code=500, detail="Graph index rebuild failed") from exc


@router.post("/v1/search/graph")
async def search_graph(body: GraphSearchRequest, request: Request) -> dict[str, Any]:
    driver = _driver(request)
    try:
        results = await graph_search(
            driver,
            request.app.state.graph_database,
            body.query,
            body.top_k,
        )
        for result in results:
            result["graph_score"] = float(result["graph_score"])
        return {
            "retrieval": "lexical_entity_graph",
            "top_k": body.top_k,
            "matched_concepts": results[0]["matched_concepts"] if results else [],
            "results": results,
            "note": (
                "Deterministic lexical entity co-occurrence graph; this is not an "
                "LLM-extracted ontology or a benchmarked GraphRAG result."
            ),
        }
    except Exception as exc:
        logger.exception("GraphMind graph search failed")
        raise HTTPException(status_code=503, detail="Graph retrieval failed") from exc
