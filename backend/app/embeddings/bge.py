from functools import lru_cache

from fastembed import TextEmbedding

from app.core.config import settings


@lru_cache(maxsize=1)
def _model() -> TextEmbedding:
    return TextEmbedding(
        model_name=settings.embedding_model,
        cache_dir=settings.embedding_cache_path,
    )


def embed_documents(texts: list[str]) -> list[list[float]]:
    """Embed passages locally. No document text is sent to an external API."""
    if not texts:
        return []

    vectors = list(_model().embed(texts, batch_size=32))
    return [vector.astype(float).tolist() for vector in vectors]


def embed_query(query: str) -> list[float]:
    """Embed a query using the model's query-specific representation."""
    vectors = list(_model().query_embed(query))
    if len(vectors) != 1:
        raise RuntimeError("Embedding model returned an unexpected number of query vectors")
    return vectors[0].astype(float).tolist()


def vector_literal(vector: list[float]) -> str:
    if len(vector) != 768:
        raise ValueError(f"Expected 768 dimensions, received {len(vector)}")
    return "[" + ",".join(f"{value:.8f}" for value in vector) + "]"
