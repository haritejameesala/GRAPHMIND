# GraphMind architecture

## System boundaries

- **Frontend:** Next.js workspace for questions, Dense/Hybrid/Graph retrieval, PDF ingestion, graph inspection and experiment history. The same-origin proxy attaches the backend key server-side; HTTP Basic Authentication protects the workspace.
- **Backend:** FastAPI API, local BGE embedding, PDF ingestion, retrieval fusion, grounded-answer generation and graph extraction worker lifecycle.
- **PostgreSQL + pgvector:** Authoritative documents, chunks, embeddings, durable graph job queue and evaluation runs.
- **Neo4j (managed in production):** GraphRAG query store for document/chunk/entity/claim topology, native vector seeds and bounded multi-hop traversals.
- **Evaluation:** Source-curated golden set and retrieval/answer metrics. No scores are claimed while the golden set is empty.

## Ingestion and durable graph projection

1. Validate PDF signature and 50 MiB upload boundary.
2. Extract page-preserving text using pypdf; scanned/OCR PDFs are not supported.
3. Chunk within page boundaries and generate 768-dimensional `BAAI/bge-base-en-v1.5` embeddings.
4. In one PostgreSQL transaction, insert the document, chunks and unique `(document_id, extractor_version)` graph job.
5. A worker claims queued work with `FOR UPDATE SKIP LOCKED`. Multiple API replicas can run workers without claiming the same live job.
6. The worker uses a lease heartbeat and retries transient failures with bounded exponential backoff. Exhausted jobs become `dead` and are visible in the UI/API.
7. The extraction model returns typed entities and controlled predicates. PDF text is treated as untrusted input. The backend validates the entity vocabulary, predicate vocabulary, confidence and exact contiguous evidence quote against the original chunk.
8. Stable UUIDv5 entity/claim IDs and normalized `(entity_type, name)` keys deduplicate exact canonical names. This is not semantic alias resolution.
9. A Neo4j transaction idempotently projects the document/chunks/entities/claims and source-page links. Reindexing requeues jobs; it does not delete the existing graph while work is pending.

## Graph schema

```mermaid
flowchart LR
    D[GraphMindDocument] -->|HAS_CHUNK| C[GraphMindChunk]
    C -->|MENTIONS| S[GraphMindEntity: subject]
    S -->|SUBJECT_OF| R[GraphMindClaim]
    R -->|OBJECT| O[GraphMindEntity: object]
    R -->|SUPPORTED_BY| E[GraphMindChunk: evidence]
```

`GraphMindClaim` is a reified relation with a controlled predicate, polarity, confidence, extractor version and exact evidence quotation. The `SUPPORTED_BY` edge connects the claim to the precise source chunk and its document/page. Reification allows multiple passages to support a proposition and lets contradictory claims coexist rather than overwriting one triple.

Neo4j constraints protect document/chunk/entity/claim IDs. A normalized-name index and entity full-text index support entity lookup. A native cosine vector index on `GraphMindChunk.embedding` uses 768-dimensional BGE embeddings. Production readiness waits for both the vector and full-text indexes to report `ONLINE`.

## Retrieval flow

1. Embed the question with the same BGE model used at ingestion.
2. Retrieve PostgreSQL dense, full-text and exact-identifier candidates, fused using RRF.
3. Query Neo4j's native vector index for seed chunks.
4. Traverse no more than 1–3 logical claim hops using fixed, parameterized Cypher templates. Hop count is mapped to a maximum relationship depth; user input never becomes Cypher syntax.
5. Collect connected chunks and claim paths with their source quote, chunk ID, document ID and page.
6. Fuse the graph candidates with PostgreSQL hybrid ranks using RRF. The answer context includes graph claims only with their source-chunk citations.
7. Generate from the combined passages and exact quotes. Citation-marker validation checks that IDs map to source chunks; it does not establish semantic entailment.

Dense and Hybrid modes remain available as baselines. GraphRAG can add latency and noisy graph paths; it should not be assumed to improve every question. The comparison script evaluates all three modes with identical questions and top-k/candidate settings.

## Database lifecycle and production

The FastAPI startup creates the pgvector extension if missing, applies ordered SQL migrations under an advisory transaction lock, verifies Neo4j connectivity and ensures the required Neo4j indexes exist. Production startup fails closed unless PostgreSQL, API authentication, managed Neo4j and an LLM extraction/generation model are configured. Readiness checks PostgreSQL, the Neo4j vector-index state and the worker task.

For production, use a managed Neo4j AuraDB URI such as `neo4j+s://...`; the local Docker Compose Neo4j service is development-only. PostgreSQL remains authoritative for durable content/job records. The current deployment plan uses Railway for FastAPI/PostgreSQL and Vercel for Next.js; see [deployment configuration](deployment.md).

## Access control and limits

The frontend proxy holds `GRAPHMIND_API_KEY` server-side. Production FastAPI requires `X-GraphMind-API-Key` for `/v1/*`. The browser never receives that secret. Basic Authentication protects the single workspace. This is not a multi-tenant user authorization model or per-document ACL system.

Other current limitations: OCR is unsupported; entity resolution merges exact normalized names rather than aliases; extraction calls one LLM request per chunk; and the empty gold set prevents quality claims until curated against source PDFs.
