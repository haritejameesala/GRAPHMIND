import asyncio
import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from neo4j import AsyncGraphDatabase

from app.api.routes.answers import router as answers_router
from app.api.routes.documents import router as documents_router
from app.api.routes.graph import router as graph_router
from app.api.routes.health import router as health_router
from app.api.routes.metrics import router as metrics_router
from app.api.routes.search import router as search_router
from app.core.config import settings
from app.db.pool import create_database_pool
from app.graph.jobs import run_graph_worker, stop_graph_worker
from app.graph.neo4j_store import initialize_graph

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    production = settings.app_env.lower() == "production"
    required_settings = {
        "DATABASE_URL": settings.database_url,
        "API_AUTH_TOKEN": settings.api_auth_token,
        "NEO4J_URI": settings.neo4j_uri,
        "NEO4J_PASSWORD": settings.neo4j_password,
        "LLM_MODEL": settings.llm_model,
        "LLM_FALLBACK_MODEL": settings.llm_fallback_model,
    }
    missing = [name for name, value in required_settings.items() if not value]
    if production and missing:
        raise RuntimeError("Missing required production configuration: " + ", ".join(missing))

    pool = await create_database_pool(settings.database_url)
    if production and pool is None:
        raise RuntimeError("DATABASE_URL must be configured in production")
    app.state.db_pool = pool
    app.state.neo4j_driver = None
    app.state.graph_database = settings.neo4j_database
    app.state.graph_worker_task = None
    if pool is not None:
        logger.info("PostgreSQL pool and schema migrations are ready")

    if settings.neo4j_uri and settings.neo4j_password:
        driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_username, settings.neo4j_password),
            max_connection_pool_size=20,
            connection_timeout=10,
        )
        for attempt in range(1, 11):
            try:
                await driver.verify_connectivity()
                await initialize_graph(driver, settings.neo4j_database)
                app.state.neo4j_driver = driver
                logger.info("Connected to Neo4j graph service")
                break
            except Exception as exc:
                if attempt == 10:
                    logger.exception("Neo4j startup failed")
                    await driver.close()
                    if production:
                        if pool is not None:
                            await pool.close()
                        raise RuntimeError(
                            "Neo4j must be reachable and support the required indexes in production"
                        ) from exc
                else:
                    logger.warning(
                        "Waiting for Neo4j (%s/10)",
                        attempt,
                        exc_info=True,
                    )
                    await asyncio.sleep(3)

    graph_model = settings.graph_extraction_model or settings.llm_model
    if production and not graph_model:
        if app.state.neo4j_driver is not None:
            await app.state.neo4j_driver.close()
        if pool is not None:
            await pool.close()
        raise RuntimeError("GRAPH_EXTRACTION_MODEL or LLM_MODEL must be configured")
    if pool is not None and app.state.neo4j_driver is not None and graph_model:
        app.state.graph_worker_task = asyncio.create_task(
            run_graph_worker(app), name="graphmind-extraction-worker"
        )

    try:
        yield
    finally:
        await stop_graph_worker(app.state.graph_worker_task)
        if app.state.neo4j_driver is not None:
            await app.state.neo4j_driver.close()
        if pool is not None:
            await pool.close()


app = FastAPI(
    title=settings.app_name,
    version="0.5.0",
    description=(
        "Hybrid RAG with Neo4j GraphRAG, source-backed claims, and bounded multi-hop retrieval."
    ),
    lifespan=lifespan,
)

origins = [item.strip() for item in settings.cors_origins.split(",") if item.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-GraphMind-API-Key"],
)


@app.middleware("http")
async def protect_api_routes(request: Request, call_next):
    if request.url.path.startswith("/v1/") and request.method != "OPTIONS":
        if settings.app_env.lower() == "production" and not settings.api_auth_token:
            return JSONResponse(
                status_code=503,
                content={"detail": "Backend API authentication is not configured"},
            )
        if settings.api_auth_token:
            supplied = request.headers.get("X-GraphMind-API-Key", "")
            if not secrets.compare_digest(supplied, settings.api_auth_token):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "A valid GraphMind API key is required"},
                )

    return await call_next(request)


app.include_router(health_router)
app.include_router(documents_router)
app.include_router(search_router)
app.include_router(answers_router)
app.include_router(graph_router)
app.include_router(metrics_router)
