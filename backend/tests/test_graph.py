import asyncio

import pytest

from app.generation.answering import build_context, verify_citation_markers
from app.graph.extraction import validate_extraction
from app.graph.neo4j_store import graph_search, stable_id
from app.graph.ranking import fuse_hybrid_graph


def test_extraction_keeps_only_entities_and_source_verifiable_claims() -> None:
    passage = (
        "QLoRA combines quantization with LoRA adapters. The method reduces memory use "
        "while keeping a frozen 4-bit backbone during fine-tuning."
    )
    payload = {
        "entities": [
            {"name": "QLoRA", "type": "METHOD"},
            {"name": "LoRA adapters", "type": "TECHNIQUE"},
            {"name": "Unrelated Dataset", "type": "DATASET"},
        ],
        "claims": [
            {
                "subject": "QLoRA",
                "predicate": "USES_METHOD",
                "object": "LoRA adapters",
                "evidence_quote": "QLoRA combines quantization with LoRA adapters.",
                "confidence": 0.93,
                "polarity": "ASSERTED",
            },
            {
                "subject": "QLoRA",
                "predicate": "OUTPERFORMS",
                "object": "Unrelated Dataset",
                "evidence_quote": "This quotation does not occur in the source passage.",
                "confidence": 0.8,
                "polarity": "ASSERTED",
            },
        ],
    }
    result = validate_extraction(payload, passage)
    assert len(result["entities"]) == 3
    assert len(result["claims"]) == 1
    assert result["claims"][0]["confidence"] == 0.93


def test_extraction_rejects_unknown_predicates_and_normalizes_confidence() -> None:
    passage = "Alpha method introduces Beta technique in this experiment."
    payload = {
        "entities": [
            {"name": "Alpha method", "type": "METHOD"},
            {"name": "Beta technique", "type": "TECHNIQUE"},
        ],
        "claims": [
            {
                "subject": "Alpha method",
                "predicate": "MAGICALLY_BEATS",
                "object": "Beta technique",
                "evidence_quote": passage,
                "confidence": 1.5,
            },
            {
                "subject": "Alpha method",
                "predicate": "USES_METHOD",
                "object": "Beta technique",
                "evidence_quote": passage,
                "confidence": 1.5,
            },
        ],
    }
    result = validate_extraction(payload, passage)
    assert len(result["claims"]) == 1
    assert result["claims"][0]["confidence"] == 1.0


def test_graph_ids_are_stable_and_namespaced_by_kind() -> None:
    assert stable_id("entity", "QLoRA") == stable_id("entity", "qlora")
    assert stable_id("entity", "QLoRA") != stable_id("claim", "QLoRA")


def test_hybrid_graph_rrf_merges_same_chunk_without_losing_claim_provenance() -> None:
    hybrid = [{"chunk_id": "chunk-1", "document_id": "doc-1", "content": "hybrid"}]
    graph = [
        {
            "chunk_id": "chunk-1",
            "document_id": "doc-1",
            "content": "graph",
            "graph_claims": [{"predicate": "USES_METHOD", "evidence_quote": "exact passage quote"}],
            "seed_entities": ["Model A"],
            "connected_entities": ["Dataset B"],
            "graph_score": 2,
            "vector_score": 0.9,
        }
    ]
    results = fuse_hybrid_graph(hybrid, graph, top_k=5)
    assert len(results) == 1
    assert results[0]["retrieval_ranks"] == {"hybrid": 1, "graph": 1}
    assert results[0]["graph_claims"][0]["predicate"] == "USES_METHOD"
    assert results[0]["seed_entities"] == ["Model A"]


def test_graph_claim_context_gets_a_citation_to_its_supporting_chunk() -> None:
    context, citations, eval_contexts = build_context(
        [
            {
                "chunk_id": "context-chunk",
                "document_id": "context-doc",
                "title": "Connected paper",
                "arxiv_id": "2401.00001",
                "page_number": 3,
                "source_url": "https://arxiv.org/abs/2401.00001",
                "content": "Context passage retrieved from a related entity.",
                "graph_claims": [
                    {
                        "subject": "Method A",
                        "predicate": "EVALUATED_ON",
                        "object": "Dataset B",
                        "evidence_quote": "Method A was evaluated on Dataset B in this experiment.",
                        "confidence": 0.88,
                        "polarity": "ASSERTED",
                        "source_title": "Evidence paper",
                        "source_page": 6,
                        "source_chunk_id": "proof-chunk",
                        "source_document_id": "proof-doc",
                        "source_url": "https://example.com/paper.pdf",
                    }
                ],
            }
        ]
    )
    assert "[C1] Connected paper" in context
    assert "[C2] Source-backed graph relation" in context
    assert len(citations) == 2
    assert citations[1]["chunk_id"] == "proof-chunk"
    assert verify_citation_markers("Method A used Dataset B [C2].", citations)["valid"]
    assert len(eval_contexts) == 2


def test_graph_search_rejects_unbounded_traversal() -> None:
    with pytest.raises(ValueError, match="max_hops"):
        asyncio.run(graph_search(None, "neo4j", [0.1] * 768, max_hops=4))
