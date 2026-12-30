import asyncio
import hashlib
import re
from typing import Any

import asyncpg
from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, status

from app.embeddings.bge import embed_documents, vector_literal
from app.graph.extraction import EXTRACTOR_VERSION
from app.graph.jobs import enqueue_document_graph_job
from app.ingestion.chunker import chunk_pages
from app.ingestion.pdf_loader import extract_pdf_pages

router = APIRouter(prefix="/v1/documents", tags=["documents"])
MAX_PDF_BYTES = 50 * 1024 * 1024
ARXIV_ID_PATTERN = re.compile(r"^\d{4}\.\d{4,5}(?:v\d+)?$")


@router.get("")
async def list_documents(
    request: Request,
    limit: int = Query(default=100, ge=1, le=250),
) -> dict[str, Any]:
    """List indexed papers with chunk and page counts."""
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")
    async with pool.acquire() as connection:
        rows = await connection.fetch(
            """
            SELECT
                d.id,
                d.arxiv_id,
                d.title,
                d.publication_year,
                d.source_url,
                d.created_at,
                COUNT(c.id)::integer AS chunk_count,
                COUNT(DISTINCT c.page_number)::integer AS pages_with_text
            FROM documents AS d
            LEFT JOIN chunks AS c ON c.document_id = d.id
            GROUP BY d.id
            ORDER BY d.created_at DESC
            LIMIT $1
            """,
            limit,
        )
    return {
        "documents": [
            {
                **dict(row),
                "id": str(row["id"]),
                "created_at": row["created_at"].isoformat(),
            }
            for row in rows
        ],
        "count": len(rows),
    }


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_pdf(
    request: Request,
    file: UploadFile = File(...),  # noqa: B008
    title: str = Form(..., min_length=2, max_length=300),  # noqa: B008
    arxiv_id: str | None = Form(default=None, max_length=40),  # noqa: B008
    publication_year: int | None = Form(default=None, ge=1900, le=2100),  # noqa: B008
) -> dict[str, object]:
    """Upload a text PDF, chunk by page and store local BGE embeddings."""
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")
    if arxiv_id and not ARXIV_ID_PATTERN.fullmatch(arxiv_id):
        raise HTTPException(status_code=422, detail="arxiv_id must use the modern arXiv ID format")

    pdf_bytes = await file.read(MAX_PDF_BYTES + 1)
    await file.close()
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF exceeds the 50 MiB upload limit")
    if not pdf_bytes.startswith(b"%PDF-"):
        raise HTTPException(status_code=415, detail="Upload must be a PDF file")

    try:
        pages = await asyncio.to_thread(extract_pdf_pages, pdf_bytes)
        chunks = chunk_pages([(page.page_number, page.text) for page in pages])
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not extract PDF text: {exc}") from exc

    try:
        embeddings = await asyncio.to_thread(
            embed_documents,
            [chunk.content for chunk in chunks],
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Local embedding model is unavailable") from exc

    if len(embeddings) != len(chunks):
        raise HTTPException(status_code=500, detail="Embedding count does not match chunk count")

    source_sha256 = hashlib.sha256(pdf_bytes).hexdigest()
    source_url = f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else None

    try:
        async with pool.acquire() as connection:
            async with connection.transaction():
                await connection.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
                    source_sha256,
                )
                existing = await connection.fetchrow(
                    "SELECT id FROM documents WHERE source_sha256 = $1",
                    source_sha256,
                )
                if existing:
                    return {
                        "document_id": str(existing["id"]),
                        "duplicate": True,
                        "chunks_created": 0,
                    }

                document = await connection.fetchrow(
                    """
                    INSERT INTO documents (
                        arxiv_id, title, publication_year, source_url, source_sha256
                    )
                    VALUES ($1, $2, $3, $4, $5)
                    RETURNING id
                    """,
                    arxiv_id,
                    title,
                    publication_year,
                    source_url,
                    source_sha256,
                )

                await connection.executemany(
                    """
                    INSERT INTO chunks (
                        document_id, chunk_index, page_number, content,
                        embedding, embedding_model, embedding_version
                    )
                    VALUES ($1, $2, $3, $4, $5::vector, $6, $7)
                    """,
                    [
                        (
                            document["id"],
                            chunk.chunk_index,
                            chunk.page_number,
                            chunk.content,
                            vector_literal(embedding),
                            "BAAI/bge-base-en-v1.5",
                            "v1",
                        )
                        for chunk, embedding in zip(chunks, embeddings, strict=True)
                    ],
                )
                graph_job_id = await enqueue_document_graph_job(
                    connection, str(document["id"]), extractor_version=EXTRACTOR_VERSION
                )
    except asyncpg.UniqueViolationError as exc:
        raise HTTPException(
            status_code=409,
            detail="This arXiv ID is already registered with a different PDF",
        ) from exc

    return {
        "document_id": str(document["id"]),
        "duplicate": False,
        "pages_extracted": len(pages),
        "chunks_created": len(chunks),
        "embedding_model": "BAAI/bge-base-en-v1.5",
        "graph_job_id": graph_job_id,
        "graph_job_status": "queued",
    }
