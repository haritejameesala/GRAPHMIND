from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import socket
import uuid
from typing import Any

from app.core.config import settings
from app.graph.extraction import EXTRACTOR_VERSION, extract_chunk_graph
from app.graph.neo4j_store import index_document

logger = logging.getLogger(__name__)


async def enqueue_document_graph_job(
    connection: Any,
    document_id: str,
    *,
    extractor_version: str = EXTRACTOR_VERSION,
) -> str:
    """Insert an idempotent graph projection job in the document's PG transaction."""
    row = await connection.fetchrow(
        """
        INSERT INTO graph_extraction_jobs (document_id, extractor_version)
        VALUES ($1, $2)
        ON CONFLICT (document_id, extractor_version) DO UPDATE
        SET status = CASE
                WHEN graph_extraction_jobs.status IN ('queued', 'processing', 'retrying')
                    THEN graph_extraction_jobs.status
                ELSE 'queued'
            END,
            available_at = CASE
                WHEN graph_extraction_jobs.status IN ('queued', 'processing', 'retrying')
                    THEN graph_extraction_jobs.available_at
                ELSE NOW()
            END,
            attempts = CASE
                WHEN graph_extraction_jobs.status IN ('queued', 'processing', 'retrying')
                    THEN graph_extraction_jobs.attempts
                ELSE 0
            END,
            completed_at = CASE
                WHEN graph_extraction_jobs.status IN ('queued', 'processing', 'retrying')
                    THEN graph_extraction_jobs.completed_at
                ELSE NULL
            END,
            attempts = CASE
                WHEN graph_extraction_jobs.status IN ('queued', 'processing', 'retrying')
                    THEN graph_extraction_jobs.attempts
                ELSE 0
            END,
            completed_at = CASE
                WHEN graph_extraction_jobs.status IN ('queued', 'processing', 'retrying')
                    THEN graph_extraction_jobs.completed_at
                ELSE NULL
            END,
            updated_at = NOW(),
            last_error = CASE
                WHEN graph_extraction_jobs.status IN ('queued', 'processing', 'retrying')
                    THEN graph_extraction_jobs.last_error
                ELSE NULL
            END
        RETURNING id, status
        """,
        uuid.UUID(str(document_id)),
        extractor_version,
    )
    return str(row["id"])


async def enqueue_all_graph_jobs(pool: Any) -> int:
    async with pool.acquire() as connection:
        result = await connection.execute(
            """
            INSERT INTO graph_extraction_jobs (document_id, extractor_version)
            SELECT id, $1 FROM documents
            ON CONFLICT (document_id, extractor_version) DO UPDATE
            SET status = CASE
                    WHEN graph_extraction_jobs.status IN ('queued', 'processing', 'retrying')
                        THEN graph_extraction_jobs.status
                    ELSE 'queued'
                END,
                available_at = CASE
                    WHEN graph_extraction_jobs.status IN ('queued', 'processing', 'retrying')
                        THEN graph_extraction_jobs.available_at
                    ELSE NOW()
                END,
                attempts = CASE
                    WHEN graph_extraction_jobs.status IN ('queued', 'processing', 'retrying')
                        THEN graph_extraction_jobs.attempts
                    ELSE 0
                END,
                completed_at = CASE
                    WHEN graph_extraction_jobs.status IN ('queued', 'processing', 'retrying')
                        THEN graph_extraction_jobs.completed_at
                    ELSE NULL
                END,
                last_error = CASE
                    WHEN graph_extraction_jobs.status IN ('queued', 'processing', 'retrying')
                        THEN graph_extraction_jobs.last_error
                    ELSE NULL
                END,
                updated_at = NOW()
            """,
            EXTRACTOR_VERSION,
        )
    try:
        return int(result.rsplit(" ", 1)[-1])
    except (ValueError, AttributeError):
        return 0


async def claim_graph_job(pool: Any, worker_id: str) -> dict[str, Any] | None:
    async with pool.acquire() as connection:
        async with connection.transaction():
            row = await connection.fetchrow(
                """
                WITH candidate AS (
                    SELECT id
                    FROM graph_extraction_jobs
                    WHERE (
                        status IN ('queued', 'retrying') AND available_at <= NOW()
                    ) OR (
                        status = 'processing'
                        AND locked_at < NOW() - INTERVAL '10 minutes'
                    )
                    ORDER BY available_at, created_at
                    FOR UPDATE SKIP LOCKED
                    LIMIT 1
                )
                UPDATE graph_extraction_jobs AS job
                SET status = 'processing', attempts = attempts + 1,
                    locked_at = NOW(), locked_by = $1, updated_at = NOW()
                FROM candidate
                WHERE job.id = candidate.id
                RETURNING job.id, job.document_id, job.extractor_version,
                          job.attempts, job.max_attempts
                """,
                worker_id,
            )
            return dict(row) if row else None


async def finish_graph_job(pool: Any, job_id: str, worker_id: str) -> None:
    async with pool.acquire() as connection:
        await connection.execute(
            """
            UPDATE graph_extraction_jobs
            SET status = 'completed', locked_at = NULL, locked_by = NULL,
                last_error = NULL, completed_at = NOW(), updated_at = NOW()
            WHERE id = $1 AND status = 'processing' AND locked_by = $2
            """,
            uuid.UUID(job_id),
            worker_id,
        )


