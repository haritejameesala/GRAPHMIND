# GraphMind roadmap

## Stage 1 — foundation and benchmark contract

- Separate backend, frontend, evaluation, infrastructure and documentation.
- Run PostgreSQL 16 with pgvector through Docker Compose.
- Create document, chunk and evaluation-run tables.
- Define and validate the golden dataset format.
- Add API health endpoints, tests, Ruff and GitHub Actions.

**Exit evidence:** fresh-clone setup works; containers become healthy; CI passes; benchmark schema validates. Curate 30 source-grounded cases before tuning retrieval.

## Stage 2 — Dense RAG baseline

- Curate 15–20 permitted AI/ML research papers.
- Extract PDF text with page provenance and structural chunking.
- Generate 768-dimensional BGE-base embeddings locally.
- Store vectors in pgvector and implement exact cosine top-k retrieval.
- Add cited answer generation behind a small provider interface.
- Record Recall@5, MRR, nDCG, answer faithfulness/citation support, P50/P95 latency and cost/query.

**Exit evidence:** reproducible baseline report tied to a commit, dataset version and corpus snapshot.

## Stage 3 — Hybrid retrieval and GraphRAG

### 3A. Hybrid retrieval
- Add PostgreSQL full-text and exact identifier retrieval.
- Fuse rankings with RRF.
- Evaluate BGE cross-encoder reranking as a separate ablation.

### 3B. GraphRAG
- Add Neo4j only when hybrid retrieval has measurable multi-hop failure cases.
- Extract typed entities and relations with source-chunk provenance.
- Normalize aliases and deduplicate entities.
- Add bounded graph traversal and merge graph evidence with text chunks.

**Exit evidence:** dense vs hybrid vs graph comparison, including retrieval quality, multi-hop accuracy, citation support, latency and infrastructure cost.

## Stage 4 — LLM gateway, guardrails and cost controls

- Add LiteLLM behind an internal provider interface.
- Add model registry and policy-based routing.
- Add bounded retries, provider fallback and circuit breakers.
- Validate model outputs with typed schemas.
- Redact secrets/PII and defend against prompt injection.
- Add quotas and per-run cost attribution.
- Add exact response caching first; semantic caching only after a negative-pair evaluation.

**Exit evidence:** provider fault-injection tests, routing experiment, secret-leak tests and measured cache/cost comparison.

## Stage 5 — product UI and observability

- Research Q&A and execution waterfall.
- Clickable source and graph-path citations.
- Graph explorer.
- Evaluation and cost comparison console.
- OpenTelemetry traces and Prometheus/Grafana dashboards.
- Load testing and CI evaluation regression gate.

**Exit evidence:** reproducible demo and saved load/evaluation reports.

## Stage 6 — deployment

- Deploy frontend to Vercel.
- Deploy managed Postgres/pgvector to Supabase.
- Deploy graph data to Neo4j AuraDB.
- Deploy backend to a suitable container host or Hugging Face Spaces.
- Use GitHub Actions for test, build and deploy.
- Add secrets management, migrations, health checks, backups and rollback instructions.

**Exit evidence:** public URL, successful clean deployment, smoke tests and documented limitations.

## Scope guardrails

- No Neo4j or Redis in the initial Dense RAG baseline.
- No model-generated benchmark ground truth.
- No HNSW, reranker or semantic cache before measuring the simpler baseline.
- No quality-improvement claim without an evaluation report.
- No credentials or private paper PDFs committed to Git.
