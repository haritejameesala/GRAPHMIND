# GraphMind roadmap

## Stage 1 — foundation and corpus

- Separate backend, frontend, evaluation, infrastructure and documentation.
- PostgreSQL 16 + pgvector with page-aware PDF chunks and 768-dimensional local embeddings.
- 13-paper local corpus ingested and counted in the database; PDFs are intentionally git-ignored.
- Golden case schema, validation rules and source-curation contract.

## Stage 2 — Dense RAG baseline

- Local PDF extraction, NUL sanitization, bounded upload and text limits.
- BGE-base embeddings and exact pgvector cosine retrieval.
- Corpus catalogue and search API.
- Retrieval smoke tests are available; benchmark results remain pending the golden set.

## Stage 3 — Hybrid retrieval and answer generation

- PostgreSQL full-text retrieval with GIN + `ts_rank_cd`.
- Technical identifier extraction with title-prioritized exact matches.
- Reciprocal Rank Fusion across dense, lexical and identifier channels.
- LiteLLM grounded answer generation with citation markers, usage and known-cost telemetry.
- DeepEval harness with a separate Gemini judge environment.

**Exit evidence:** Dense vs Hybrid comparison on the same curated dataset/corpus, plus answer-quality results.

## Stage 4 — Graph-assisted retrieval foundation

- Neo4j service in Docker Compose.
- Derived graph index for papers, chunks and deterministic title/technical concepts.
- Explicit reindex endpoint and graph-assisted retrieval endpoint.
- Workspace graph index controls and graph-mode Q&A.

**Current limitation:** This is a lexical entity co-occurrence baseline. Typed semantic relations, entity disambiguation and multi-hop reasoning remain future work and must be justified by the benchmark.

## Stage 5 — Evaluation and retrieval improvements

- Curate 30 source-grounded cases: 10 single-hop, 15 multi-hop and 5 unanswerable.
- Keep 24 development and 6 held-out cases separated.
- Establish Dense and Hybrid metrics before reranking.
- Evaluate a cross-encoder as a separate ablation.
- Compare graph-assisted retrieval only on relevant multi-hop questions.

## Stage 6 — hardening

- Policy-based LiteLLM routing and provider fallback.
- Bounded retries, circuit breakers and per-query cost attribution.
- Input/output guardrails and prompt-injection tests.
- Exact caching before any semantic cache.
- OpenTelemetry metrics and deployment automation.

## Scope guardrails

- No fabricated benchmark labels, expected answers or quality results.
- No full GraphRAG claim for heuristic concept co-occurrence.
- No HNSW until exact-search latency requires it.
- No semantic citation claim from structural marker validation alone.
- PostgreSQL remains the source of truth; Neo4j is rebuildable.