async def fail_graph_job(
    pool: Any,
    job: dict[str, Any],
    worker_id: str,
    error: Exception,
) -> None:
    async with pool.acquire() as connection:
        await connection.execute(
            """
            UPDATE graph_extraction_jobs
            SET status = CASE WHEN attempts >= max_attempts THEN 'dead' ELSE 'retrying' END,
                available_at = NOW() + make_interval(
                    secs => LEAST(900, 5 * power(2, attempts - 1))
                ),
                locked_at = NULL, locked_by = NULL,
                last_error = LEFT($3, 4000), updated_at = NOW()
            WHERE id = $1 AND status = 'processing' AND locked_by = $2
            """,
            uuid.UUID(str(job["id"])),
            worker_id,
            f"{type(error).__name__}: {error}",
        )


async def heartbeat_graph_job(pool: Any, job_id: str, worker_id: str) -> bool:
    async with pool.acquire() as connection:
        result = await connection.execute(
            """
            UPDATE graph_extraction_jobs
            SET locked_at = NOW(), updated_at = NOW()
            WHERE id = $1 AND status = 'processing' AND locked_by = $2
            """,
            uuid.UUID(job_id),
            worker_id,
        )
    return result.endswith(" 1")


async def _maintain_job_lease(
    pool: Any, job_id: str, worker_id: str, interval_seconds: int = 60
) -> None:
    while True:
        await asyncio.sleep(interval_seconds)
        if not await heartbeat_graph_job(pool, job_id, worker_id):
            raise RuntimeError(f"Graph extraction job lease was lost: {job_id}")


async def graph_job_summary(pool: Any) -> dict[str, int]:
    async with pool.acquire() as connection:
        rows = await connection.fetch(
            "SELECT status, COUNT(*)::integer AS count FROM graph_extraction_jobs GROUP BY status"
        )
    result = {name: 0 for name in ("queued", "processing", "retrying", "completed", "dead")}
    result.update({str(row["status"]): int(row["count"]) for row in rows})
    return result


def _embedding_values(value: Any) -> list[float]:
    if isinstance(value, list):
        return [float(item) for item in value]
    if isinstance(value, str):
        return [float(item) for item in value.strip("[]").split(",") if item.strip()]
    raise ValueError("Stored chunk embedding is missing or has an unsupported format")


async def process_graph_job(pool: Any, driver: Any, database: str, job: dict[str, Any]) -> None:
    async with pool.acquire() as connection:
        document = await connection.fetchrow(
            "SELECT id, arxiv_id, title, source_url FROM documents WHERE id = $1",
            job["document_id"],
        )
        rows = await connection.fetch(
            """
            SELECT id AS chunk_id, page_number, content, embedding,
                   embedding_model, embedding_version
            FROM chunks WHERE document_id = $1 ORDER BY chunk_index
            """,
            job["document_id"],
        )
    if document is None:
        raise ValueError("Graph extraction job references a document that no longer exists")
    if not rows:
        raise ValueError("Graph extraction job has no chunks")

    prepared: list[dict[str, Any]] = []
    for row in rows:
        extraction = await extract_chunk_graph(str(row["content"]))
        prepared.append(
            {
                "chunk_id": str(row["chunk_id"]),
                "page_number": row["page_number"],
                "content": str(row["content"]),
                "embedding": _embedding_values(row["embedding"]),
                "embedding_model": row["embedding_model"],
                "embedding_version": row["embedding_version"],
                "extractor_version": job["extractor_version"],
                "extraction": extraction,
            }
        )
    await index_document(
        driver,
        database,
        {
            "document_id": str(document["id"]),
            "arxiv_id": document["arxiv_id"],
            "title": document["title"],
            "source_url": document["source_url"],
            "extractor_version": job["extractor_version"],
            "embedding_model": rows[0]["embedding_model"],
            "embedding_version": rows[0]["embedding_version"],
        },
        prepared,
    )


async def run_graph_worker(app: Any) -> None:
    """Poll a durable PG queue; SKIP LOCKED allows multiple API replicas safely."""
    worker_id = f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    pool = app.state.db_pool
    driver = app.state.neo4j_driver
    database = app.state.graph_database
    logger.info("Graph extraction worker started: %s", worker_id)
    while True:
        try:
            job = await claim_graph_job(pool, worker_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Graph extraction worker could not claim a job")
            await asyncio.sleep(max(2, settings.graph_worker_poll_seconds))
            continue
        if job is None:
            await asyncio.sleep(max(1, settings.graph_worker_poll_seconds))
            continue

        lease_task = asyncio.create_task(
            _maintain_job_lease(pool, str(job["id"]), worker_id),
            name=f"graph-job-lease-{job['id']}",
        )
        try:
            await process_graph_job(pool, driver, database, job)
            if lease_task.done():
                await lease_task
            await finish_graph_job(pool, str(job["id"]), worker_id)
            logger.info("Graph extraction job completed: %s", job["id"])
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Graph extraction job failed: %s", job["id"])
            try:
                await fail_graph_job(pool, job, worker_id, exc)
            except Exception:
                logger.exception("Could not persist graph extraction failure: %s", job["id"])
        finally:
            lease_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await lease_task


async def stop_graph_worker(task: asyncio.Task[Any] | None) -> None:
    if task is None:
        return
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
