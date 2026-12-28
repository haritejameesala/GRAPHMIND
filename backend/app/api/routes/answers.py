import asyncio
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.embeddings.bge import embed_query
from app.generation.answering import generate_grounded_answer
from app.graph.neo4j_store import graph_search
from app.retrieval.dense import dense_search
from app.retrieval.hybrid import hybrid_search

router = APIRouter(prefix="/v1/answers", tags=["answers"])


class AnswerRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    retrieval_mode: Literal["dense", "hybrid", "graph"] = "hybrid"
    top_k: int = Field(default=5, ge=1, le=20)
    candidate_k: int = Field(default=20, ge=5, le=100)


@router.post("")
async def create_answer(body: AnswerRequest, request: Request) -> dict[str, Any]:
    """Retrieve research context and generate a citation-aware answer."""
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")

    if body.retrieval_mode == "graph":
        driver = getattr(request.app.state, "neo4j_driver", None)
        if driver is None:
            raise HTTPException(status_code=503, detail="Neo4j graph service is unavailable")
        try:
            results = await graph_search(
                driver,
                request.app.state.graph_database,
                body.question,
                body.top_k,
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Graph retrieval failed") from exc
    else:
        try:
            query_embedding = await asyncio.to_thread(embed_query, body.question)
        except Exception as exc:
            raise HTTPException(
                status_code=503, detail="Local embedding model is unavailable"
            ) from exc

        async with pool.acquire() as connection:
            if body.retrieval_mode == "dense":
                results = await dense_search(
                    connection,
                    query_embedding,
                    top_k=body.top_k,
                )
            else:
                results = await hybrid_search(
                    connection,
                    body.question,
                    query_embedding,
                    top_k=body.top_k,
                    candidate_k=max(body.candidate_k, body.top_k),
                )

    if not results:
        return {
            "answer": (
                "I cannot answer this question from the indexed research corpus because "
                "no relevant passages were retrieved."
            ),
            "retrieval_mode": body.retrieval_mode,
            "model": None,
            "citations": [],
            "evaluation_contexts": [],
            "citation_check": {
                "valid": False,
                "valid_citations": [],
                "unknown_citations": [],
                "has_citation": False,
                "citation_warning": "No context was retrieved.",
            },
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "estimated_cost_usd": 0.0,
        }

    try:
        return await generate_grounded_answer(
            body.question,
            results,
            retrieval_mode=body.retrieval_mode,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Configured LLM provider request failed",
        ) from exc
