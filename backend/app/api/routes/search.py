import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.embeddings.bge import embed_query
from app.retrieval.dense import dense_search

router = APIRouter(prefix="/v1/search", tags=["search"])


class DenseSearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)


@router.post("/dense")
async def search_dense(
    body: DenseSearchRequest,
    request: Request,
) -> dict[str, Any]:
    """Retrieve exact cosine nearest chunks from the local pgvector corpus."""
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")

    try:
        query_embedding = await asyncio.to_thread(embed_query, body.query)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Local embedding model is unavailable") from exc

    async with pool.acquire() as connection:
        results = await dense_search(connection, query_embedding, top_k=body.top_k)

    for result in results:
        result["chunk_id"] = str(result["chunk_id"])
        result["document_id"] = str(result["document_id"])

    return {
        "retrieval": "dense_exact_cosine",
        "embedding_model": "BAAI/bge-base-en-v1.5",
        "top_k": body.top_k,
        "results": results,
    }
