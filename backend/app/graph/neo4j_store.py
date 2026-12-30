from __future__ import annotations

import re
import uuid
from typing import Any

NAMESPACE = uuid.UUID("c61f25f0-4dca-4aa0-a6e6-8a67e4c3482f")
VECTOR_INDEX = "graphmind_chunk_embedding"


def stable_id(kind: str, value: str) -> str:
    return str(uuid.uuid5(NAMESPACE, f"{kind}:{value.casefold().strip()}"))


def _entity_id(entity: dict[str, str]) -> str:
    return stable_id("entity", f"{entity['type']}:{entity['name']}")


def _claim_id(claim: dict[str, Any], subject_id: str, object_id: str) -> str:
    signature = "|".join(
        [
            subject_id,
            claim["predicate"],
            object_id,
            " ".join(claim["evidence_quote"].split()).casefold(),
            claim["polarity"],
        ]
    )
    return stable_id("claim", signature)


async def initialize_graph(driver: Any, database: str) -> None:
    """Create uniqueness constraints and native Neo4j vector/full-text indexes."""
    statements = [
        (
            "CREATE CONSTRAINT graphmind_document_id IF NOT EXISTS "
            "FOR (n:GraphMindDocument) REQUIRE n.id IS UNIQUE"
        ),
        (
            "CREATE CONSTRAINT graphmind_chunk_id IF NOT EXISTS "
            "FOR (n:GraphMindChunk) REQUIRE n.id IS UNIQUE"
        ),
        (
            "CREATE CONSTRAINT graphmind_entity_id IF NOT EXISTS "
            "FOR (n:GraphMindEntity) REQUIRE n.entity_id IS UNIQUE"
        ),
        (
            "CREATE CONSTRAINT graphmind_claim_id IF NOT EXISTS "
            "FOR (n:GraphMindClaim) REQUIRE n.claim_id IS UNIQUE"
        ),
        (
            "CREATE INDEX graphmind_entity_name IF NOT EXISTS "
            "FOR (n:GraphMindEntity) ON (n.normalized_name)"
        ),
        (
            "CREATE FULLTEXT INDEX graphmind_entity_fulltext IF NOT EXISTS "
            "FOR (n:GraphMindEntity) ON EACH [n.name, n.normalized_name]"
        ),
        (
            "CREATE VECTOR INDEX graphmind_chunk_embedding IF NOT EXISTS "
            "FOR (n:GraphMindChunk) ON (n.embedding) OPTIONS {indexConfig: "
            "{`vector.dimensions`: 768, `vector.similarity_function`: 'cosine'}}"
        ),
    ]
    async with driver.session(database=database) as session:
        for statement in statements:
            result = await session.run(statement)
            await result.consume()


