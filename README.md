# GraphMind

**An evaluation-driven research knowledge platform built incrementally from Dense RAG to Hybrid Retrieval and GraphRAG.**

GraphMind answers questions over AI/ML research papers with traceable evidence. Every retrieval or infrastructure upgrade is measured against a fixed, source-grounded evaluation dataset.

## Current status

**Stage 2 — Dense RAG baseline is being implemented.** The repository has independent backend/frontend applications, local Docker infrastructure, PDF ingestion, local BGE embeddings, exact pgvector retrieval and a benchmark runner. The golden benchmark remains empty until questions and citations are verified against downloaded source PDFs. No retrieval-quality results are claimed yet.

## Repository layout

```text
GRAPHMIND/
├── backend/
│   ├── app/
│   │   ├── api/routes/      # health, document upload, dense search
│   │   ├── core/             # configuration
│   │   ├── db/               # PostgreSQL pool
│   │   ├── ingestion/        # PDF extraction and page-aware chunking
│   │   ├── embeddings/       # Local BGE embeddings
│   │   └── retrieval/        # Exact dense retrieval
│   ├── tests/
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/                 # Independent Next.js + TypeScript app
├── eval/
│   ├── golden_set.json       # Source-verified benchmark cases
│   ├── papers.json           # Candidate arXiv IDs to review
│   ├── schemas/
│   └── scripts/              # Dataset validation, paper download, dense eval
├── data/papers/              # Local PDFs; git-ignored
├── infra/postgres/init/      # Database initialization
├── docs/
├── .github/workflows/ci.yml
├── docker-compose.yml
└── Makefile
```

## Local setup

Requirements: Docker with Compose, Git, Python 3.11+ and Node.js 22+ for host-side evaluation and frontend development.

```powershell
git pull origin main
Copy-Item .env.example .env
docker compose up --build -d
docker compose ps
```

Services:
- Frontend: http://localhost:3001
- FastAPI: http://localhost:8000/docs
- PostgreSQL: localhost:55433

The first request that uses embeddings downloads BGE-base into a persistent Docker volume. This is a one-time model download per volume. PDF uploads are limited to 20 MiB; encrypted and scanned PDFs are not supported.

## Next steps

```powershell
make install-dev
make download-papers
make eval-check
```

Review the downloaded papers and curate the 30 questions in `eval/golden_set.json`. Then run:

```powershell
make dense-eval
```

The evaluation command requires the backend running, source-grounded answerable cases in the golden set, and at least one ingested paper. It records Recall@5, MRR, nDCG@5 and warm retrieval P95 in PostgreSQL. It does not report generation faithfulness or LLM cost because answer generation is not yet part of this retrieval-only baseline.

## Measurement policy

Every experiment records dataset version, corpus fingerprint, embedding model, retrieval configuration, metrics, Git commit and timestamp. Never compare runs if the corpus or dataset changed without recording it. Never present target metrics as achieved results.

## Planned stages

1. Foundation and golden evaluation set.
2. Dense RAG baseline.
3. Hybrid retrieval and measured reranking.
4. Neo4j GraphRAG for demonstrated multi-hop gaps.
5. Multi-provider gateway, guardrails, caching and cost governance.
6. Evaluation UI, observability and deployment.

See [docs/architecture.md](docs/architecture.md) and [docs/roadmap.md](docs/roadmap.md).

## License

MIT. See [LICENSE](LICENSE).
