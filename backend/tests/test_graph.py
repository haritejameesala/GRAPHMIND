from app.graph.neo4j_store import extract_graph_concepts, extract_query_concepts


def test_graph_concepts_include_title_terms_and_technical_names() -> None:
    concepts = extract_graph_concepts(
        "QLoRA: Efficient Finetuning of Quantized LLMs",
        "QLoRA uses NF4 and LoRA adapters with a frozen 4-bit backbone.",
    )
    assert "qlora" in concepts
    assert "finetuning" in concepts
    assert "nf4" in concepts
    assert "lora" in concepts


def test_query_concepts_remove_common_stopwords() -> None:
    assert extract_query_concepts(
        "How does QLoRA reduce memory requirements?"
    ) == ["qlora", "reduce", "memory", "requirements"]
