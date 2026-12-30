#!/usr/bin/env python3
"""Run source-page retrieval metrics against the Dense RAG API and save an eval_runs row."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import asyncpg
import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = ROOT / "eval" / "golden_set.json"
RESULTS_DIR = ROOT / "eval" / "results"
EMBEDDING_MODEL = "BAAI/bge-base-en-v1.5"
TOP_K = 5


def p95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def relevance_metrics(
    results: list[dict[str, Any]],
    expected_refs: list[dict[str, Any]],
) -> tuple[float, float, float]:
    relevant = {(ref["paper_id"], ref["page"]) for ref in expected_refs}
    if not relevant:
        return 0.0, 0.0, 0.0

    retrieved = [(item.get("arxiv_id"), item.get("page_number")) for item in results]
    retrieved_relevant = [source in relevant for source in retrieved]
    hits = {source for source in retrieved if source in relevant}
    recall = len(hits) / len(relevant)

    reciprocal_rank = next(
        (
            1.0 / rank
            for rank, is_relevant in enumerate(retrieved_relevant, start=1)
            if is_relevant
        ),
        0.0,
    )
    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank, is_relevant in enumerate(retrieved_relevant, start=1)
        if is_relevant
    )
    ideal_hits = min(len(relevant), len(results))
    ideal_dcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return recall, reciprocal_rank, (dcg / ideal_dcg if ideal_dcg else 0.0)


def git_sha() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def database_url() -> str:
    load_dotenv(ROOT / ".env")
    explicit = os.getenv("EVAL_DATABASE_URL")
    if explicit:
        return explicit

    user = os.getenv("POSTGRES_USER", "graphmind")
    password = os.getenv("POSTGRES_PASSWORD", "graphmind_local_only")
    database = os.getenv("POSTGRES_DB", "graphmind")
    port = os.getenv("POSTGRES_PORT", "55433")
    return f"postgresql://{user}:{password}@localhost:{port}/{database}"


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", default="http://localhost:8000")
    args = parser.parse_args()

    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    cases = [case for case in dataset["cases"] if case["answerable"]]
    if not cases:
        raise SystemExit(
            "No answerable golden cases are curated yet. Add source-verified cases first."
        )

    per_query: list[dict[str, Any]] = []
    latencies: list[float] = []

    api_key = os.getenv("API_AUTH_TOKEN")
    headers = {"X-GraphMind-API-Key": api_key} if api_key else {}
    async with httpx.AsyncClient(timeout=180.0, headers=headers) as client:
        # Warm the local embedding model; exclude one-time download/load from query P95.
        warmup = await client.post(
            f"{args.api_url.rstrip('/')}/v1/search/dense",
            json={"query": "GraphMind embedding warmup", "top_k": TOP_K},
        )
        warmup.raise_for_status()

        for case in cases:
            started = time.perf_counter()
            response = await client.post(
                f"{args.api_url.rstrip('/')}/v1/search/dense",
                json={"query": case["question"], "top_k": TOP_K},
            )
            latency_ms = (time.perf_counter() - started) * 1000
            response.raise_for_status()
            results = response.json()["results"]
            recall, mrr, ndcg = relevance_metrics(results, case["source_refs"])
            latencies.append(latency_ms)
            per_query.append(
                {
                    "case_id": case["id"],
                    "category": case["category"],
                    "recall": recall,
                    "reciprocal_rank": mrr,
                    "ndcg": ndcg,
                    "latency_ms": latency_ms,
                    "top_results": [
                        {
                            "arxiv_id": item.get("arxiv_id"),
                            "page_number": item.get("page_number"),
                            "similarity": item.get("similarity"),
                        }
                        for item in results
                    ],
                }
            )

    summary = {
        "experiment_name": "dense_exact_bge_base_v1",
        "dataset_version": dataset["dataset_version"],
        "embedding_model": EMBEDDING_MODEL,
        "retrieval_config": {"strategy": "exact_cosine", "top_k": TOP_K},
        "answerable_cases": len(per_query),
        "unanswerable_cases_deferred": sum(
            not case["answerable"] for case in dataset["cases"]
        ),
        "recall_at_5": sum(row["recall"] for row in per_query) / len(per_query),
        "mrr": sum(row["reciprocal_rank"] for row in per_query) / len(per_query),
        "ndcg_at_5": sum(row["ndcg"] for row in per_query) / len(per_query),
        "p95_latency_ms": p95(latencies),
        "cost_per_query_usd": None,
        "faithfulness": None,
        "git_sha": git_sha(),
        "per_query": per_query,
    }

    pool = await asyncpg.create_pool(database_url(), min_size=1, max_size=2)
    try:
        async with pool.acquire() as connection:
            corpus_rows = await connection.fetch(
                "SELECT source_sha256 FROM documents ORDER BY source_sha256"
            )
            if not corpus_rows:
                raise SystemExit(
                    "No documents are ingested; cannot record a corpus version."
                )
            corpus_digest = hashlib.sha256(
                "|".join(row["source_sha256"].strip() for row in corpus_rows).encode()
            ).hexdigest()
            run_id = await connection.fetchval(
                """
                INSERT INTO eval_runs (
                    experiment_name, dataset_version, corpus_version, embedding_model,
                    retrieval_config, recall_at_5, mrr, ndcg_at_5, p95_latency_ms,
                    cost_per_query_usd, git_sha, notes
                )
                VALUES ($1, $2, $3, $4, $5::jsonb, $6, $7, $8, $9, $10, $11, $12)
                RETURNING id
                """,
                summary["experiment_name"],
                summary["dataset_version"],
                corpus_digest,
                EMBEDDING_MODEL,
                json.dumps(summary["retrieval_config"]),
                summary["recall_at_5"],
                summary["mrr"],
                summary["ndcg_at_5"],
                summary["p95_latency_ms"],
                None,
                summary["git_sha"],
                "Retrieval-only baseline; answer faithfulness and inference cost are not measured.",
            )
    finally:
        await pool.close()

    summary["eval_run_id"] = str(run_id)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    output_path = RESULTS_DIR / f"{run_id}.json"
    output_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {key: value for key, value in summary.items() if key != "per_query"},
            indent=2,
        )
    )
    print(f"Detailed report: {output_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
