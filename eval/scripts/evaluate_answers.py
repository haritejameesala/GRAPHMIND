#!/usr/bin/env python3
"""Evaluate GraphMind answers with DeepEval using Gemini as the judge."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any

import httpx
from deepeval.metrics import (
    AnswerRelevancyMetric,
    ContextualRelevancyMetric,
    FaithfulnessMetric,
)
from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase
from dotenv import load_dotenv
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = ROOT / "golden_set.json"
RESULTS_DIR = ROOT / "results"


class GeminiJudge(DeepEvalBaseLLM):
    """DeepEval judge adapter using the Google GenAI SDK directly."""

    def __init__(self, model_name: str, api_key: str) -> None:
        self.model_name = model_name.removeprefix("gemini/")
        self.client = genai.Client(api_key=api_key)
        self.request_count = 0
        self.prompt_tokens = 0
        self.output_tokens = 0

    def load_model(self) -> None:
        return None

    def generate(self, prompt: str) -> str:
        response = self.client.models.generate_content(
            model=self.model_name,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0),
        )
        self.request_count += 1
        usage = getattr(response, "usage_metadata", None)
        if usage is not None:
            self.prompt_tokens += int(getattr(usage, "prompt_token_count", 0) or 0)
            self.output_tokens += int(getattr(usage, "candidates_token_count", 0) or 0)
        text = getattr(response, "text", None)
        if not text:
            raise RuntimeError("Gemini judge returned an empty response.")
        return str(text)

    async def a_generate(self, prompt: str) -> str:
        return await asyncio.to_thread(self.generate, prompt)

    def get_model_name(self) -> str:
        return self.model_name


def metric_result(metric: Any) -> dict[str, Any]:
    return {
        "score": float(metric.score),
        "success": bool(metric.success),
        "reason": getattr(metric, "reason", None),
    }


async def evaluate_case(
    client: httpx.AsyncClient,
    api_url: str,
    case: dict[str, Any],
    retrieval_mode: str,
    judge: GeminiJudge,
    max_hops: int,
) -> dict[str, Any]:
    response = await client.post(
        f"{api_url.rstrip('/')}/v1/answers",
        json={
            "question": case["question"],
            "retrieval_mode": retrieval_mode,
            "top_k": 5,
            "max_hops": max_hops,
        },
    )
    response.raise_for_status()
    answer_result = response.json()

    test_case = LLMTestCase(
        input=case["question"],
        actual_output=answer_result["answer"],
        expected_output=case["expected_answer"],
        retrieval_context=answer_result["evaluation_contexts"],
    )

    metrics = {
        "contextual_relevancy": ContextualRelevancyMetric(
            threshold=0.70, model=judge, include_reason=True
        ),
        "faithfulness": FaithfulnessMetric(
            threshold=0.75, model=judge, include_reason=True
        ),
        "answer_relevancy": AnswerRelevancyMetric(
            threshold=0.70, model=judge, include_reason=True
        ),
    }
    for metric in metrics.values():
        metric.measure(test_case)

    return {
        "case_id": case["id"],
        "retrieval_mode": retrieval_mode,
        "answer": answer_result["answer"],
        "citation_check": answer_result["citation_check"],
        "answer_model": answer_result["model"],
        "usage": answer_result["usage"],
        "estimated_answer_cost_usd": answer_result["estimated_cost_usd"],
        **{name: metric_result(metric) for name, metric in metrics.items()},
    }


async def main() -> int:
    load_dotenv(ROOT.parent / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument(
        "--retrieval", choices=["dense", "hybrid", "graph"], default="hybrid"
    )
    parser.add_argument("--max-hops", type=int, default=2)
    parser.add_argument(
        "--split", choices=["development", "held_out"], default="development"
    )
    parser.add_argument("--max-cases", type=int, default=5)
    args = parser.parse_args()

    judge_model = os.getenv("DEEPEVAL_JUDGE_MODEL")
    gemini_api_key = os.getenv("GEMINI_API_KEY")
    if not judge_model:
        raise SystemExit("Set DEEPEVAL_JUDGE_MODEL in the project .env file.")
    if not gemini_api_key:
        raise SystemExit("Set GEMINI_API_KEY in the project .env file.")
    if not 1 <= args.max_hops <= 3:
        raise SystemExit("--max-hops must be between 1 and 3")
    if args.max_cases < 1:
        raise SystemExit("--max-cases must be positive")

    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    cases = [
        case
        for case in dataset["cases"]
        if case["answerable"] and case["split"] == args.split
    ][: args.max_cases]
    if not cases:
        raise SystemExit(
            f"No answerable {args.split} cases are available in golden_set.json."
        )

    judge = GeminiJudge(judge_model, gemini_api_key)
    results: list[dict[str, Any]] = []
    generation_costs: list[float] = []
    started = time.perf_counter()

    api_key = os.getenv("API_AUTH_TOKEN")
    headers = {"X-GraphMind-API-Key": api_key} if api_key else {}
    async with httpx.AsyncClient(timeout=180.0, headers=headers) as client:
        for case in cases:
            result = await evaluate_case(
                client, args.api_url, case, args.retrieval, judge, args.max_hops
            )
            results.append(result)
            cost = result["estimated_answer_cost_usd"]
            if cost is not None:
                generation_costs.append(float(cost))

    def average(metric_name: str) -> float:
        return sum(row[metric_name]["score"] for row in results) / len(results)

    report = {
        "experiment": "deepeval_answer_quality",
        "dataset_version": dataset["dataset_version"],
        "split": args.split,
        "retrieval": args.retrieval,
        "max_hops": args.max_hops if args.retrieval == "graph" else None,
        "answer_cases": len(results),
        "answer_model": results[0]["answer_model"],
        "judge_model": judge.get_model_name(),
        "aggregate": {
            "contextual_relevancy": average("contextual_relevancy"),
            "faithfulness": average("faithfulness"),
            "answer_relevancy": average("answer_relevancy"),
            "answer_generation_cost_usd_per_known_query": (
                sum(generation_costs) / len(generation_costs)
                if generation_costs
                else None
            ),
            "answer_cost_known_queries": len(generation_costs),
            "judge_requests": judge.request_count,
            "judge_prompt_tokens": judge.prompt_tokens,
            "judge_output_tokens": judge.output_tokens,
            "judge_cost_usd": None,
            "evaluation_wall_time_seconds": round(time.perf_counter() - started, 3),
            "citation_marker_valid_rate": (
                sum(1 for row in results if row["citation_check"]["valid"])
                / len(results)
            ),
        },
        "per_case": results,
        "notes": [
            "Gemini judge token usage is recorded; judge cost is null until a verified price table is configured.",
            "Answer-generation cost is shown only when LiteLLM has pricing metadata.",
            "Only answerable cases are scored by these three metrics; abstention cases need a separate refusal evaluation.",
            "Citation marker validity checks IDs and source mapping, not semantic entailment. Faithfulness is scored separately.",
        ],
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    output = RESULTS_DIR / (
        f"answer-eval-{args.retrieval}-{args.split}-{int(time.time())}.json"
    )
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Saved report: {output.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
