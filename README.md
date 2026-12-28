# GraphMind

**An evaluation-driven research knowledge platform built incrementally from Dense RAG to Hybrid Retrieval and GraphRAG.**

GraphMind answers questions over AI/ML research papers with traceable evidence. The project is built around one rule: every retrieval or infrastructure upgrade must be measured against a fixed golden evaluation set.

## Current status

**Stage 1 — foundation and evaluation contracts.** The repository is being scaffolded. The benchmark schema is in place, but the golden set is intentionally unpopulated until each question has been checked against the source papers. No retrieval-quality results are claimed yet.

## Architecture at a glance

```text
                         ┌─────────────────────────┐
                         │    Next.js frontend     │
                         └────────────┬────────────┘
                                      │ HTTP
                         ┌────────────▼────────────┐
                         │     FastAPI backend     │
                         │  ingestion / query API  │
                         └────────────┬────────────┘
                                      │
                         ┌────────────▼────────────┐
                         │    Dense RAG baseline   │
                         │ embed → pgvector → cite │
                         └────────────┬────────────┘
                                      │
                         ┌────────────▼────────────┐
                         │ PostgreSQL + pgvector  │
                         └─────────────────────────┘

       Later, only after evaluation: Hybrid RAG → reranking → Neo4j GraphRAG
       Later, only after evaluation: LLM gateway → guardrails → cache/cost controls
```

## Repository layout

```text
GRAPHMIND/
├── backend/                 # FastAPI application and Python tests
│   ├── app/
│   │   ├── api/routes/      # HTTP endpoints
│   │   ├── core/            # Configuration and shared settings
│   │   └── db/              # Database connectivity
│   ├── tests/
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/                # Independent Next.js + TypeScript application
│   ├── app/
│   ├── Dockerfile
│   └── package.json
├── eval/                    # Golden questions, schemas and benchmark tools
│   ├── golden_set.json
│   ├── schemas/
│   └── scripts/
├── infra/                   # Local infrastructure configuration
│   └── postgres/init/       # Database extensions and initial schema
├── docs/                    # Architecture, decisions and build stages
├── .github/workflows/       # CI checks
├── docker-compose.yml
├── .env.example
├── Makefile
└── README.md
```

## Run locally

Requirements: Docker with the Compose plugin, Git, and (for running checks outside Docker) Python 3.11+ and Node.js 22+.

```bash
cp .env.example .env
docker compose up --build
```

Services:
- Frontend: http://localhost:3000
- FastAPI: http://localhost:8000
- API docs: http://localhost:8000/docs
- PostgreSQL: localhost:5432

The database is for local development only. The example credentials must never be used in a deployed environment.

## Useful commands

```bash
make up          # Start local containers
make down        # Stop containers
make logs        # Follow service logs
make test        # Run backend tests
make lint        # Run Ruff
make eval-check  # Validate golden-set structure
make clean       # Remove containers and local database volume
```

## Measurement policy

Every experiment records:
- Dataset version and question IDs
- Corpus snapshot and embedding model/version
- Retrieval configuration (top-k, filters, fusion and reranking)
- Recall@k, MRR and nDCG where labels exist
- Answer correctness, faithfulness and citation support
- P50/P95 latency and token/inference cost when applicable
- Git commit, environment and run timestamp

Do not compare experiments if the corpus, dataset, model, or evaluation protocol changed without recording that change. Never report an unmeasured target as an achieved result.

## Planned stages

1. **Foundation + golden evaluation set:** repository structure, local Docker, schema, paper corpus and source-grounded questions.
2. **Dense RAG baseline:** PDF extraction, chunking, local embeddings, pgvector retrieval and cited answers.
3. **Hybrid retrieval:** lexical/identifier search, RRF and measured reranking.
4. **GraphRAG:** provenance-aware entities and relations in Neo4j; add only where graph traversal improves multi-hop questions.
5. **LLM gateway and controls:** LiteLLM adapter, routing, fallback, guardrails, exact caching and cost attribution.
6. **Evaluation UI and deployment:** benchmark console, traces, CI regression gate and deployment.

See [docs/roadmap.md](docs/roadmap.md) and [docs/architecture.md](docs/architecture.md).

## License

MIT. See [LICENSE](LICENSE).
