import re
from typing import Any

from app.embeddings.bge import vector_literal


def extract_identifiers(query: str) -> list[str]:
    """Extract technical acronyms, model names and version identifiers."""
    token_pattern = re.compile(
        r"(?<![A-Za-z0-9])[A-Za-z][A-Za-z0-9]*(?:[-/.][A-Za-z0-9]+)*(?![A-Za-z0-9])"
    )

    found: dict[str, str] = {}

    for match in token_pattern.finditer(query):
        value = match.group(0).strip(".,:;()[]{}")

        has_multiple_capitals = sum(
            char.isupper() for char in value
        ) >= 2

        has_digit = any(char.isdigit() for char in value)

        if len(value) >= 2 and (
            has_multiple_capitals or has_digit
        ):
            found.setdefault(value.casefold(), value)

    return list(found.values())

async def lexical_search(
    connection: Any,
    query: str,
    *,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """PostgreSQL full-text retrieval using the existing generated search_vector."""
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    rows = await connection.fetch(
        """
        WITH parsed_query AS (
            SELECT websearch_to_tsquery('simple', $1) AS tsq
        )
        SELECT
            c.id AS chunk_id,
            c.document_id,
            c.chunk_index,
            c.page_number,
            c.content,
            d.arxiv_id,
            d.title,
            d.source_url,
            ts_rank_cd(c.search_vector, parsed_query.tsq)::double precision AS lexical_score
        FROM chunks AS c
        JOIN documents AS d ON d.id = c.document_id
        CROSS JOIN parsed_query
        WHERE c.search_vector @@ parsed_query.tsq
        ORDER BY ts_rank_cd(c.search_vector, parsed_query.tsq) DESC, c.id
        LIMIT $2
        """,
        query,
        limit,
    )
    return [dict(row) for row in rows]


async def identifier_search(
    connection: Any,
    identifiers: list[str],
    query: str,
    *,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Prioritize exact technical identifier matches in paper titles."""

    if not identifiers:
        return []

    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    rows = await connection.fetch(
        """
        WITH requested AS (
            SELECT DISTINCT lower(trim(value)) AS identifier
            FROM unnest($1::text[]) AS value
            WHERE trim(value) <> ''
        ),
        ranked_chunks AS (
            SELECT
                c.id AS chunk_id,
                c.document_id,
                c.chunk_index,
                c.page_number,
                c.content,
                d.arxiv_id,
                d.title,
                d.source_url,

                (
                    SELECT COUNT(*)::integer
                    FROM requested r
                    WHERE EXISTS (
                        SELECT 1
                        FROM unnest(
                            regexp_split_to_array(
                                lower(d.title),
                                '[^a-z0-9./-]+'
                            )
                        ) AS title_tokens(token)
                        WHERE title_tokens.token = r.identifier
                    )
                ) AS title_match_count,

                (
                    SELECT COUNT(*)::integer
                    FROM requested r
                    WHERE EXISTS (
                        SELECT 1
                        FROM unnest(
                            regexp_split_to_array(
                                lower(c.content),
                                '[^a-z0-9./-]+'
                            )
                        ) AS content_tokens(token)
                        WHERE content_tokens.token = r.identifier
                    )
                ) AS body_match_count,

                ts_rank_cd(
                    c.search_vector,
                    websearch_to_tsquery('simple', $2)
                )::double precision AS query_lexical_score

            FROM chunks AS c
            JOIN documents AS d ON d.id = c.document_id
        )
        SELECT
            chunk_id,
            document_id,
            chunk_index,
            page_number,
            content,
            arxiv_id,
            title,
            source_url
        FROM ranked_chunks
        WHERE title_match_count > 0 OR body_match_count > 0
        ORDER BY
            title_match_count DESC,
            query_lexical_score DESC,
            body_match_count DESC,
            chunk_id
        LIMIT $3
        """,
        identifiers,
        query,
        limit,
    )

    return [dict(row) for row in rows]


async def hybrid_search(
    connection: Any,
    query: str,
    query_embedding: list[float],
    *,
    top_k: int = 5,
    candidate_k: int = 20,
    rrf_k: int = 60,
) -> list[dict[str, Any]]:
    """Fuse dense, PostgreSQL FTS and exact identifier ranks with RRF."""
    if not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20")
    if not top_k <= candidate_k <= 100:
        raise ValueError("candidate_k must be between top_k and 100")
    if rrf_k < 1:
        raise ValueError("rrf_k must be positive")

    embedding = vector_literal(query_embedding)
    dense_rows = await connection.fetch(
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
        candidate_k,
    )
    lexical_rows = await lexical_search(connection, query, limit=candidate_k)
    identifiers = extract_identifiers(query)
    identifier_rows = await identifier_search(connection, identifiers, limit=candidate_k)

    rankings = {
        "dense": [dict(row) for row in dense_rows],
        "lexical": lexical_rows,
        "identifier": identifier_rows,
    }

    fused: dict[str, dict[str, Any]] = {}
    for channel, rows in rankings.items():
        for rank, row in enumerate(rows, start=1):
            chunk_id = str(row["chunk_id"])
            item = fused.setdefault(
                chunk_id,
                {
                    **row,
                    "chunk_id": chunk_id,
                    "document_id": str(row["document_id"]),
                    "rrf_score": 0.0,
                    "retrieval_ranks": {},
                },
            )
            item["rrf_score"] += 1.0 / (rrf_k + rank)
            item["retrieval_ranks"][channel] = rank

    ordered = sorted(
        fused.values(),
        key=lambda item: (-item["rrf_score"], item["chunk_id"]),
    )
    return ordered[:top_k]
