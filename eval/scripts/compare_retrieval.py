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
    recall = len({source for source in retrieved if source in relevant}) / len(relevant)
    reciprocal_rank = next(
        (1.0 / rank for rank, hit in enumerate(retrieved_relevant, 1) if hit), 0.0
    )
    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank, hit in enumerate(retrieved_relevant, 1)
        if hit
    )
    ideal_hits = min(len(relevant), len(results))
    ideal_dcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return recall, reciprocal_rank, dcg / ideal_dcg if ideal_dcg else 0.0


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


async def evaluate(api_url: str, mode: str, dataset: dict[str, Any], top_k: int) -> dict[str, Any]:
    cases = [case for case in dataset["cases"] if case["answerable"]]
    if not cases:
        raise SystemExit("No answerable golden cases are curated yet.")
    endpoint = "dense" if mode == "dense" else "hybrid"
    latencies: list[float] = []
    per_query: list[dict[str, Any]] = []

    async with httpx.AsyncClient(timeout=180.0) as client:
        warmup = await client.post(
            f"{api_url.rstrip('/')}/v1/search/{endpoint}",
            json={"query": "GraphMind warmup LoRA VQAv2", "top_k": top_k},
        )
        warmup.raise_for_status()

        for case in cases:
            started = time.perf_counter()
            response = await client.post(
                f"{api_url.rstrip('/')}/v1/search/{endpoint}",
                json={"query": case["question"], "top_k": top_k},
            )
            latency = (time.perf_counter() - started) * 1000
            response.raise_for_status()
            recall, mrr, ndcg = relevance_metrics(response.json()["results"], case["source_refs"])
            latencies.append(latency)
            per_query.append(
                {
                    "case_id": case["id"],
                    "category": case["category"],
                    "recall": recall,
                    "mrr": mrr,
                    "ndcg_at_5": ndcg,
                    "latency_ms": latency,
                }
            )

    return {
        "experiment_name": f"{mode}_retrieval_bge_base_v1",
        "retrieval": mode,
        "dataset_version": dataset["dataset_version"],
        "embedding_model": EMBEDDING_MODEL,
        "top_k": top_k,
        "answerable_cases": len(per_query),
        "recall_at_5": sum(row["recall"] for row in per_query) / len(per_query),
        "mrr": sum(row["mrr"] for row in per_query) / len(per_query),
        "ndcg_at_5": sum(row["ndcg_at_5"] for row in per_query) / len(per_query),
        "p95_latency_ms": p95(latencies),
        "per_query": per_query,
    }


async def persist_run(connection: asyncpg.Connection, summary: dict[str, Any]) -> str:
    corpus_rows = await connection.fetch(
        "SELECT source_sha256 FROM documents ORDER BY source_sha256"
    )
    if not corpus_rows:
        raise SystemExit("No papers ingested; cannot persist a retrieval experiment.")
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
        VALUES ($1, $2, $3, $4, $5::jsonb, $6, $7, $8, $9, NULL, $10, $11)
        RETURNING id
        """,
        summary["experiment_name"],
        summary["dataset_version"],
        corpus_digest,
        EMBEDDING_MODEL,
        json.dumps({"retrieval": summary["retrieval"], "top_k": summary["top_k"]}),
        summary["recall_at_5"],
        summary["mrr"],
        summary["ndcg_at_5"],
        summary["p95_latency_ms"],
        git_sha(),
        "Retrieval-only evaluation; no answer generation or LLM cost included.",
    )
    return str(run_id)


async def main() -> int:
    parser = argparse.ArgumentParser(description="Compare Dense and Hybrid RAG retrieval.")
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument("--mode", choices=["dense", "hybrid", "both"], default="both")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    if not 1 <= args.top_k <= 20:
        raise SystemExit("--top-k must be between 1 and 20")

    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    modes = ["dense", "hybrid"] if args.mode == "both" else [args.mode]
    reports = [await evaluate(args.api_url, mode, dataset, args.top_k) for mode in modes]

    pool = await asyncpg.create_pool(database_url(), min_size=1, max_size=2)
    try:
        async with pool.acquire() as connection:
            for report in reports:
                report["eval_run_id"] = await persist_run(connection, report)
    finally:
        await pool.close()

    comparison = {
        "dataset_version": dataset["dataset_version"],
        "git_sha": git_sha(),
        "experiments": reports,
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    output_path = RESULTS_DIR / f"retrieval-comparison-{int(time.time())}.json"
    output_path.write_text(json.dumps(comparison, indent=2), encoding="utf-8")
    print(json.dumps(comparison, indent=2))
    print(f"Saved comparison to {output_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
