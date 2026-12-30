from __future__ import annotations

import asyncio
import os
import time
import uuid

import pytest
from neo4j import AsyncGraphDatabase

from app.graph.neo4j_store import (
    graph_search,
    graph_status,
    index_document,
    initialize_graph,
)


@pytest.mark.skipif(not os.getenv("NEO4J_URI"), reason="requires a live Neo4j service")
def test_neo4j_vector_seed_claim_traversal_and_provenance() -> None:
    async def scenario() -> None:
        uri = os.environ["NEO4J_URI"]
        username = os.getenv("NEO4J_USERNAME", "neo4j")
        password = os.getenv("NEO4J_PASSWORD", "test-password")
        database = os.getenv("NEO4J_DATABASE", "neo4j")
        driver = AsyncGraphDatabase.driver(uri, auth=(username, password))
        document_a = str(uuid.uuid4())
        document_b = str(uuid.uuid4())
        chunk_a = str(uuid.uuid4())
        chunk_b = str(uuid.uuid4())
        embedding = [1.0] + [0.0] * 767
        try:
            await driver.verify_connectivity()
            await initialize_graph(driver, database)

            await index_document(
                driver,
                database,
                {
                    "document_id": document_a,
                    "title": "Paper introducing Method A",
                    "arxiv_id": "2601.00001",
                    "source_url": "https://arxiv.org/abs/2601.00001",
                    "extractor_version": "test-v1",
                },
                [
                    {
                        "chunk_id": chunk_a,
                        "page_number": 2,
                        "content": (
                            "Method A is evaluated on Dataset B in the reported experiments."
                        ),
                        "embedding": embedding,
                        "extractor_version": "test-v1",
                        "extraction": {
                            "entities": [
                                {"name": "Method A", "type": "METHOD"},
                                {"name": "Dataset B", "type": "DATASET"},
                            ],
                            "claims": [
                                {
                                    "subject": "Method A",
                                    "predicate": "EVALUATED_ON",
                                    "object": "Dataset B",
                                    "evidence_quote": (
                                        "Method A is evaluated on Dataset B in the reported "
                                        "experiments."
                                    ),
                                    "confidence": 0.95,
                                    "polarity": "ASSERTED",
                                }
                            ],
                        },
                    }
                ],
            )
            await index_document(
                driver,
                database,
                {
                    "document_id": document_b,
                    "title": "Paper describing Dataset B",
                    "arxiv_id": "2601.00002",
                    "source_url": "https://arxiv.org/abs/2601.00002",
                    "extractor_version": "test-v1",
                },
                [
                    {
                        "chunk_id": chunk_b,
                        "page_number": 7,
                        "content": "Dataset B contains 10,000 annotated research examples.",
                        "embedding": embedding,
                        "extractor_version": "test-v1",
                        "extraction": {
                            "entities": [{"name": "Dataset B", "type": "DATASET"}],
                            "claims": [],
                        },
                    }
                ],
            )

            deadline = time.monotonic() + 90
            status = await graph_status(driver, database)
            while status["status"] != "ready" and time.monotonic() < deadline:
                await asyncio.sleep(1)
                status = await graph_status(driver, database)
            assert status["vector_index_state"] == "ONLINE"
            assert status["fulltext_index_state"] == "ONLINE"

            results = await graph_search(
                driver,
                database,
                embedding,
                top_k=10,
                candidate_k=20,
                max_hops=1,
            )
            expanded = [row for row in results if row["chunk_id"] == chunk_b]
            assert expanded, "Neo4j vector seed did not expand to the connected dataset passage"
            claims = expanded[0]["graph_claims"]
            assert any(
                claim["subject"] == "Method A"
                and claim["predicate"] == "EVALUATED_ON"
                and claim["object"] == "Dataset B"
                and claim["source_chunk_id"] == chunk_a
                and claim["source_document_id"] == document_a
                and claim["source_page"] == 2
                for claim in claims
            )
        finally:
            async with driver.session(database=database) as session:
                await session.run(
                    "MATCH (d:GraphMindDocument) WHERE d.id IN $ids DETACH DELETE d",
                    ids=[document_a, document_b],
                )
                await session.run(
                    "MATCH (claim:GraphMindClaim) "
                    "WHERE NOT EXISTS { MATCH (claim)-[:SUPPORTED_BY]->() } DETACH DELETE claim"
                )
                await session.run(
                    "MATCH (entity:GraphMindEntity) "
                    "WHERE NOT EXISTS { MATCH ()-[:MENTIONS]->(entity) } "
                    "AND NOT EXISTS { MATCH (entity)-[:SUBJECT_OF]->() } "
                    "AND NOT EXISTS { MATCH ()-[:OBJECT]->(entity) } DELETE entity"
                )
            await driver.close()

    asyncio.run(scenario())
