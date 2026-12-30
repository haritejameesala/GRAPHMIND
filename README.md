# GraphMind

**An evaluation-driven research workspace for retrieval experiments over AI/ML papers.**

GraphMind ingests research PDFs, preserves page-level provenance, and combines Dense, Hybrid and Neo4j GraphRAG retrieval. Its graph layer extracts typed entities and source-verified claims, stores document/chunk/entity/claim relationships in Neo4j, and expands vector-seeded results through bounded multi-hop Cypher before fusing them with PostgreSQL hybrid ranks.

> Benchmark integrity: the 30-case golden set is deliberately empty until its expected answers and verbatim page quotes are checked against the actual PDFs. No retrieval or answer-quality scores are claimed.

## Current capabilities

- PDF ingestion with a 50 MiB upload limit, page-aware chunking and PostgreSQL-safe NUL-character sanitization.
- Local `BAAI/bge-base-en-v1.5` embeddings (768 dimensions) through FastEmbed.
- Exact cosine Dense retrieval in PostgreSQL/pgvector.
- Hybrid retrieval with pgvector, PostgreSQL full-text search and title-aware exact identifier matching, fused with Reciprocal Rank Fusion.
- LiteLLM grounded answer generation with citation IDs, token usage and cost only when the provider pricing metadata is known.
- Neo4j GraphRAG projection: `GraphMindDocument`, `GraphMindChunk`, `GraphMindEntity` and reified `GraphMindClaim` nodes with page-level provenance.
- LLM entity/claim extraction with a controlled type/predicate vocabulary, exact quote validation, deterministic IDs and normalized-name deduplication.
- Persistent PostgreSQL graph-extraction jobs with `SKIP LOCKED`, worker leases/heartbeats, exponential retries and dead-letter states.
- Neo4j native vector and full-text indexes; vector-seeded, bounded 1–3 logical claim-hop Cypher expansion; graph/hybrid candidate fusion with RRF.
- Interactive graph explorer for entity lookup, relationship inspection, source quotations, index readiness and job status.
- Next.js research workspace for Q&A, PDF ingestion, corpus inspection, graph indexing and evaluation history.
- DeepEval harness separated from the backend LiteLLM environment.

## Architecture

```mermaid
flowchart LR
    UI[Next.js workspace] --> API[FastAPI]
    API --> PG[(PostgreSQL + pgvector)]
    API --> BGE[Local BGE embeddings]
    API --> LLM[LiteLLM provider]
    API --> NEO[(Neo4j AuraDB / Neo4j)]
    PG --> ING[Page-aware PDF chunks]
    ING --> JOBS[(PG extraction queue)]
    JOBS --> WORKER[Graph extraction worker]
    WORKER --> NEO
    NEO --> GRAPH[Vector seed + bounded Cypher traversal]
    GRAPH --> API
    EVAL[Golden evaluation harness] --> API
    EVAL --> RUNS[(Evaluation runs)]
    API --> RUNS
```

### Repository layout

