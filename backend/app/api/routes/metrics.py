from typing import Any

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix="/v1/metrics", tags=["metrics"])


@router.get("/overview")
async def overview(request: Request) -> dict[str, Any]:
    """Return live corpus totals and recent persisted retrieval experiments."""
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")

    async with pool.acquire() as connection:
        counts = await connection.fetchrow(
            """
            SELECT
                (SELECT COUNT(*) FROM documents)::integer AS documents,
                (SELECT COUNT(*) FROM chunks)::integer AS chunks,
                (SELECT COUNT(DISTINCT (document_id, page_number))
                 FROM chunks WHERE page_number IS NOT NULL)::integer AS pages_with_text
            """
        )
        runs = await connection.fetch(
            """
            SELECT id, experiment_name, dataset_version, embedding_model,
                   recall_at_5, mrr, ndcg_at_5, p95_latency_ms, created_at
            FROM eval_runs
            ORDER BY created_at DESC
            LIMIT 8
            """
        )

    return {
        "corpus": dict(counts),
        "graph_available": getattr(request.app.state, "neo4j_driver", None) is not None,
        "recent_runs": [
            {
                **dict(row),
                "id": str(row["id"]),
                "created_at": row["created_at"].isoformat(),
            }
            for row in runs
        ],
        "benchmark": {
            "cases_curated": 0,
            "target_cases": 30,
            "status": "awaiting_source_curation",
        },
    }
