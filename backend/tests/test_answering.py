from app.generation.answering import (
    build_context,
    verify_citation_markers,
)


def test_build_context_preserves_source_provenance() -> None:
    context, citations, eval_contexts = build_context(
        [
            {
                "chunk_id": "chunk-1",
                "document_id": "doc-1",
                "title": "LoRA",
                "arxiv_id": "2106.09685",
                "page_number": 4,
                "content": "Low-rank adaptation freezes pretrained weights.",
                "source_url": "https://arxiv.org/abs/2106.09685",
            }
        ]
    )

    assert "[C1]" in context
    assert "PDF page: 4" in context
    assert citations[0]["chunk_id"] == "chunk-1"
    assert eval_contexts[0].endswith("Low-rank adaptation freezes pretrained weights.")


def test_citation_verifier_accepts_only_retrieved_citation_ids() -> None:
    citations = [{"citation_id": "C1"}, {"citation_id": "C2"}]
    result = verify_citation_markers("LoRA is parameter-efficient [C1]. [C9]", citations)

    assert result["valid"] is False
    assert result["valid_citations"] == ["C1"]
    assert result["unknown_citations"] == ["C9"]
    assert result["citation_warning"] is not None


def test_citation_verifier_warns_when_answer_has_no_citation() -> None:
    result = verify_citation_markers("The paper studies LoRA.", [{"citation_id": "C1"}])

    assert result["valid"] is False
    assert result["has_citation"] is False
    assert "no verifiable citation" in result["citation_warning"]
