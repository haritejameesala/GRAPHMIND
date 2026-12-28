import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TextChunk:
    chunk_index: int
    page_number: int
    content: str


def chunk_pages(
    pages: list[tuple[int, str]],
    *,
    words_per_chunk: int = 350,
    overlap_words: int = 50,
) -> list[TextChunk]:
    """Create page-bounded chunks while preserving stable page provenance."""
    if words_per_chunk <= 0:
        raise ValueError("words_per_chunk must be positive")
    if overlap_words < 0 or overlap_words >= words_per_chunk:
        raise ValueError("overlap_words must be non-negative and smaller than chunk size")

    chunks: list[TextChunk] = []
    step = words_per_chunk - overlap_words

    for page_number, text in pages:
        words = re.findall(r"\S+", text)
        for start in range(0, len(words), step):
            window = words[start : start + words_per_chunk]
            if not window:
                continue
            chunks.append(
                TextChunk(
                    chunk_index=len(chunks),
                    page_number=page_number,
                    content=" ".join(window),
                )
            )
            if start + words_per_chunk >= len(words):
                break

    return chunks
