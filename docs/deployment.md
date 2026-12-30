# Production deployment configuration

GraphMind production is split between **Vercel (Next.js)**, **Railway (FastAPI + PostgreSQL)** and **managed Neo4j AuraDB**. The local `neo4j:5-community` Compose service is only for development; do not use it as a substitute for a managed production graph database.

## Preconditions

Before production traffic:

1. Attach the existing Railway PostgreSQL service to the GraphMind backend service and verify its 500 MiB volume has enough capacity for the intended corpus.
2. Install/confirm the PostgreSQL `vector` extension. The backend startup also runs `CREATE EXTENSION IF NOT EXISTS vector` and applies the checked-in migrations.
3. Create a managed Neo4j AuraDB database and copy its Bolt URI, username and password into Railway variables. The production URI should use TLS, normally `neo4j+s://...`.
4. Configure a LiteLLM-supported generation/extraction model and its provider key in Railway. `GRAPH_EXTRACTION_MODEL` may be the same model as `LLM_MODEL`.
5. Configure a strong API token and separate HTTP Basic Authentication credentials for the frontend workspace.

Do not commit secrets or paste them into source files. Set them directly in Railway/Vercel project settings.

## Railway backend variables

| Variable | Value |
|---|---|
| `APP_ENV` | `production` |
| `DATABASE_URL` | Reference the existing Railway Postgres service's `DATABASE_URL` |
| `API_AUTH_TOKEN` | Random 32+ byte secret |
| `NEO4J_URI` | AuraDB TLS URI (`neo4j+s://...`) |
| `NEO4J_USERNAME` | AuraDB username |
| `NEO4J_PASSWORD` | AuraDB password (secret) |
| `NEO4J_DATABASE` | `neo4j` unless Aura provides another database name |
| `LLM_MODEL` | LiteLLM model identifier for answer generation |
| `GRAPH_EXTRACTION_MODEL` | LiteLLM model identifier for entity/claim extraction (can match `LLM_MODEL`) |
| provider key | For example `GEMINI_API_KEY` or `XAI_API_KEY`, matching the configured model |
| `GRAPH_WORKER_POLL_SECONDS` | `5` |
| `GRAPH_MAX_HOPS` | `2` (allowed 1–3) |
| `LOG_LEVEL` | `INFO` |
| `EMBEDDING_CACHE_PATH` | `/models` |

Set the Railway backend root directory to `backend` so it builds with `backend/Dockerfile`. Attach the `DATABASE_URL` through a Railway variable reference rather than copying a credential into the repository. Keep PostgreSQL private. Neo4j does not need a public HTTP domain for the application to connect.

The API fails startup in production if PostgreSQL, API authentication, Neo4j credentials or the configured LLM model are missing. `/health/ready` checks PostgreSQL, Neo4j vector index readiness and the extraction worker.

## Vercel frontend variables

The Vercel project root directory is `frontend`. Use the pnpm lockfile and frozen install.

| Variable | Value |
|---|---|
| `GRAPHMIND_API_URL` | Public HTTPS URL of the Railway FastAPI service, without trailing slash |
| `GRAPHMIND_API_KEY` | Same secret value as Railway `API_AUTH_TOKEN` |
| `WORKSPACE_USERNAME` | Workspace username |
| `WORKSPACE_PASSWORD` | Strong password distinct from the API token |
| `NEXT_PUBLIC_API_DOCS_URL` | Railway API `/docs` URL if you want the UI to link to docs |

`GRAPHMIND_API_KEY` must remain a server-only Vercel environment variable; do not prefix it with `NEXT_PUBLIC_`. The Next.js route handler attaches the key to backend calls. Enable the same environment variables for the intended Vercel deployment environment (Production, and Preview separately if needed).

## First deployment and verification

1. Deploy the backend service from the verified release commit. Confirm Railway's deployment logs show PostgreSQL migrations applied, Neo4j constraints/indexes created and the extraction worker started.
2. Wait for the Neo4j vector index state to become `ONLINE`; `/health/ready` remains 503 until it is ready.
3. Deploy the Vercel frontend and confirm HTTP Basic Authentication is active.
4. Open the workspace, upload a small text-based research PDF, and verify its graph job moves `queued → processing → completed`.
5. Inspect the Knowledge Graph entity explorer and check that displayed claims have exact source quotations and paper/page references.
6. Run a graph query and confirm the response contains graph and hybrid candidate diagnostics.
7. Run Dense/Hybrid/GraphRAG comparisons only after `eval/golden_set.json` has source-verified cases. Do not advertise unmeasured recall, faithfulness or latency improvements.

## Rollback and data safety

The PostgreSQL volume is persistent. Do not use `docker compose down -v`, Railway volume deletion, or any `make purge-data` target as a deployment or rollback step. Application rollback should use a previous application deployment/commit while preserving the PostgreSQL and AuraDB data. The Neo4j graph is derived from PostgreSQL and can be reprojected through the durable job queue.
