from typing import Any

from app.embeddings.bge import vector_literal


async def dense_search(
    connection: Any,
    query_embedding: list[float],
    *,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Exact cosine top-k search. No approximate ANN index is used in this baseline."""
    if not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20")

    embedding = vector_literal(query_embedding)
    rows = await connection.fetch(
        """
        SELECT
            c.id AS chunk_id,
            c.document_id,
            c.chunk_index,
            c.page_number,
            c.content,
            d.arxiv_id,
            d.title,
            d.source_url,
            (1 - (c.embedding <=> $1::vector))::double precision AS similarity
        FROM chunks AS c
        JOIN documents AS d ON d.id = c.document_id
        WHERE c.embedding IS NOT NULL
        ORDER BY c.embedding <=> $1::vector ASC
        LIMIT $2
        """,
        embedding,
        top_k,
    )
    return [dict(row) for row in rows]
