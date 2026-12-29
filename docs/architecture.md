# GraphMind architecture

## System boundaries

- **Frontend:** Next.js UI for questions, search, corpus ingestion, graph index management and experiment history. A same-origin route handler forwards API calls to FastAPI and adds a server-only API key.
- **Backend:** FastAPI request validation, retrieval orchestration, answer generation, document ingestion and metrics.
- **PostgreSQL + pgvector:** Source of truth for documents, page-aware chunks, embeddings and evaluation runs. Versioned SQL migrations are applied by the backend at startup.
- **Neo4j:** Derived graph index. PostgreSQL remains canonical; Neo4j can be rebuilt from its documents and chunks.
- **Evaluation:** Fixed golden data, retrieval metrics and separate DeepEval answer-quality metrics.

## Request topology

```mermaid
flowchart TD
    U[Researcher] --> UI[Next.js workspace]
    UI --> API[FastAPI]
    API --> PG[(PostgreSQL)]
    API --> BGE[FastEmbed BGE-base]
    API --> NEO[(Neo4j)]
    API --> LLM[LiteLLM]
    PG --> ING[PDF extraction and chunking]
    ING --> VEC[768-dimensional vectors]
    VEC --> PG
    PG --> GRAPHBUILD[Explicit graph reindex]
    GRAPHBUILD --> NEO
    EVAL[Golden set evaluator] --> API
    EVAL --> RUNS[(eval_runs)]
    API --> RUNS
```

## Database lifecycle

The backend ensures the pgvector extension exists before creating the asyncpg pool, then applies ordered SQL migrations under a PostgreSQL advisory transaction lock. Each migration and its version record commit together. The same migration files are used by local Compose and deployed PostgreSQL, so schema creation does not depend on a one-off database-container initialization step.

## Ingestion

1. Validate PDF header and enforce a 50 MiB upload boundary.
2. Extract text page by page with pypdf. Encrypted, scanned and over-page-limit documents are rejected.
3. Remove NUL characters from extracted text because PostgreSQL text values cannot contain the NUL byte.
4. Chunk within page boundaries (350 words with 50-word overlap).
5. Generate local `BAAI/bge-base-en-v1.5` embeddings (768 dimensions).
6. In one PostgreSQL transaction, create the document and insert its chunks.
7. Store the original file SHA-256 for duplicate detection.

## Dense retrieval

The query is embedded locally. PostgreSQL/pgvector orders all stored vectors by exact cosine distance. The baseline intentionally uses exact search rather than ANN so retrieval is deterministic and can serve as the initial reference.

## Hybrid retrieval

Three candidate channels run independently:

- **Dense:** pgvector cosine similarity.
- **Lexical:** PostgreSQL `websearch_to_tsquery('simple', ...)` over generated `tsvector` and GIN index, ranked with `ts_rank_cd`.
- **Identifier:** query acronyms/model/version tokens are matched against document titles and chunk bodies. Title matches rank above incidental mentions in another paper.

The candidate ranks are fused with Reciprocal Rank Fusion:

`RRF(d) = Σ 1 / (k + rank_channel(d))`

This lexical channel is not BM25. All channel ranks are returned for inspection.

## Graph-assisted retrieval

Neo4j is an optional service and the graph is a derived index. The reindex endpoint reads the existing PostgreSQL chunks and creates:

- `GraphMindDocument` nodes with arXiv ID and title.
- `GraphMindChunk` nodes with chunk ID, page number and passage text.
- `GraphMindConcept` nodes derived deterministically from paper-title terms and technical acronym/model tokens.
- `HAS_CHUNK` and `MENTIONS` relationships.

The extraction is a transparent lexical baseline, not semantic entity linking. Query terms match concept nodes, and co-mentioned concepts provide neighboring chunk expansion. Graph reindexing deletes and replaces only nodes carrying the `GraphMind*` labels; it does not mutate PostgreSQL.

The next graph milestone is typed, source-grounded relations and entity disambiguation evaluated on multi-hop questions. Do not describe the present lexical graph as a full ontology-based GraphRAG system.

## Answer generation and provenance

Dense, Hybrid and Graph modes return source chunks with paper ID, title and PDF page. LiteLLM receives the question and bounded retrieved context. The prompt treats excerpts as untrusted data and asks the model to cite each factual claim with supplied `[C#]` markers.

The structural citation verifier checks citation IDs against the retrieved context. It does not entailment-check the claims. DeepEval separately evaluates contextual relevancy, faithfulness and answer relevancy for curated answerable cases.

## API and UI

- `GET /v1/documents`: indexed catalogue and chunk/page totals.
- `GET /v1/metrics/overview`: live corpus totals and recent evaluation runs.
- `POST /v1/search/dense`, `/hybrid`, `/graph`: evidence retrieval.
- `POST /v1/answers`: answer generation over the selected retriever.
- `POST /v1/graph/reindex`: rebuild the Neo4j projection.
- Browser calls use a same-origin Next.js route handler, which forwards to FastAPI and attaches the private API key. CORS is restricted to configured origins for non-proxied clients.

## Frontend organization and API contract

The Next.js page coordinates tab selection, workspace state and refresh behavior. Typed network calls live in `frontend/lib/api.ts`; shared API models live in `frontend/lib/types.ts`; screen-specific rendering is split into `frontend/components/`. The service indicator calls both health endpoints, while graph availability and index counts come from the graph and overview routes. The complete screen-to-endpoint mapping is maintained in [the API reference](api-reference.md).

## Access control

In production, FastAPI requires a server-held API token for every `/v1/*` route. The Next.js server-side proxy adds the token; it is never embedded in browser JavaScript. Production frontend requests are protected by HTTP Basic Authentication using `WORKSPACE_USERNAME` and `WORKSPACE_PASSWORD`. Health endpoints and read-only API documentation remain outside the data API key check.

This is a single-workspace access gate, not a multi-user account system or per-user document authorization layer.

## Deliberate boundaries

- The golden set remains empty until expected answers and verbatim source quotes are verified from the PDF pages.
- There are no claimed benchmark scores until the dataset is populated and runs are persisted.
- Graph extraction is heuristic and must be evaluated before it is used as evidence of semantic relationships.
- No cross-encoder or semantic cache is enabled yet.
- Unknown model costs remain null rather than being estimated from unverified pricing.
