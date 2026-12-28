import importlib.util
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parents[2] / "eval" / "scripts" / "run_dense_eval.py"
SPEC = importlib.util.spec_from_file_location("run_dense_eval", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_relevance_metrics_reward_relevant_pages_at_top() -> None:
    results = [
        {"arxiv_id": "2106.09685", "page_number": 3},
        {"arxiv_id": "2305.14314", "page_number": 7},
        {"arxiv_id": "9999.00001", "page_number": 1},
    ]
    refs = [
        {"paper_id": "2106.09685", "page": 3, "quote": "source quote"},
        {"paper_id": "2305.14314", "page": 7, "quote": "another quote"},
    ]

    recall, mrr, ndcg = MODULE.relevance_metrics(results, refs)

    assert recall == 1.0
    assert mrr == 1.0
    assert ndcg == 1.0


def test_relevance_metrics_returns_zero_when_nothing_matches() -> None:
    recall, mrr, ndcg = MODULE.relevance_metrics(
        [{"arxiv_id": "1111.11111", "page_number": 1}],
        [{"paper_id": "2106.09685", "page": 3, "quote": "source quote"}],
    )

    assert (recall, mrr, ndcg) == (0.0, 0.0, 0.0)
