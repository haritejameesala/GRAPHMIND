from __future__ import annotations

import re

QUERY_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "does", "for",
    "from", "how", "in", "is", "it", "of", "on", "or", "the", "their", "this",
    "to", "using", "what", "when", "which", "with", "would",
}
TITLE_STOPWORDS = QUERY_STOPWORDS | {
    "based", "efficient", "enhancing", "improved", "learning", "large",
    "language", "model", "models", "paper", "research", "towards", "understanding",
}
TOKEN_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9][A-Za-z0-9.+/#-]{0,35}")
ACRONYM_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])[A-Z][A-Za-z0-9]*(?:[-/][A-Z0-9][A-Za-z0-9]*)*(?![A-Za-z0-9])"
)


def extract_graph_concepts(title: str, content: str, limit: int = 30) -> list[str]:
    """Build deterministic title-term and technical-token entities without LLM calls."""
    concepts: dict[str, None] = {}
    for token in TOKEN_PATTERN.findall(title):
        normalized = token.casefold().strip("./+-")
        if len(normalized) >= 3 and normalized not in TITLE_STOPWORDS:
            concepts.setdefault(normalized, None)

    for token in ACRONYM_PATTERN.findall(content):
        normalized = token.casefold().strip("./+-")
        has_multiple_capitals = sum(char.isupper() for char in token) >= 2
        has_digit = any(char.isdigit() for char in token)
        has_internal_capital = any(char.isupper() for char in token[1:])
        if len(normalized) >= 2 and (
            has_multiple_capitals or has_digit or has_internal_capital
        ):
            concepts.setdefault(normalized, None)

    return list(concepts)[:limit]


def extract_query_concepts(query: str, limit: int = 12) -> list[str]:
    terms: list[str] = []
    seen: set[str] = set()
    for token in TOKEN_PATTERN.findall(query):
        normalized = token.casefold().strip("./+-")
        if len(normalized) < 3 or normalized in QUERY_STOPWORDS or normalized in seen:
            continue
        seen.add(normalized)
        terms.append(normalized)
    return terms[:limit]


async def initialize_graph(driver, database: str) -> None:
    statements = [
        "CREATE INDEX graphmind_document_id IF NOT EXISTS "
        "FOR (n:GraphMindDocument) ON (n.id)",
        "CREATE INDEX graphmind_chunk_id IF NOT EXISTS "
        "FOR (n:GraphMindChunk) ON (n.id)",
        "CREATE INDEX graphmind_concept_name IF NOT EXISTS "
        "FOR (n:GraphMindConcept) ON (n.name)",
    ]
    async with driver.session(database=database) as session:
        for statement in statements:
            result = await session.run(statement)
            await result.consume()


async def reindex_graph(driver, database: str, rows: list[dict]) -> dict[str, int]:
    """Atomically rebuild only GraphMind-labelled nodes in bounded batches."""
    prepared: list[dict] = []
    concept_names: set[str] = set()
    document_ids: set[str] = set()
    for row in rows:
        title = str(row.get("title") or "Untitled paper")
        concepts = extract_graph_concepts(title, str(row["content"]))
        concept_names.update(concepts)
        document_ids.add(str(row["document_id"]))
        prepared.append(
            {
                "document_id": str(row["document_id"]),
                "chunk_id": str(row["chunk_id"]),
                "arxiv_id": row.get("arxiv_id"),
                "title": title,
                "page_number": row.get("page_number"),
                "content": str(row["content"]),
                "concepts": concepts,
            }
        )

    async with driver.session(database=database) as session:
        async with session.begin_transaction() as transaction:
            for label in ("GraphMindDocument", "GraphMindChunk", "GraphMindConcept"):
                result = await transaction.run(
                    f"MATCH (n:{label}) DETACH DELETE n"
                )
                await result.consume()

            for offset in range(0, len(prepared), 250):
                batch = prepared[offset : offset + 250]
                result = await transaction.run(
                    """
                    UNWIND $rows AS row
                    MERGE (d:GraphMindDocument {id: row.document_id})
                    SET d.arxiv_id = row.arxiv_id, d.title = row.title
                    MERGE (c:GraphMindChunk {id: row.chunk_id})
                    SET c.page_number = row.page_number, c.content = row.content
                    MERGE (d)-[:HAS_CHUNK]->(c)
                    """,
                    rows=batch,
                )
                await result.consume()
                result = await transaction.run(
                    """
                    UNWIND $rows AS row
                    MATCH (c:GraphMindChunk {id: row.chunk_id})
                    UNWIND row.concepts AS concept_name
                    MERGE (concept:GraphMindConcept {name: concept_name})
                    MERGE (c)-[:MENTIONS]->(concept)
                    """,
                    rows=batch,
                )
                await result.consume()

            await transaction.commit()

    return {
        "documents_indexed": len(document_ids),
        "chunks_indexed": len(prepared),
        "concepts_indexed": len(concept_names),
    }


async def graph_status(driver, database: str) -> dict[str, int]:
    async with driver.session(database=database) as session:
        result = await session.run(
            """
            OPTIONAL MATCH (d:GraphMindDocument)
            WITH count(d) AS documents
            OPTIONAL MATCH (c:GraphMindChunk)
            WITH documents, count(c) AS chunks
            OPTIONAL MATCH (concept:GraphMindConcept)
            RETURN documents, chunks, count(concept) AS concepts
            """
        )
        record = await result.single()
        return {
            "documents_indexed": int(record["documents"] or 0),
            "chunks_indexed": int(record["chunks"] or 0),
            "concepts_indexed": int(record["concepts"] or 0),
        }


async def graph_search(driver, database: str, query: str, top_k: int = 5) -> list[dict]:
    terms = extract_query_concepts(query)
    if not terms:
        return []

    async with driver.session(database=database) as session:
        result = await session.run(
            """
            MATCH (concept:GraphMindConcept)
            WHERE concept.name IN $terms
            MATCH (chunk:GraphMindChunk)-[:MENTIONS]->(concept)
            WITH chunk, collect(DISTINCT concept.name) AS matched_concepts
            OPTIONAL MATCH (chunk)-[:MENTIONS]->(related:GraphMindConcept)
                          <-[:MENTIONS]-(neighbor:GraphMindChunk)
            WHERE neighbor.id <> chunk.id
            WITH chunk, matched_concepts,
                 collect(DISTINCT related.name)[0..8] AS related_concepts,
                 count(DISTINCT neighbor) AS graph_neighbors
            MATCH (document:GraphMindDocument)-[:HAS_CHUNK]->(chunk)
            RETURN
                chunk.id AS chunk_id,
                document.id AS document_id,
                chunk.page_number AS page_number,
                chunk.content AS content,
                document.arxiv_id AS arxiv_id,
                document.title AS title,
                CASE WHEN document.arxiv_id IS NULL THEN NULL
                     ELSE 'https://arxiv.org/abs/' + document.arxiv_id END AS source_url,
                matched_concepts,
                related_concepts,
                graph_neighbors,
                (size(matched_concepts) * 2 + graph_neighbors) AS graph_score
            ORDER BY graph_score DESC, chunk.id
            LIMIT $limit
            """,
            terms=terms,
            limit=top_k,
        )
        return [record.data() async for record in result]
