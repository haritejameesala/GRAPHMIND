#!/usr/bin/env python3
"""Compare Dense, Hybrid and Neo4j GraphRAG on the same source-grounded questions."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import subprocess
import time
from collections import defaultdict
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
    results: list[dict[str, Any]], expected_refs: list[dict[str, Any]]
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
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def database_url() -> str:
    explicit = os.getenv("EVAL_DATABASE_URL")
    if explicit:
        return explicit
    user = os.getenv("POSTGRES_USER", "graphmind")
    password = os.getenv("POSTGRES_PASSWORD", "graphmind_local_only")
    database = os.getenv("POSTGRES_DB", "graphmind")
    port = os.getenv("POSTGRES_PORT", "55433")
    return f"postgresql://{user}:{password}@localhost:{port}/{database}"


def api_headers() -> dict[str, str]:
    token = os.getenv("API_AUTH_TOKEN")
    return {"X-GraphMind-API-Key": token} if token else {}


def category_summary(rows: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["category"]].append(row)
    return {
        category: {
            "cases": len(values),
            "recall": sum(item["recall"] for item in values) / len(values),
            "mrr": sum(item["mrr"] for item in values) / len(values),
            "ndcg_at_5": sum(item["ndcg_at_5"] for item in values) / len(values),
            "p95_latency_ms": p95([item["latency_ms"] for item in values]) or 0.0,
        }
        for category, values in sorted(grouped.items())
    }


async def evaluate(
    client: httpx.AsyncClient,
    api_url: str,
    mode: str,
    dataset: dict[str, Any],
    *,
    top_k: int,
    candidate_k: int,
    rrf_k: int,
    max_hops: int,
) -> dict[str, Any]:
    cases = [case for case in dataset["cases"] if case["answerable"]]
    if not cases:
        raise SystemExit("No answerable golden cases are curated yet.")

    endpoint = f"{api_url.rstrip('/')}/v1/search/{mode}"

    def request_body(question: str) -> dict[str, Any]:
        body: dict[str, Any] = {"query": question, "top_k": top_k}
        if mode != "dense":
            body["candidate_k"] = candidate_k
        if mode in {"hybrid", "graph"}:
            body["rrf_k"] = rrf_k
        if mode == "graph":
            body["max_hops"] = max_hops
        return body

    warmup = await client.post(
        endpoint,
        json=request_body("GraphMind warmup LoRA VQAv2"),
    )
    warmup.raise_for_status()

    latencies: list[float] = []
    per_query: list[dict[str, Any]] = []
    for case in cases:
        started = time.perf_counter()
        response = await client.post(endpoint, json=request_body(case["question"]))
        latency = (time.perf_counter() - started) * 1000
        response.raise_for_status()
        payload = response.json()
        recall, mrr, ndcg = relevance_metrics(payload["results"], case["source_refs"])
        latencies.append(latency)
        row: dict[str, Any] = {
            "case_id": case["id"],
            "category": case["category"],
            "recall": recall,
            "mrr": mrr,
            "ndcg_at_5": ndcg,
            "latency_ms": latency,
        }
        if mode == "graph":
            row["hybrid_candidates"] = payload.get("hybrid_candidates", 0)
            row["graph_candidates"] = payload.get("graph_candidates", 0)
            row["graph_expanded_results"] = payload.get("graph_expanded_results", 0)
        per_query.append(row)

    return {
        "experiment_name": f"{mode}_retrieval_bge_base_v1",
        "retrieval": mode,
        "dataset_version": dataset["dataset_version"],
        "embedding_model": EMBEDDING_MODEL,
        "top_k": top_k,
        "candidate_k": candidate_k if mode != "dense" else None,
        "rrf_k": rrf_k if mode in {"hybrid", "graph"} else None,
        "max_hops": max_hops if mode == "graph" else None,
        "answerable_cases": len(per_query),
        "recall_at_5": sum(row["recall"] for row in per_query) / len(per_query),
        "mrr": sum(row["mrr"] for row in per_query) / len(per_query),
        "ndcg_at_5": sum(row["ndcg_at_5"] for row in per_query) / len(per_query),
        "p95_latency_ms": p95(latencies),
        "per_category": category_summary(per_query),
        "per_query": per_query,
    }


async def persist_run(connection: asyncpg.Connection, summary: dict[str, Any]) -> str:
    corpus_rows = await connection.fetch(
        "SELECT source_sha256 FROM documents ORDER BY source_sha256"
    )
    if not corpus_rows:
        raise SystemExit("No papers ingested; cannot persist a retrieval experiment.")
    if any(row["source_sha256"] is None for row in corpus_rows):
        raise SystemExit(
            "One or more corpus records lack a source SHA-256 fingerprint."
        )
    corpus_digest = hashlib.sha256(
        "|".join(row["source_sha256"].strip() for row in corpus_rows).encode()
    ).hexdigest()
    config = {
        "retrieval": summary["retrieval"],
        "top_k": summary["top_k"],
        "candidate_k": summary["candidate_k"],
        "rrf_k": summary["rrf_k"],
        "max_hops": summary["max_hops"],
    }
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
        json.dumps(config),
        summary["recall_at_5"],
        summary["mrr"],
        summary["ndcg_at_5"],
        summary["p95_latency_ms"],
        git_sha(),
        "Retrieval-only evaluation; answer quality and LLM cost are not included.",
    )
    return str(run_id)


async def main() -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(
        description="Compare Dense, Hybrid and Neo4j GraphRAG retrieval."
    )
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument(
        "--mode",
        choices=["dense", "hybrid", "graph", "both", "all"],
        default="all",
    )
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--candidate-k", type=int, default=20)
    parser.add_argument("--rrf-k", type=int, default=60)
    parser.add_argument("--max-hops", type=int, default=2)
    args = parser.parse_args()

    if not 1 <= args.top_k <= 20:
        raise SystemExit("--top-k must be between 1 and 20")
    if not args.top_k <= args.candidate_k <= 100:
        raise SystemExit("--candidate-k must be at least --top-k and at most 100")
    if not 1 <= args.rrf_k <= 200:
        raise SystemExit("--rrf-k must be between 1 and 200")
    if not 1 <= args.max_hops <= 3:
        raise SystemExit("--max-hops must be between 1 and 3")

    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    cases = dataset.get("cases", [])
    if not cases:
        raise SystemExit(
            "golden_set.json is empty. Curate source-verified cases before benchmarking."
        )
    modes = {
        "both": ["dense", "hybrid"],
        "all": ["dense", "hybrid", "graph"],
    }.get(args.mode, [args.mode])

    async with httpx.AsyncClient(timeout=180.0, headers=api_headers()) as client:
        reports = [
            await evaluate(
                client,
                args.api_url,
                mode,
                dataset,
                top_k=args.top_k,
                candidate_k=args.candidate_k,
                rrf_k=args.rrf_k,
                max_hops=args.max_hops,
            )
            for mode in modes
        ]

    pool = await asyncpg.create_pool(database_url(), min_size=1, max_size=2)
    try:
        async with pool.acquire() as connection:
            for report in reports:
                report["eval_run_id"] = await persist_run(connection, report)
    finally:
        await pool.close()

    comparison = {
        "dataset_version": dataset["dataset_version"],
        "golden_cases": len(cases),
        "git_sha": git_sha(),
        "shared_config": {
            "embedding_model": EMBEDDING_MODEL,
            "top_k": args.top_k,
            "candidate_k": args.candidate_k,
            "rrf_k": args.rrf_k,
            "max_hops": args.max_hops,
        },
        "experiments": reports,
        "notes": [
            "All retrievers use the same question set and corpus fingerprint.",
            "Graph mode combines Neo4j vector/claim traversal with PostgreSQL hybrid candidates.",
            "Unanswerable cases are excluded from relevance metrics and require a separate abstention evaluation.",
            "Do not interpret metric changes as causal if corpus, model or retrieval config differ.",
        ],
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    output_path = RESULTS_DIR / f"retrieval-comparison-{int(time.time())}.json"
    output_path.write_text(json.dumps(comparison, indent=2), encoding="utf-8")
    print(json.dumps(comparison, indent=2))
    print(f"Saved comparison to {output_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
