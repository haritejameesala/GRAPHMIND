# GraphMind roadmap

## Stage 1 — foundation and benchmark contract

- Separate backend, frontend, evaluation, infrastructure and documentation.
- Run PostgreSQL 16 + pgvector through Docker Compose.
- Create document, chunk and experiment tables.
- Define golden case schema and source-curation rules.

## Stage 2 — Dense RAG baseline

- Upload text PDFs with file/page/text limits.
- Extract by page and chunk with provenance.
- Generate local BGE-base embeddings.
- Store vectors in pgvector and run exact cosine top-k retrieval.
- Measure Recall@5, MRR, nDCG@5 and warm retrieval P95.

## Stage 3 — Hybrid retrieval and answer evaluation

**Implemented in code; benchmark evidence is pending source-grounded golden cases.**

- Add PostgreSQL full-text search using the generated tsvector + GIN index.
- Extract exact technical identifiers and retrieve matching chunks.
- Fuse dense, lexical and identifier rankings with RRF.
- Add grounded answer generation through LiteLLM.
- Run DeepEval contextual relevancy, faithfulness and answer relevancy.
- Record token usage and model cost when pricing is available.
- Keep the default five-question evaluation batch to control judge spend.

**Exit evidence:** Dense vs Hybrid comparison on the same versioned benchmark and corpus; answer-quality report with costs.

## Stage 4 — Reranking and GraphRAG

- Evaluate BGE cross-encoder reranking as an independent ablation.
- Add Neo4j only when hybrid retrieval has measured multi-hop failure cases.
- Extract typed entities and relations with source-chunk provenance.
- Compare Dense, Hybrid, Hybrid+Reranker and GraphRAG.

## Stage 5 — Gateway hardening, guardrails and observability

- Expand LiteLLM usage into policy-based model routing and multi-provider fallback.
- Add bounded retries, circuit breakers and per-tenant cost attribution.
- Add PII/secret redaction, prompt-injection controls and tool policies.
- Add exact response caching first; semantic caching only after negative-pair tests.
- Add OpenTelemetry, Prometheus and Grafana.

## Stage 6 — UI and deployment

- Research Q&A, execution waterfall and clickable evidence citations.
- Graph explorer and evaluation/cost console.
- Vercel frontend, Supabase Postgres, Neo4j AuraDB and suitable backend host.
- GitHub Actions deployment, smoke tests, backup and rollback procedures.

## Scope guardrails

- No fabricated benchmark labels or quality results.
- No Neo4j, reranker or semantic cache without an ablation.
- No HNSW until exact-search latency requires it.
- No claim that a structurally valid citation is necessarily a semantically supported claim.
