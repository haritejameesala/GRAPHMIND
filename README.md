# GraphMind

**An evaluation-driven research workspace for retrieval experiments over AI/ML papers.**

GraphMind ingests source PDFs, preserves page provenance, retrieves evidence with Dense and Hybrid RAG, and provides an experimental Neo4j lexical entity graph. The workspace exposes paper ingestion, search, cited answer generation, graph indexing and experiment history through a Next.js UI and FastAPI API.

> Benchmark integrity: the 30-case golden set is deliberately empty until its expected answers and verbatim page quotes are checked against the actual PDFs. No retrieval or answer-quality scores are claimed.

## Current capabilities

- PDF ingestion with a 50 MiB upload limit, page-aware chunking and PostgreSQL-safe NUL-character sanitization.
- Local `BAAI/bge-base-en-v1.5` embeddings (768 dimensions) through FastEmbed.
- Exact cosine Dense retrieval in PostgreSQL/pgvector.
- Hybrid retrieval with pgvector, PostgreSQL full-text search and title-aware exact identifier matching, fused with Reciprocal Rank Fusion.
- LiteLLM grounded answer generation with citation IDs, token usage and cost only when the provider pricing metadata is known.
- Neo4j lexical entity graph: paper, chunk and concept nodes with `HAS_CHUNK` and `MENTIONS` relationships. Concept extraction is deterministic and intentionally does not claim semantic ontology quality.
- Graph-assisted passage retrieval over matched concepts and neighboring chunks.
- Next.js research workspace for Q&A, PDF ingestion, corpus inspection, graph indexing and evaluation history.
- DeepEval harness separated from the backend LiteLLM environment.

## Architecture

```mermaid
flowchart LR
    UI[Next.js workspace] --> API[FastAPI]
    API --> PG[(PostgreSQL + pgvector)]
    API --> BGE[Local BGE embeddings]
    API --> LLM[LiteLLM provider]
    API --> NEO[(Neo4j)]
    PG --> ING[Page-aware PDF chunks]
    ING --> NEO
    EVAL[Golden evaluation harness] --> API
    EVAL --> RUNS[(Evaluation runs)]
    API --> RUNS
```

### Repository layout

```text
GRAPHMIND/
├── backend/
│   ├── app/api/routes/       # health, documents, search, answers, graph, metrics
│   ├── app/graph/             # deterministic concept extraction and Neo4j index
│   ├── app/ingestion/         # PDF extraction and page-aware chunking
│   ├── app/retrieval/         # Dense and Hybrid retrieval
│   ├── app/generation/        # LiteLLM grounded answers
│   └── tests/
├── frontend/                 # Next.js + TypeScript research workspace
├── eval/                     # golden set, retrieval metrics and DeepEval
├── backend/app/db/migrations/ # Versioned PostgreSQL schema migrations
├── docs/
├── docker-compose.yml
└── Makefile
```

## Run locally

Requirements: Docker Desktop with WSL2 integration, Docker Compose v2, Git and a Linux shell.

1. Pull the repository and create local configuration:

```bash
git pull origin main
cp .env.example .env
```

2. Keep the local-only values for `API_AUTH_TOKEN`, `WORKSPACE_USERNAME` and `WORKSPACE_PASSWORD` for local testing. Replace them with strong, unique values before deployment. The browser talks to a same-origin Next.js proxy; the proxy adds the backend API key on the server, so that key is not shipped to browser JavaScript.

3. Set `LLM_MODEL` and the corresponding provider key only when you want to generate answers. Supported LiteLLM model prefixes depend on the configured provider; examples include `gemini/...` and `xai/...`.

4. Start the stack:

```bash
docker compose up --build -d
docker compose ps
```

Services:

| Service | URL / port |
|---|---|
| Next.js workspace | http://localhost:3001 |
| FastAPI + Swagger | http://localhost:8000/docs |
| PostgreSQL | localhost:55433 |
| Neo4j Browser | http://localhost:7474 |
| Neo4j Bolt | localhost:7687 |

Default local Neo4j credentials are in `.env.example`. Change them before exposing Neo4j beyond localhost. PostgreSQL, embedding-model and Neo4j data are stored in named Docker volumes.

### Python environments

Backend:

```bash
python3 -m venv ~/.venvs/graphmind-backend
source ~/.venvs/graphmind-backend/bin/activate
python -m pip install -e "./backend[dev]"
python -m pip check
```

Evaluation:

```bash
python3 -m venv ~/.venvs/graphmind-eval
source ~/.venvs/graphmind-eval/bin/activate
python -m pip install -r eval/requirements.txt
python -m pip check
```

### Ingest papers

Open http://localhost:3001 and use **Corpus → Upload a research paper**, or use Swagger `POST /v1/documents/upload`. The endpoint accepts text-based PDFs up to 50 MiB and preserves the original PDF page number on each chunk. Scanned PDFs requiring OCR are not supported.