async def index_document(
    driver: Any,
    database: str,
    document: dict[str, Any],
    chunks: list[dict[str, Any]],
) -> dict[str, int]:
    """Idempotently replace one document's derived graph projection."""
    graph_chunks: list[dict[str, Any]] = []
    all_entities: dict[str, dict[str, Any]] = {}
    all_claims: dict[str, dict[str, Any]] = {}
    for chunk in chunks:
        embedding = chunk.get("embedding")
        if not embedding:
            raise ValueError(f"Chunk {chunk['chunk_id']} has no embedding")
        entity_map: dict[str, dict[str, Any]] = {}
        for item in chunk["extraction"]["entities"]:
            entity_id = _entity_id(item)
            entity = {
                "entity_id": entity_id,
                "name": item["name"],
                "normalized_name": item["name"].casefold(),
                "entity_type": item["type"],
            }
            entity_map[item["name"].casefold()] = entity
            all_entities[entity_id] = entity
        claim_rows: list[dict[str, Any]] = []
        for claim in chunk["extraction"]["claims"]:
            subject = entity_map.get(claim["subject"].casefold())
            object_entity = entity_map.get(claim["object"].casefold())
            if subject is None or object_entity is None:
                continue
            claim_id = _claim_id(claim, subject["entity_id"], object_entity["entity_id"])
            row = {
                "claim_id": claim_id,
                "subject_id": subject["entity_id"],
                "object_id": object_entity["entity_id"],
                "predicate": claim["predicate"],
                "evidence_quote": claim["evidence_quote"],
                "confidence": claim["confidence"],
                "polarity": claim["polarity"],
                "extractor_version": chunk["extractor_version"],
            }
            claim_rows.append(row)
            all_claims[claim_id] = row
        graph_chunks.append(
            {
                "id": str(chunk["chunk_id"]),
                "page_number": chunk.get("page_number"),
                "content": str(chunk["content"]),
                "embedding": [float(value) for value in embedding],
                "entities": list(entity_map.values()),
                "claims": claim_rows,
            }
        )

    async with driver.session(database=database) as session:
        async with await session.begin_transaction() as tx:
            result = await tx.run(
                """
                MERGE (d:GraphMindDocument {id: $document_id})
                SET d.title = $title, d.arxiv_id = $arxiv_id,
                    d.source_url = $source_url, d.extractor_version = $extractor_version,
                    d.updated_at = datetime()
                WITH d
                OPTIONAL MATCH (d)-[:HAS_CHUNK]->(old:GraphMindChunk)
                WITH collect(old) AS old_chunks
                FOREACH (old_chunk IN old_chunks | DETACH DELETE old_chunk)
                """,
                document_id=str(document["document_id"]),
                title=document.get("title") or "Untitled paper",
                arxiv_id=document.get("arxiv_id"),
                source_url=document.get("source_url"),
                extractor_version=str(document.get("extractor_version", "graphmind-claims-v1")),
            )
            await result.consume()
            result = await tx.run(
                "MATCH (claim:GraphMindClaim) "
                "WHERE NOT EXISTS { MATCH (claim)-[:SUPPORTED_BY]->() } "
                "DETACH DELETE claim"
            )
            await result.consume()
            result = await tx.run(
                "MATCH (entity:GraphMindEntity) "
                "WHERE NOT EXISTS { MATCH ()-[:MENTIONS]->(entity) } "
                "AND NOT EXISTS { MATCH (entity)-[:SUBJECT_OF]->() } "
                "AND NOT EXISTS { MATCH ()-[:OBJECT]->(entity) } DELETE entity"
            )
            await result.consume()
            for offset in range(0, len(graph_chunks), 200):
                batch = graph_chunks[offset : offset + 200]
                result = await tx.run(
                    """
                    UNWIND $rows AS row
                    MATCH (d:GraphMindDocument {id: $document_id})
                    MERGE (c:GraphMindChunk {id: row.id})
                    SET c.page_number = row.page_number, c.content = row.content,
                        c.embedding = row.embedding, c.embedding_model = $embedding_model,
                        c.embedding_version = $embedding_version
                    MERGE (d)-[:HAS_CHUNK]->(c)
                    """,
                    rows=batch,
                    document_id=str(document["document_id"]),
                    embedding_model=document.get("embedding_model", "BAAI/bge-base-en-v1.5"),
                    embedding_version=document.get("embedding_version", "v1"),
                )
                await result.consume()
                entity_rows: list[dict[str, Any]] = []
                for row in batch:
                    for entity in row["entities"]:
                        entity_rows.append({**entity, "chunk_id": row["id"]})
                if entity_rows:
                    result = await tx.run(
                        """
                        UNWIND $rows AS row
                        MERGE (e:GraphMindEntity {entity_id: row.entity_id})
                        SET e.name = row.name, e.normalized_name = row.normalized_name,
                            e.entity_type = row.entity_type, e.updated_at = datetime()
                        WITH row, e
                        MATCH (c:GraphMindChunk {id: row.chunk_id})
                        MERGE (c)-[:MENTIONS]->(e)
                        """,
                        rows=entity_rows,
                    )
                    await result.consume()
                claim_rows = [
                    {**claim, "chunk_id": row["id"]} for row in batch for claim in row["claims"]
                ]
                if claim_rows:
                    result = await tx.run(
                        """
                        UNWIND $rows AS row
                        MATCH (subject:GraphMindEntity {entity_id: row.subject_id})
                        MATCH (object:GraphMindEntity {entity_id: row.object_id})
                        MATCH (chunk:GraphMindChunk {id: row.chunk_id})
                        MERGE (claim:GraphMindClaim {claim_id: row.claim_id})
                        SET claim.predicate = row.predicate,
                            claim.evidence_quote = row.evidence_quote,
                            claim.confidence = row.confidence,
                            claim.polarity = row.polarity,
                            claim.extractor_version = row.extractor_version,
                            claim.updated_at = datetime()
                        MERGE (subject)-[:SUBJECT_OF]->(claim)
                        MERGE (claim)-[:OBJECT]->(object)
                        MERGE (claim)-[:SUPPORTED_BY]->(chunk)
                        """,
                        rows=claim_rows,
                    )
                    await result.consume()
            await tx.commit()

    return {
        "documents_indexed": 1,
        "chunks_indexed": len(graph_chunks),
        "entities_indexed": len(all_entities),
        "claims_indexed": len(all_claims),
    }


