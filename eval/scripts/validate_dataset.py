#!/usr/bin/env python3
"""Validate the structure and composition of GraphMind's golden evaluation dataset."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

DATASET_PATH = Path(__file__).resolve().parents[1] / "golden_set.json"
VALID_CATEGORIES = {"single_hop", "multi_hop", "unanswerable"}
VALID_SPLITS = {"development", "held_out"}


def validate_case(case: dict[str, Any], index: int) -> list[str]:
    errors: list[str] = []
    required = {
        "id",
        "category",
        "question",
        "answerable",
        "expected_answer",
        "expected_claims",
        "source_refs",
        "expected_behavior",
        "split",
    }
    missing = required - case.keys()
    if missing:
        return [f"case[{index}] missing fields: {', '.join(sorted(missing))}"]

    prefix = f"case[{index}] ({case.get('id')})"
    category = case.get("category")
    answerable = case.get("answerable")
    split = case.get("split")
    refs = case.get("source_refs")
    claims = case.get("expected_claims")

    if category not in VALID_CATEGORIES:
        errors.append(f"{prefix}: invalid category")
    if split not in VALID_SPLITS:
        errors.append(f"{prefix}: split must be development or held_out")
    if not isinstance(case.get("question"), str) or len(case["question"].strip()) < 10:
        errors.append(f"{prefix}: question must contain at least 10 characters")
    if not isinstance(answerable, bool):
        errors.append(f"{prefix}: answerable must be boolean")
        return errors
    if not isinstance(refs, list) or not isinstance(claims, list):
        errors.append(f"{prefix}: source_refs and expected_claims must be arrays")
        return errors

    if category == "unanswerable" and answerable:
        errors.append(f"{prefix}: unanswerable category requires answerable=false")
    if category in {"single_hop", "multi_hop"} and not answerable:
        errors.append(f"{prefix}: answerable category requires answerable=true")

    if answerable:
        if (
            not isinstance(case.get("expected_answer"), str)
            or not case["expected_answer"].strip()
        ):
            errors.append(f"{prefix}: answerable case requires expected_answer")
        if not claims:
            errors.append(f"{prefix}: answerable case requires expected_claims")
        if not refs:
            errors.append(f"{prefix}: answerable case requires source_refs")
        if case.get("expected_behavior") != "answer_with_citations":
            errors.append(f"{prefix}: answerable case must use answer_with_citations")
    else:
        if case.get("expected_answer") is not None:
            errors.append(
                f"{prefix}: unanswerable case must set expected_answer to null"
            )
        if refs or claims:
            errors.append(
                f"{prefix}: unanswerable case must not contain supporting refs or claims"
            )
        if case.get("expected_behavior") != "abstain":
            errors.append(f"{prefix}: unanswerable case must expect abstention")

    seen_refs: set[tuple[str, int]] = set()
    for ref_index, ref in enumerate(refs):
        if not isinstance(ref, dict):
            errors.append(f"{prefix}: source_refs[{ref_index}] must be an object")
            continue
        paper_id = ref.get("paper_id")
        page = ref.get("page")
        quote = ref.get("quote")
        if not isinstance(paper_id, str) or not paper_id.strip():
            errors.append(f"{prefix}: source_refs[{ref_index}] needs paper_id")
        if not isinstance(page, int) or page < 1:
            errors.append(
                f"{prefix}: source_refs[{ref_index}] needs a positive PDF page"
            )
        if not isinstance(quote, str) or len(quote.strip()) < 8:
            errors.append(
                f"{prefix}: source_refs[{ref_index}] needs an exact quote of at least 8 chars"
            )
        if isinstance(paper_id, str) and isinstance(page, int):
            key = (paper_id, page)
            if key in seen_refs:
                errors.append(
                    f"{prefix}: duplicate source reference {paper_id} page {page}"
                )
            seen_refs.add(key)

    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--require-minimum", type=int, default=0)
    parser.add_argument("--require-complete-targets", action="store_true")
    args = parser.parse_args()

    payload = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    cases = payload.get("cases")
    if not isinstance(cases, list):
        raise SystemExit("golden_set.json must contain a cases array")

    errors: list[str] = []
    seen_ids: set[str] = set()
    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            errors.append(f"case[{index}] must be an object")
            continue
        case_id = case.get("id")
        if isinstance(case_id, str):
            if case_id in seen_ids:
                errors.append(f"duplicate case id: {case_id}")
            seen_ids.add(case_id)
        errors.extend(validate_case(case, index))

    if len(cases) < args.require_minimum:
        errors.append(
            f"expected at least {args.require_minimum} cases, found {len(cases)}"
        )

    if args.require_complete_targets:
        expected_categories = payload.get("target_distribution", {})
        expected_splits = payload.get("target_split_distribution", {})
        actual_categories = Counter(
            case.get("category") for case in cases if isinstance(case, dict)
        )
        actual_splits = Counter(
            case.get("split") for case in cases if isinstance(case, dict)
        )
        for category, expected in expected_categories.items():
            if actual_categories[category] != expected:
                errors.append(
                    f"category {category}: expected {expected} cases, found {actual_categories[category]}"
                )
        for split, expected in expected_splits.items():
            if actual_splits[split] != expected:
                errors.append(
                    f"split {split}: expected {expected} cases, found {actual_splits[split]}"
                )

    if errors:
        print("\n".join(f"ERROR: {error}" for error in errors))
        return 1
    if not cases:
        print("VALID STRUCTURE: dataset is empty and awaiting source-grounded cases.")
    else:
        print(f"VALID: {len(cases)} golden evaluation cases.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
