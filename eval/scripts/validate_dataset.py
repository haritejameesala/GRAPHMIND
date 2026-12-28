#!/usr/bin/env python3
"""Validate the source-grounded GraphMind golden evaluation dataset."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

DATASET_PATH = Path(__file__).resolve().parents[1] / "golden_set.json"
VALID_CATEGORIES = {"single_hop", "multi_hop", "unanswerable"}


def validate_case(case: dict[str, Any], index: int) -> list[str]:
    errors: list[str] = []
    required = {
        "id", "category", "question", "answerable",
        "expected_answer", "expected_claims", "source_refs",
    }
    missing = required - case.keys()
    if missing:
        return [f"case[{index}] missing fields: {', '.join(sorted(missing))}"]

    case_id = case.get("id")
    prefix = f"case[{index}] ({case_id})"

    if case.get("category") not in VALID_CATEGORIES:
        errors.append(f"{prefix}: invalid category")
    if not isinstance(case.get("question"), str) or len(case["question"].strip()) < 10:
        errors.append(f"{prefix}: question must contain at least 10 characters")
    if not isinstance(case.get("answerable"), bool):
        errors.append(f"{prefix}: answerable must be boolean")
        return errors

    refs = case.get("source_refs")
    claims = case.get("expected_claims")
    if not isinstance(refs, list) or not isinstance(claims, list):
        errors.append(f"{prefix}: source_refs and expected_claims must be arrays")
        return errors

    if case["answerable"]:
        if not isinstance(case.get("expected_answer"), str) or not case["expected_answer"].strip():
            errors.append(f"{prefix}: answerable case requires expected_answer")
        if not claims:
            errors.append(f"{prefix}: answerable case requires expected_claims")
        if not refs:
            errors.append(f"{prefix}: answerable case requires source_refs")
        if case.get("expected_behavior", "answer_with_citations") != "answer_with_citations":
            errors.append(f"{prefix}: answerable case must use answer_with_citations")
    else:
        if case.get("expected_answer") is not None:
            errors.append(f"{prefix}: unanswerable case must set expected_answer to null")
        if refs or claims:
            errors.append(f"{prefix}: unanswerable case must not contain supporting refs or claims")
        if case.get("expected_behavior") != "abstain":
            errors.append(f"{prefix}: unanswerable case must explicitly expect abstention")

    for ref_index, ref in enumerate(refs):
        if not isinstance(ref, dict):
            errors.append(f"{prefix}: source_refs[{ref_index}] must be an object")
            continue
        if not ref.get("paper_id") or not isinstance(ref.get("page"), int) or not ref.get("quote"):
            errors.append(f"{prefix}: source_refs[{ref_index}] needs paper_id, page and quote")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--require-minimum", type=int, default=0)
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
        errors.append(f"expected at least {args.require_minimum} cases, found {len(cases)}")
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
