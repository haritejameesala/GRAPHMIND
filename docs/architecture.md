# GraphMind architecture

## Current implementation

GraphMind has independent backend/frontend applications, local Postgres/pgvector infrastructure, page-aware PDF ingestion, FastEmbed BGE-base embeddings, Dense retrieval, Hybrid retrieval with RRF and LiteLLM answer generation. A DeepEval harness evaluates answer quality.

## Repository ownership

- `backend/`: APIs, database access, ingestion, embeddings, retrieval and answer generation.
- `frontend/`: UI only; calls FastAPI over HTTP.
- `eval/`: fixed, source-grounded benchmark, retrieval metrics and DeepEval answer evaluation.
- `infra/`: local services and SQL initialization.
- `docs/`: architecture and milestone records.

## Retrieval topology

```mermaid
flowchart TD
    Q[Research question] --> E[Local BGE query embedding]
    Q --> F[PostgreSQL full-text search]
    Q --> I[Technical identifier extraction]
    E --> D[Exact pgvector top-k]
    D --> RRF[Reciprocal Rank Fusion]
    F --> RRF
    I --> RRF
    RRF --> CTX[Ranked evidence chunks]
    CTX --> LLM[LiteLLM configured provider/model]
    LLM --> ANS[Grounded answer with C1... citations]
    ANS --> CV[Structural citation-marker check]
    CV --> OUT[Answer + source metadata + token/cost telemetry]
```

## Dense baseline

1. Extract PDF text page by page.
2. Chunk within pages while preserving PDF page provenance.
3. Embed using local `BAAI/bge-base-en-v1.5` (768 dimensions).
4. Store vectors and metadata in PostgreSQL.
5. Embed the query and retrieve exact cosine top-k.

No approximate HNSW index is used in the baseline.

## Hybrid retrieval

Hybrid retrieval runs three independent candidate channels:

- Dense: pgvector cosine similarity.
- Lexical: PostgreSQL `websearch_to_tsquery('simple', ...)` against the generated `tsvector` and GIN index.
- Identifier: exact, case-insensitive substring matching for acronym, mixed-case, versioned and hyphenated identifiers extracted from the query.

Ranks are fused with Reciprocal Rank Fusion:

`RRF(d) = Σ 1 / (k + rank_channel(d))`

The default RRF constant is 60. The response preserves each channel rank for debugging. This is not BM25; PostgreSQL FTS is a lexical ranker based on `ts_rank_cd`.

## Answer generation and evaluation

LiteLLM is used as a provider-call adapter. The model ID is configured with `LLM_MODEL`; API keys are read from environment variables. Retrieved documents are treated as untrusted data. The answer prompt requests citation IDs assigned to retrieved chunks.

The citation verifier checks that citation markers refer to retrieved context IDs. This is structural validation only; it does not prove semantic entailment. DeepEval separately scores contextual relevancy, faithfulness and answer relevancy using a configurable judge model.

## Deliberate boundaries

- The benchmark must be curated and cited from actual PDFs; it is not generated from model memory.
- Unanswerable-case refusal evaluation is a separate metric to add.
- Semantic caching, Neo4j GraphRAG and cross-encoder reranking are not enabled until their ablations are run.
- Model costs are reported only when LiteLLM has pricing metadata; unknown costs remain null.
