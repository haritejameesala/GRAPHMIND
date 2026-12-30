from __future__ import annotations

from typing import Any


def fuse_hybrid_graph(
    hybrid_rows: list[dict[str, Any]],
    graph_rows: list[dict[str, Any]],
    *,
    rrf_k: int = 60,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Fuse hybrid retrieval and graph-expanded passages without losing provenance."""
    if rrf_k < 1 or not 1 <= top_k <= 20:
        raise ValueError("Invalid RRF settings")
    fused: dict[str, dict[str, Any]] = {}
    for channel, rows in (("hybrid", hybrid_rows), ("graph", graph_rows)):
        for rank, source in enumerate(rows, start=1):
            chunk_id = str(source["chunk_id"])
            item = fused.setdefault(
                chunk_id,
                {
                    **source,
                    "chunk_id": chunk_id,
                    "document_id": str(source["document_id"]),
                    "rrf_score": 0.0,
                    "retrieval_ranks": {},
                    "graph_claims": [],
                    "seed_entities": [],
                    "connected_entities": [],
                },
            )
            item["rrf_score"] += 1.0 / (rrf_k + rank)
            item["retrieval_ranks"][channel] = rank
            if channel == "graph":
                item["graph_claims"] = source.get("graph_claims") or []
                item["seed_entities"] = source.get("seed_entities") or []
                item["connected_entities"] = source.get("connected_entities") or []
                item["graph_score"] = float(source.get("graph_score") or 0)
                item["graph_vector_score"] = float(source.get("vector_score") or 0)
    return sorted(
        fused.values(),
        key=lambda item: (-item["rrf_score"], item["chunk_id"]),
    )[:top_k]