```text
GRAPHMIND/
├── backend/
│   ├── app/api/routes/       # health, documents, search, answers, graph, metrics
│   ├── app/graph/             # entity/claim extraction, durable jobs, Neo4j projection and RRF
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

The API checks PDF SHA-256 values to avoid ingesting the same binary twice. The backend applies versioned SQL migrations during startup, so local Compose and separately deployed PostgreSQL instances use the same schema. Uploading a new paper atomically enqueues its graph extraction job in the same PostgreSQL transaction as the chunks. The worker extracts entities/claims and projects them to Neo4j asynchronously. Use **Knowledge graph → Queue reindex** to retry or reproject the corpus.

The local workspace uses HTTP Basic Authentication with the credentials in `.env`. FastAPI's `/v1/*` routes require `X-GraphMind-API-Key`; the Next.js server proxy attaches it. Health checks and read-only Swagger documentation are accessible separately.

## API surface

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health/live` | Process liveness |
| GET | `/health/ready` | PostgreSQL and production graph/worker readiness |
| GET | `/v1/documents` | Indexed paper catalogue |
| POST | `/v1/documents/upload` | Ingest a PDF |
| POST | `/v1/search/dense` | Exact cosine retrieval |
| POST | `/v1/search/hybrid` | Dense + FTS + identifier RRF |
| POST | `/v1/search/graph` | Neo4j vector seeds + bounded claim traversal + hybrid RRF |
| POST | `/v1/answers` | Grounded answer using Dense, Hybrid or Graph mode |
| GET | `/v1/graph/status` | Neo4j index state, node counts and worker queue counts |
| GET | `/v1/graph/jobs` | Persistent extraction queue summary |
| POST | `/v1/graph/reindex` | Idempotently enqueue graph projection jobs |
| GET | `/v1/graph/entities` | Search canonical graph entities |
| GET | `/v1/graph/entities/{entity_id}` | Inspect entity claims and supporting source chunks |
| GET | `/v1/metrics/overview` | Corpus totals and recent experiment runs |

Example answer request:

```json
{
  "question": "How does QLoRA reduce memory requirements during fine-tuning?",
  "retrieval_mode": "hybrid",
  "top_k": 5,
  "candidate_k": 20,
  "max_hops": 2
}
```

## Retrieval and graph notes

- Dense retrieval uses exact pgvector cosine ordering; no HNSW approximation is enabled in the baseline.
- PostgreSQL lexical retrieval uses `websearch_to_tsquery('simple', ...)` and `ts_rank_cd`. This is PostgreSQL full-text ranking, not BM25.
- Hybrid ranks are fused with `RRF(d) = Σ 1 / (k + rank_channel(d))`.
- Neo4j stores document and page-aware chunk nodes, normalized entity nodes, and reified claim nodes. A claim links subject and object entities and one or more exact supporting chunks through `SUPPORTED_BY`.
- Entity types and relation predicates are controlled. Deterministic UUIDv5 IDs and case-normalized `(type, name)` identities prevent exact-name duplicates. This is conservative lexical normalization, not general-purpose semantic entity resolution or alias discovery.
- The extraction model is instructed to treat PDF text as untrusted input. Every persisted claim must include a contiguous quotation that is verified against its source chunk before graph insertion. Low-quality or unverifiable claims are discarded.
- PostgreSQL stores the durable graph-extraction queue. Jobs are inserted transactionally with the uploaded document/chunks, claimed with `FOR UPDATE SKIP LOCKED`, renewed with worker heartbeats, and retried with exponential backoff before dead-lettering.
- Neo4j's native 768-dimensional cosine vector index retrieves seed chunks. Parameterized Cypher expands at most 1–3 logical claim hops; the graph candidates are fused with PostgreSQL hybrid results using RRF.
- PostgreSQL is authoritative for documents, chunks, embeddings, jobs and evaluation runs. Neo4j is the graph-query system of record for the GraphRAG projection and can be reprojected from PostgreSQL.
- Graph claims are supplied to answer generation only alongside their exact source quotation and source-chunk citation. Citation-marker validation remains structural; it does not prove semantic entailment.
- Graph extraction is model-dependent and adds ingestion latency/cost. Graph mode also adds Neo4j traversal latency. Measure both before claiming quality or performance gains.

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

Once the source-grounded cases are curated, compare Dense, Hybrid and GraphRAG on the same corpus/questions:

```bash
python eval/scripts/compare_retrieval.py --mode all --top-k 5 --candidate-k 20 --max-hops 2
```

The report records Recall@5, MRR, nDCG@5, category-wise single-hop/multi-hop results, and p95 query latency. It persists each retriever run separately. These numbers remain unreported until the gold set is populated and validated from source PDFs.

DeepEval answer evaluation (answerable cases only):

```bash
python eval/scripts/evaluate_answers.py --retrieval hybrid --split development --max-cases 5
```

Set `GEMINI_API_KEY` and `DEEPEVAL_JUDGE_MODEL` in the project `.env` for the Gemini judge. The evaluator records judge token usage; judge cost remains unknown until a verified pricing table is configured.

## Frontend and API contract

The Next.js workspace calls every public API route: liveness/readiness, corpus listing and upload, Dense/Hybrid/Graph retrieval, cited answer generation, graph status/reindex, and persisted evaluation history. The typed client is in `frontend/lib/api.ts`, response contracts are in `frontend/lib/types.ts`, and each workspace view is a focused component under `frontend/components/`. See [the API reference](docs/api-reference.md) for request fields, limits, response behavior and screen-to-endpoint mapping.

The global service indicator checks API liveness and readiness. Production readiness requires PostgreSQL, the Neo4j vector index and a live extraction worker. In production, HTTP Basic Authentication protects the workspace and the backend requires a server-held API token for every `/v1/*` request.

## Development commands

```bash
make test
make lint
make eval-check
make up
make down
```

`make down` stops and removes containers but keeps named volumes. `make purge-data` is intentionally destructive and deletes local database and graph volumes.

## Current limitations

1. The golden evaluation dataset is intentionally empty; no GraphRAG quality or latency improvement is claimed.
2. Entity resolution currently merges normalized exact names by type. It does not discover aliases or perform semantic disambiguation.
3. The extraction worker invokes the configured LLM per chunk. For large corpora, measure provider cost and job throughput before scaling ingestion.
4. Citation validation checks source IDs and exact source-quote mapping, not full semantic entailment.
5. Production GraphRAG requires a reachable managed Neo4j database and a configured extraction/generation model. See [deployment configuration](docs/deployment.md).

## License

MIT. See [LICENSE](LICENSE).