async def graph_status(driver: Any, database: str) -> dict[str, Any]:
    async with driver.session(database=database) as session:
        result = await session.run(
            """
            OPTIONAL MATCH (d:GraphMindDocument) WITH count(d) AS documents
            OPTIONAL MATCH (c:GraphMindChunk) WITH documents, count(c) AS chunks
            OPTIONAL MATCH (e:GraphMindEntity) WITH documents, chunks, count(e) AS entities
            OPTIONAL MATCH (claim:GraphMindClaim)
            RETURN documents, chunks, entities, count(claim) AS claims
            """
        )
        record = await result.single()
        index_result = await session.run(
            "SHOW VECTOR INDEXES YIELD name, state WHERE name = $name RETURN state",
            name=VECTOR_INDEX,
        )
        index_record = await index_result.single()
        fulltext_result = await session.run(
            "SHOW FULLTEXT INDEXES YIELD name, state WHERE name = $name RETURN state",
            name="graphmind_entity_fulltext",
        )
        fulltext_record = await fulltext_result.single()
    vector_state = index_record["state"] if index_record else "missing"
    fulltext_state = fulltext_record["state"] if fulltext_record else "missing"
    return {
        "status": (
            "ready" if vector_state == "ONLINE" and fulltext_state == "ONLINE" else "indexing"
        ),
        "documents_indexed": int(record["documents"] or 0),
        "chunks_indexed": int(record["chunks"] or 0),
        "entities_indexed": int(record["entities"] or 0),
        "claims_indexed": int(record["claims"] or 0),
        "vector_index_state": vector_state,
        "fulltext_index_state": fulltext_state,
    }


async def graph_search(
    driver: Any,
    database: str,
    query_embedding: list[float],
    *,
    top_k: int = 5,
    candidate_k: int = 20,
    max_hops: int = 2,
) -> list[dict[str, Any]]:
    """Seed from Neo4j's native vector index and expand through bounded claim paths."""
    if not 1 <= max_hops <= 3:
        raise ValueError("max_hops must be between 1 and 3")
    if not 1 <= top_k <= 20 or not top_k <= candidate_k <= 100:
        raise ValueError("Invalid GraphRAG candidate limits")
    relationship_limit = {1: 2, 2: 4, 3: 6}[max_hops]
    cypher = f"""
        CALL db.index.vector.queryNodes($index_name, $candidate_k, $embedding)
        YIELD node AS seed_chunk, score
        MATCH (seed_chunk)-[:MENTIONS]->(seed_entity:GraphMindEntity)
        MATCH path=(seed_entity)-[
            :SUBJECT_OF|OBJECT*1..{relationship_limit}
        ]-(related_entity:GraphMindEntity)
        WHERE seed_entity.entity_id <> related_entity.entity_id
          AND ALL(node IN nodes(path) WHERE node:GraphMindEntity OR node:GraphMindClaim)
        WITH seed_chunk, score, seed_entity, related_entity,
             [node IN nodes(path) WHERE node:GraphMindClaim] AS path_claims
        MATCH (related_entity)<-[:MENTIONS]-(context_chunk:GraphMindChunk)
              <-[:HAS_CHUNK]-(document:GraphMindDocument)
        UNWIND path_claims AS path_claim
        MATCH (subject:GraphMindEntity)-[:SUBJECT_OF]->(path_claim)
              -[:OBJECT]->(object:GraphMindEntity)
        OPTIONAL MATCH (path_claim)-[:SUPPORTED_BY]->(proof_chunk:GraphMindChunk)
                       <-[:HAS_CHUNK]-(proof_document:GraphMindDocument)
        WITH context_chunk, document, max(score) AS vector_score,
             collect(DISTINCT seed_chunk.id) AS seed_chunk_ids,
             collect(DISTINCT seed_entity.name) AS seed_entities,
             collect(DISTINCT related_entity.name) AS connected_entities,
             collect(DISTINCT {{
                 subject: subject.name,
                 predicate: path_claim.predicate,
                 object: object.name,
                 evidence_quote: path_claim.evidence_quote,
                 confidence: path_claim.confidence,
                 polarity: path_claim.polarity,
                 source_title: proof_document.title,
                 source_page: proof_chunk.page_number,
                 source_chunk_id: proof_chunk.id,
                 source_document_id: proof_document.id,
                 source_url: proof_document.source_url,
                 source_arxiv_id: proof_document.arxiv_id
             }}) AS graph_claims
        RETURN context_chunk.id AS chunk_id,
               document.id AS document_id,
               document.title AS title,
               document.arxiv_id AS arxiv_id,
               document.source_url AS source_url,
               context_chunk.page_number AS page_number,
               context_chunk.content AS content,
               vector_score,
               seed_chunk_ids,
               seed_entities,
               connected_entities,
               graph_claims,
               size(graph_claims) AS graph_score
        ORDER BY graph_score DESC, vector_score DESC, chunk_id
        LIMIT $top_k
    """
    async with driver.session(database=database) as session:
        result = await session.run(
            cypher,
            index_name=VECTOR_INDEX,
            candidate_k=candidate_k,
            embedding=[float(value) for value in query_embedding],
            top_k=top_k,
        )
        return [record.data() async for record in result]


