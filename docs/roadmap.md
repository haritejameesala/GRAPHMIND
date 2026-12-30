# GraphMind roadmap and delivery status

## Delivered: research corpus and retrieval foundation

- FastAPI backend, Next.js workspace and PostgreSQL + pgvector persistence.
- Page-preserving PDF extraction, 768-dimensional local BGE embeddings and exact cosine dense retrieval.
- PostgreSQL full-text and exact-identifier channels fused with dense candidates using Reciprocal Rank Fusion.
- LiteLLM grounded answer generation, structural citation-marker checks, usage/cost telemetry and a separate DeepEval harness.

## Delivered: Neo4j GraphRAG implementation

- Typed entity and controlled claim extraction from individual source chunks.
- Exact evidence-quote validation against the original chunk before a claim is persisted.
- Reified claims with polarity, confidence, extractor version and `SUPPORTED_BY` page/chunk provenance.
- Neo4j document, chunk, entity and claim constraints; normalized-name and entity full-text indexes; native 768-dimensional cosine vector index.
- Persistent PostgreSQL extraction queue, transactional enqueue, `SKIP LOCKED` claims, worker heartbeats, retry/backoff and dead-letter state.
- Neo4j vector-seeded bounded 1–3 logical claim-hop traversal combined with PostgreSQL Hybrid candidates through RRF.
- Graph explorer for entity search, claim/source inspection, graph/index readiness, queue status and safe reindexing.
- Comparative retrieval harness for Dense, Hybrid and GraphRAG on a shared corpus and question set.

## Remaining verification and release gates

1. Run the Neo4j-backed integration test against the exact Neo4j version in CI and fix any Cypher/index compatibility failures.
2. Run the complete Next.js 16 production build and TypeScript check using the committed pnpm lockfile.
3. Populate the 30-case golden set only from source-reviewed PDFs: 10 single-hop, 15 multi-hop, 5 unanswerable; preserve the 24 development / 6 held-out split.
4. Run Dense, Hybrid and GraphRAG comparisons with identical corpus, questions, embedding model, candidate budget and top-k. Report Recall@5, MRR, nDCG@5 and p95 latency; assess unanswerable abstention separately.
5. Provision managed Neo4j AuraDB and provider credentials, then verify uploads, durable job retries, graph query, answer citations and readiness on the deployed services.

## Explicit limitations

- No benchmark improvements or answer-quality figures are claimed while the golden dataset is empty.
- Entity deduplication is currently controlled-type + normalized-name exact matching, not semantic alias resolution.
- Extraction currently invokes one LLM request per chunk; provider cost and worker throughput must be measured before corpus scale-up.
- Structural citation validation verifies marker-to-source mapping, not semantic entailment.
- OCR, multi-tenant document ACLs, policy-based model routing, distributed caching and OpenTelemetry remain outside this release scope.
