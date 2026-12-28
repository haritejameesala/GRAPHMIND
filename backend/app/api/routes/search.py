import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.embeddings.bge import embed_query
from app.retrieval.dense import dense_search
from app.retrieval.hybrid import extract_identifiers, hybrid_search

router = APIRouter(prefix="/v1/search", tags=["search"])


class DenseSearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)


class HybridSearchRequest(DenseSearchRequest):
    candidate_k: int = Field(default=20, ge=5, le=100)
    rrf_k: int = Field(default=60, ge=1, le=200)


async def _query_embedding(query: str) -> list[float]:
    try:
        return await asyncio.to_thread(embed_query, query)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Local embedding model is unavailable",
        ) from exc


def _serialize_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for result in results:
        result["chunk_id"] = str(result["chunk_id"])
        result["document_id"] = str(result["document_id"])
    return results


@router.post("/dense")
async def search_dense(
    body: DenseSearchRequest,
    request: Request,
) -> dict[str, Any]:
    """Retrieve exact cosine nearest chunks from the local pgvector corpus."""
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")

    query_embedding = await _query_embedding(body.query)
    async with pool.acquire() as connection:
        results = await dense_search(connection, query_embedding, top_k=body.top_k)

    return {
        "retrieval": "dense_exact_cosine",
        "embedding_model": "BAAI/bge-base-en-v1.5",
        "top_k": body.top_k,
        "results": _serialize_results(results),
    }


@router.post("/hybrid")
async def search_hybrid(
    body: HybridSearchRequest,
    request: Request,
) -> dict[str, Any]:
    """Retrieve with dense, full-text and identifier channels fused by RRF."""
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")

    query_embedding = await _query_embedding(body.query)
    async with pool.acquire() as connection:
        results = await hybrid_search(
            connection,
            body.query,
            query_embedding,
            top_k=body.top_k,
            candidate_k=body.candidate_k,
            rrf_k=body.rrf_k,
        )

    return {
        "retrieval": "hybrid_rrf",
        "embedding_model": "BAAI/bge-base-en-v1.5",
        "channels": ["dense", "postgres_fts", "exact_identifier"],
        "identifiers_detected": extract_identifiers(body.query),
        "candidate_k": body.candidate_k,
        "rrf_k": body.rrf_k,
        "top_k": body.top_k,
        "results": _serialize_results(results),
    }
