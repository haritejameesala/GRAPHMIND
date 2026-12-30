# GraphMind API reference

The FastAPI service is the contract between the Next.js workspace and the retrieval backend. Browser calls use the same-origin Next.js proxy at `/api/graphmind/*`; the server proxy adds `X-GraphMind-API-Key` before forwarding to FastAPI. Interactive Swagger documentation is available at `http://localhost:8000/docs` when the local stack is running.

All request and response bodies use JSON unless the endpoint is marked as a multipart PDF upload. IDs are returned as strings. Validation errors use HTTP 422; unavailable dependencies generally return HTTP 503. In production, `/v1/*` routes require the backend API key. Health endpoints and Swagger documentation are not covered by that API-key check.

## Health

| Method | Path | Purpose | Workspace usage |
|---|---|---|---|
| GET | `/health/live` | Confirms that the API process is responding. | Header service indicator |
| GET | `/health/ready` | Checks PostgreSQL, Neo4j vector-index readiness and the extraction worker in production. | Header service indicator |

In local development readiness checks PostgreSQL and reports graph worker state. In production, readiness requires PostgreSQL, an online Neo4j vector index and a running graph extraction worker.

## Corpus

### GET `/v1/documents`

Query parameter: `limit` (integer, 1–250; default 100).

Returns `documents` and `count`. Each document includes its ID, arXiv ID, title, publication year, source URL, creation time, chunk count and number of pages with extracted text.

**Workspace:** Corpus catalogue and recent-paper overview.

### POST `/v1/documents/upload`

Content type: `multipart/form-data`.

| Field | Required | Constraints |
|---|---|---|
| `file` | Yes | PDF, up to 50 MiB |
| `title` | Yes | 2–300 characters |
| `arxiv_id` | No | Modern arXiv identifier format |
| `publication_year` | No | Integer from 1900 to 2100 |

The endpoint validates and extracts text page by page, creates page-bounded chunks, generates local BGE embeddings, checks the file SHA-256 for duplicates and persists the document, chunks and idempotent graph extraction job in one PostgreSQL transaction. The response includes `graph_job_id` and `graph_job_status`. A worker asynchronously extracts entities/claims and writes the Neo4j projection. The uploaded PDF binary is not retained.

**Workspace:** Corpus upload form. A successful upload refreshes corpus metrics and the document catalogue. Graph extraction starts asynchronously. The Knowledge graph view shows the persistent job counts.

## Retrieval

The search endpoints accept JSON with `query` (3–2,000 characters) and `top_k` (1–20).

| Method | Path | Additional fields | Retrieval behavior | Workspace usage |
|---|---|---|---|---|
| POST | `/v1/search/dense` | None | Exact pgvector cosine retrieval | Research assistant · Dense |
| POST | `/v1/search/hybrid` | `candidate_k` (5–100), `rrf_k` (1–200) | Dense + PostgreSQL full-text + identifier channels, fused by RRF | Research assistant · Hybrid |
| POST | `/v1/search/graph` | `candidate_k` (5–100), `rrf_k` (1–200), `max_hops` (1–3) | Neo4j vector seeds + bounded claim paths, fused with PostgreSQL Hybrid by RRF | Research assistant · Graph |

Each search response contains a `results` array with the paper, page, source URL, passage text and retrieval-specific scores or metadata. Hybrid search uses PostgreSQL `ts_rank_cd` for its full-text channel; it is not BM25.

The graph search response includes graph/hybrid candidate counts, connected entity names and source-backed claims. A claim includes its exact evidence quote, source chunk/document IDs and source page. Graph candidates are deduplicated and fused with PostgreSQL Hybrid using RRF. The hop limit applies to claim traversal and is bounded to 1–3 logical hops.

## Answer generation

### POST `/v1/answers`

Example request:

```json
{
  "question": "How does QLoRA reduce memory requirements during fine-tuning?",
  "retrieval_mode": "hybrid",
  "top_k": 5,
  "candidate_k": 20
}
```

`retrieval_mode` is one of `dense`, `hybrid` or `graph`. `max_hops` optionally controls GraphRAG traversal (1–3, default 2). The backend retrieves page-aware passages and calls the configured LiteLLM provider. The response includes the answer, retrieval mode, model, source citations, token usage, known estimated cost and a structural citation-marker check.

The citation check verifies that cited IDs exist in the retrieved context. It does not establish semantic entailment. Configure `LLM_MODEL` and the matching provider key to enable generation.

**Workspace:** Research assistant · Generate answer.

## Graph index

| Method | Path | Purpose | Workspace usage |
|---|---|---|---|
| GET | `/v1/graph/status` | Neo4j connection/index state, document/chunk/entity/claim counts, vector/full-text index states and extraction queue summary. | Overview and Knowledge graph views |
| GET | `/v1/graph/jobs` | Counts queued, processing, retrying, completed and dead jobs. | Knowledge graph job strip |
| POST | `/v1/graph/reindex` | Idempotently queue/requeue graph projection jobs for corpus documents. Does not delete the existing graph. | Knowledge graph · Queue reindex |
| GET | `/v1/graph/entities?q=...&limit=...` | Search graph entities and return relation/evidence counts. | Knowledge graph entity explorer |
| GET | `/v1/graph/entities/{entity_id}` | Return incoming/outgoing claims and their supporting document/page references. | Knowledge graph entity detail |

PostgreSQL remains authoritative for documents, chunks, embeddings, durable jobs and evaluation runs. Neo4j is the graph retrieval store. Reindexing queues idempotent projection work and leaves the previous graph available until each document is successfully reprojected.

## Metrics and experiment history

### GET `/v1/metrics/overview`

Returns current corpus totals, graph availability, the most recent persisted evaluation runs, and golden-dataset curation metadata.

**Workspace:** Overview cards and Experiments history.

The API reports the configured benchmark curation count. It must remain at zero until source-grounded cases have been checked against the PDFs. The current frontend presents stored history; it does not run a long-lived benchmark inside the API worker. Run the evaluation scripts from the project root after the dataset is curated.

## Frontend-to-API wiring

The frontend API client is centralized in `frontend/lib/api.ts`; shared response contracts are in `frontend/lib/types.ts`. Screen components live under `frontend/components/`. The main page coordinates state and refreshes.

| Frontend view | API calls |
|---|---|
| Global service indicator | `GET /health/live`, `GET /health/ready` |
| Overview | `GET /v1/metrics/overview`, `GET /v1/documents`, `GET /v1/graph/status` |
| Research assistant | `POST /v1/search/dense`, `POST /v1/search/hybrid`, `POST /v1/search/graph`, `POST /v1/answers` |
| Knowledge graph entity browser | `GET /v1/graph/entities`, `GET /v1/graph/entities/{entity_id}` |
| Knowledge graph job controls | `GET /v1/graph/jobs`, `POST /v1/graph/reindex` |
| Corpus | `GET /v1/documents`, `POST /v1/documents/upload` |
| Knowledge graph | `GET /v1/graph/status`, `POST /v1/graph/reindex` |
| Experiments | `GET /v1/metrics/overview` |

The deployed single-workspace UI is protected by HTTP Basic Authentication. The frontend proxy holds the API key server-side; browser JavaScript never receives it. FastAPI rejects unauthenticated `/v1/*` requests. Neo4j should remain private and should not receive a public domain. This is a single-workspace access gate, not multi-user accounts or per-user document authorization.