async def search_entities(
    driver: Any, database: str, query: str, limit: int = 20
) -> list[dict[str, Any]]:
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    terms = re.findall(r"[A-Za-z0-9]+", query)
    async with driver.session(database=database) as session:
        if terms:
            lucene_query = " AND ".join(f'"{term}"' for term in terms)
            result = await session.run(
                """
                CALL db.index.fulltext.queryNodes($index_name, $query)
                YIELD node AS entity, score
                OPTIONAL MATCH (entity)-[:SUBJECT_OF|OBJECT]-(claim:GraphMindClaim)
                OPTIONAL MATCH (claim)-[:SUPPORTED_BY]->(chunk:GraphMindChunk)
                RETURN entity.entity_id AS entity_id, entity.name AS name,
                       entity.entity_type AS entity_type,
                       count(DISTINCT claim) AS relationship_count,
                       count(DISTINCT chunk) AS evidence_chunks,
                       max(score) AS search_score
                ORDER BY search_score DESC, evidence_chunks DESC, name
                LIMIT $limit
                """,
                index_name="graphmind_entity_fulltext",
                query=lucene_query,
                limit=limit,
            )
        else:
            result = await session.run(
                """
                MATCH (entity:GraphMindEntity)
                OPTIONAL MATCH (entity)-[:SUBJECT_OF|OBJECT]-(claim:GraphMindClaim)
                OPTIONAL MATCH (claim)-[:SUPPORTED_BY]->(chunk:GraphMindChunk)
                RETURN entity.entity_id AS entity_id, entity.name AS name,
                       entity.entity_type AS entity_type,
                       count(DISTINCT claim) AS relationship_count,
                       count(DISTINCT chunk) AS evidence_chunks,
                       0.0 AS search_score
                ORDER BY evidence_chunks DESC, relationship_count DESC, name
                LIMIT $limit
                """,
                limit=limit,
            )
        return [record.data() async for record in result]


async def get_entity_detail(
    driver: Any,
    database: str,
    entity_id: str,
) -> dict[str, Any] | None:
    async with driver.session(database=database) as session:
        entity_result = await session.run(
            "MATCH (e:GraphMindEntity {entity_id: $id}) "
            "RETURN e.entity_id AS entity_id, e.name AS name, "
            "e.entity_type AS entity_type",
            id=entity_id,
        )
        entity = await entity_result.single()
        if entity is None:
            return None
        result = await session.run(
            """
            MATCH (subject:GraphMindEntity)-[:SUBJECT_OF]->(claim:GraphMindClaim)
                  -[:OBJECT]->(object:GraphMindEntity)
            WHERE subject.entity_id = $id OR object.entity_id = $id
            OPTIONAL MATCH (claim)-[:SUPPORTED_BY]->(chunk:GraphMindChunk)
                           <-[:HAS_CHUNK]-(document:GraphMindDocument)
            RETURN subject.name AS subject, claim.predicate AS predicate,
                   object.name AS object, claim.confidence AS confidence,
                   claim.polarity AS polarity, claim.evidence_quote AS evidence_quote,
                   collect(DISTINCT {title: document.title, page_number: chunk.page_number,
                                     chunk_id: chunk.id, document_id: document.id}) AS sources
            ORDER BY predicate, object
            LIMIT 100
            """,
            id=entity_id,
        )
        return {**entity.data(), "relationships": [record.data() async for record in result]}
