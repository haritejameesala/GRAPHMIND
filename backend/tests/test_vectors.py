import pytest

from app.embeddings.bge import vector_literal


def test_vector_literal_formats_768_dimensions() -> None:
    vector = [0.125] * 768
    literal = vector_literal(vector)

    assert literal.startswith("[0.12500000,")
    assert literal.endswith("0.12500000]")


def test_vector_literal_rejects_wrong_dimension() -> None:
    with pytest.raises(ValueError, match="Expected 768 dimensions"):
        vector_literal([0.1, 0.2])
