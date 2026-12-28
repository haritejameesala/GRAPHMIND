# ADR 0001: Local-first Dense RAG baseline

- Status: Accepted
- Date: 2026-12-28

## Context

GraphMind will evolve from Dense RAG to Hybrid Retrieval and GraphRAG. If multiple retrieval and infrastructure components are introduced before the first baseline, later improvements cannot be attributed to a specific change.

## Decision

1. Keep backend and frontend as independent applications.
2. Use Docker Compose for local development.
3. Use PostgreSQL 16 with pgvector as the only stateful service in Stage 1.
4. Store BGE-base embeddings as vector(768), with model/version metadata.
5. Use exact vector search for the initial Dense RAG experiment; do not create an approximate HNSW index yet.
6. Keep a fixed, source-grounded golden dataset and record experiment configuration and commit SHA.
7. Add Neo4j, Redis, Hybrid retrieval, reranking and the LLM gateway only in their planned milestones.

## Consequences

The initial system is intentionally less feature-rich. It is easier to run, explain and benchmark. Every later addition can be evaluated against the same baseline.

## Revisit when

- Exact vector search misses a measured latency budget.
- Evaluation shows identifier or keyword failures that dense retrieval cannot address.
- Multi-hop questions demonstrate a measurable need for graph traversal.