The API checks PDF SHA-256 values to avoid ingesting the same binary twice. The backend applies versioned SQL migrations during startup, so local Compose and separately deployed PostgreSQL instances use the same schema. Adding papers does not automatically rebuild the Neo4j index; use **Knowledge graph → Rebuild graph index** after ingestion.

The local workspace uses HTTP Basic Authentication with the credentials in `.env`. FastAPI's `/v1/*` routes require `X-GraphMind-API-Key`; the Next.js server proxy attaches it. Health checks and read-only Swagger documentation are accessible separately.

## API surface

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health/live` | Process liveness |
| GET | `/health/ready` | PostgreSQL readiness |
| GET | `/v1/documents` | Indexed paper catalogue |
| POST | `/v1/documents/upload` | Ingest a PDF |
| POST | `/v1/search/dense` | Exact cosine retrieval |
| POST | `/v1/search/hybrid` | Dense + FTS + identifier RRF |
| POST | `/v1/search/graph` | Neo4j graph-assisted retrieval |
| POST | `/v1/answers` | Grounded answer using Dense, Hybrid or Graph mode |
| GET | `/v1/graph/status` | Graph index counts |
| POST | `/v1/graph/reindex` | Rebuild GraphMind-labelled Neo4j nodes |
| GET | `/v1/metrics/overview` | Corpus totals and recent experiment runs |

Example answer request:

```json
{
  "question": "How does QLoRA reduce memory requirements during fine-tuning?",
  "retrieval_mode": "hybrid",
  "top_k": 5,
  "candidate_k": 20
}
```

## Retrieval and graph notes

- Dense retrieval uses exact pgvector cosine ordering; no HNSW approximation is enabled in the baseline.
- PostgreSQL lexical retrieval uses `websearch_to_tsquery('simple', ...)` and `ts_rank_cd`. This is PostgreSQL full-text ranking, not BM25.
- Hybrid ranks are fused with `RRF(d) = Σ 1 / (k + rank_channel(d))`.
- The graph index currently links research papers to page-aware chunks and chunks to normalized title terms and technical tokens. Query-time graph retrieval matches these concepts and expands through co-mentioned concepts. This is a deterministic graph-assisted baseline, not an LLM-extracted entity/relation ontology.
- The graph index is derived from PostgreSQL. PostgreSQL remains the source of truth.
- Citation-marker validation confirms that answer markers refer to retrieved passages; it does not prove semantic entailment. Faithfulness evaluation is separate.

## Evaluation

The target benchmark composition is:

- 10 single-hop questions.
- 15 multi-hop questions.
- 5 unanswerable questions.
- 24 development and 6 held-out cases.

Each answerable case needs an expected answer, atomic claims, exact PDF page and verbatim supporting quote. Do not fill the held-out split from model memory or use it for tuning.

Validate the dataset:

```bash
python eval/scripts/validate_dataset.py
python eval/scripts/validate_dataset.py --require-complete-targets
```

Once the source-grounded cases are curated, compare Dense and Hybrid:

```bash
python eval/scripts/compare_retrieval.py --mode both
```

DeepEval answer evaluation (answerable cases only):

```bash
python eval/scripts/evaluate_answers.py --retrieval hybrid --split development --max-cases 5
```

Set `GEMINI_API_KEY` and `DEEPEVAL_JUDGE_MODEL` in the project `.env` for the Gemini judge. The evaluator records judge token usage; judge cost remains unknown until a verified pricing table is configured.

## Frontend and API contract

The Next.js workspace calls every public API route: liveness/readiness, corpus listing and upload, Dense/Hybrid/Graph retrieval, cited answer generation, graph status/reindex, and persisted evaluation history. The typed client is in `frontend/lib/api.ts`, response contracts are in `frontend/lib/types.ts`, and each workspace view is a focused component under `frontend/components/`. See [the API reference](docs/api-reference.md) for request fields, limits, response behavior and screen-to-endpoint mapping.

The global service indicator checks both API liveness and PostgreSQL readiness. Neo4j availability is shown separately because graph retrieval is optional to the core API. In production, HTTP Basic Authentication protects the workspace and the backend requires a server-held API token for every `/v1/*` request.

## Development commands

```bash
make test
make lint
make eval-check
make up
make down
```

`make down` stops and removes containers but keeps named volumes. `make purge-data` is intentionally destructive and deletes local database and graph volumes.

## Roadmap

1. Validate the complete corpus and curate the source-grounded benchmark.
2. Establish Dense and Hybrid retrieval baselines.
3. Evaluate cross-encoder reranking as an independent ablation.
4. Improve graph extraction to typed entities and source-grounded relations; compare graph-assisted retrieval on multi-hop cases.
5. Add policy-based provider routing, caching, guardrails and OpenTelemetry.
6. Improve experiment visualization, deployment observability and multi-user access control.

## License

MIT. See [LICENSE](LICENSE).
