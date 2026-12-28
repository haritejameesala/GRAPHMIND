# GraphMind architecture

## Current implementation boundary

Stage 1 provides local infrastructure, an API shell, database schema, frontend shell and evaluation-data contract. It does not yet implement PDF ingestion, embeddings, retrieval, LLM calls, Neo4j or Redis.

## Repository ownership

- `backend/`: HTTP APIs, configuration, database access and later ingestion, chunking, embeddings, retrieval and generation. The frontend never connects directly to the database.
- `frontend/`: user interface only; calls the backend over HTTP.
- `eval/`: fixed source-grounded benchmark, schemas, runners and experiment reports; independent of the UI.
- `infra/`: local service configuration and database initialization.
- `docs/`: architecture decisions, data contracts and milestones.

## Stage 1 topology

```mermaid
flowchart TD
    Browser[Next.js frontend :3000] --> API[FastAPI :8000]
    API --> DB[(PostgreSQL 16 + pgvector :5432)]
    DB --> DOC[documents]
    DB --> CHUNKS[chunks: vector(768)]
    DB --> EXP[eval_runs]
    EVAL[Golden dataset validator] --> JSON[eval/golden_set.json]
```

Only PostgreSQL is started as a stateful dependency in Stage 1. Neo4j belongs to GraphRAG; Redis belongs to caching/rate limiting. Starting them now would add operational work without supporting the Dense RAG baseline.

## Dense RAG baseline (Stage 2)

1. Extract PDF text with page provenance.
2. Chunk text while preserving paper ID and page number.
3. Embed using `BAAI/bge-base-en-v1.5` (768 dimensions).
4. Store chunks and vectors in PostgreSQL.
5. Embed the query locally.
6. Retrieve exact top-k by cosine distance.
7. Generate an answer from retrieved context and attach source citations.
8. Record retrieval and generation measurements.

No lexical search, graph traversal, cross-encoder or semantic cache is active in the baseline.

## Upgrade policy

Every new retrieval mode is an experiment against the same frozen dataset and corpus snapshot. Report retrieval metrics separately from answer metrics. Store code commit, model IDs, dataset version, corpus version and configuration with every run.
