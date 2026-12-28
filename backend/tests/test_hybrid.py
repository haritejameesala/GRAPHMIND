import asyncio
from typing import Any

from app.retrieval.hybrid import extract_identifiers, hybrid_search, lexical_search


def test_extract_identifiers_finds_research_acronyms_and_versions() -> None:
    identifiers = extract_identifiers(
        "Compare LoRA, QLoRA, VQAv2, LLaVA-1.5 and MMBench."
    )
    normalized = {value.casefold() for value in identifiers}

    assert {"lora", "qlora", "vqav2", "llava-1.5", "mmbench"} <= normalized


def test_extract_identifiers_does_not_return_plain_title_case_words() -> None:
    identifiers = extract_identifiers("Which methods were evaluated on common datasets?")
    assert identifiers == []


class FakeHybridConnection:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    async def fetch(self, query: str, *args: Any) -> list[dict[str, Any]]:
        self.calls.append((query, args))
        if "ORDER BY c.embedding <=> $1::vector" in query:
            return [
                {
                    "chunk_id": "a",
                    "document_id": "doc-a",
                    "content": "dense content",
                    "title": "Paper A",
                    "arxiv_id": "1",
                    "page_number": 1,
                    "similarity": 0.9,
                },
                {
                    "chunk_id": "b",
                    "document_id": "doc-b",
                    "content": "other content",
                    "title": "Paper B",
                    "arxiv_id": "2",
                    "page_number": 2,
                    "similarity": 0.8,
                },
            ]
        if "websearch_to_tsquery" in query:
            return [
                {
                    "chunk_id": "c",
                    "document_id": "doc-c",
                    "content": "keyword content",
                    "title": "Paper C",
                    "arxiv_id": "3",
                    "page_number": 3,
                    "lexical_score": 0.6,
                },
                {
                    "chunk_id": "b",
                    "document_id": "doc-b",
                    "content": "other content",
                    "title": "Paper B",
                    "arxiv_id": "2",
                    "page_number": 2,
                    "lexical_score": 0.5,
                },
            ]
        if "WITH requested AS" in query:
            return [
                {
                    "chunk_id": "c",
                    "document_id": "doc-c",
                    "content": "contains QLoRA",
                    "title": "Paper C",
                    "arxiv_id": "3",
                    "page_number": 3,
                    "identifier_match_count": 1,
                }
            ]
        return []


def test_lexical_search_uses_postgres_full_text_query() -> None:
    connection = FakeHybridConnection()
    rows = asyncio.run(lexical_search(connection, "LoRA rank", limit=12))

    assert len(rows) == 2
    query, args = connection.calls[0]
    assert "websearch_to_tsquery('simple', $1)" in query
    assert args == ("LoRA rank", 12)


def test_hybrid_search_fuses_three_channels_using_reciprocal_ranks() -> None:
    connection = FakeHybridConnection()
    rows = asyncio.run(
        hybrid_search(
            connection,
            "Compare QLoRA",
            [0.1] * 768,
            top_k=3,
            candidate_k=10,
        )
    )

    assert [row["chunk_id"] for row in rows] == ["c", "b", "a"]
    assert rows[0]["retrieval_ranks"] == {"lexical": 1, "identifier": 1}
    assert rows[1]["retrieval_ranks"] == {"dense": 2, "lexical": 2}
    assert rows[2]["retrieval_ranks"] == {"dense": 1}
    assert rows[0]["rrf_score"] > rows[1]["rrf_score"] > rows[2]["rrf_score"]


def test_hybrid_search_validates_candidate_limit() -> None:
    connection = FakeHybridConnection()
    try:
        asyncio.run(
            hybrid_search(connection, "abc", [0.1] * 768, top_k=10, candidate_k=5)
        )
    except ValueError as exc:
        assert "candidate_k" in str(exc)
    else:
        raise AssertionError("Expected invalid candidate_k to raise ValueError")
