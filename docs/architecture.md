# GraphMind architecture

## Current implementation boundary

Stage 1 provides local infrastructure, a FastAPI shell, database schema, a separate frontend and the evaluation-data contract.

Stage 2 adds page-aware PDF text ingestion, local BGE embeddings and exact pgvector retrieval. The API does not send PDF text to a hosted embedding provider.

## Repository ownership

- `backend/`: HTTP APIs, configuration, database access, ingestion, embeddings and retrieval. The frontend never connects directly to the database.
- `frontend/`: user interface only; calls the backend over HTTP.
- `eval/`: fixed source-grounded benchmark, schemas, runners and experiment reports; independent of the UI.
- `infra/`: local service configuration and database initialization.
- `docs/`: architecture decisions, data contracts and milestones.

## Local topology

```mermaid
flowchart TD
    Browser[Next.js frontend :3001] --> API[FastAPI :8000]
    API --> PDF[PDF extraction and page-aware chunks]
    PDF --> EMB[Local FastEmbed BGE-base 768d]
    EMB --> DB[(PostgreSQL 16 + pgvector :55433)]
    Query[Research question] --> QEMB[Local query embedding]
    QEMB --> DENSE[Exact cosine top-k]
    DB --> DENSE
    DENSE --> Results[Source pages and similarity]
    EVAL[Golden evaluation runner] --> API
    EVAL --> DB
```

## Dense RAG baseline

1. Upload a text PDF (20 MiB maximum).
2. Extract text page by page; scanned and encrypted PDFs are rejected.
3. Split pages into 350-word chunks with a 50-word overlap. Chunks never cross page boundaries.
4. Embed with `BAAI/bge-base-en-v1.5` through FastEmbed/ONNX Runtime (768 dimensions).
5. Store chunk text, PDF page, paper metadata, source checksum and embedding in PostgreSQL.
6. Embed the query locally and retrieve exact top-k by cosine distance.
7. Return chunk IDs, paper ID, title, source URL, page and similarity.

This stage is a retrieval baseline, not yet a complete generative RAG answer pipeline. Answer faithfulness and generation cost are intentionally unreported.

## Upgrade policy

Every new retrieval mode is an experiment against the same frozen dataset and corpus snapshot. Report retrieval metrics separately from answer metrics. Store code commit, model IDs, dataset version, corpus version and configuration with every run.
