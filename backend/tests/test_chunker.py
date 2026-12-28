import pytest

from app.ingestion.chunker import chunk_pages


def test_chunks_preserve_page_and_have_overlap() -> None:
    words = [f"word{i}" for i in range(12)]
    chunks = chunk_pages([(3, " ".join(words))], words_per_chunk=5, overlap_words=2)

    assert [chunk.chunk_index for chunk in chunks] == [0, 1, 2, 3]
    assert all(chunk.page_number == 3 for chunk in chunks)
    assert chunks[0].content.split()[-2:] == chunks[1].content.split()[:2]
    assert chunks[1].content.split()[-2:] == chunks[2].content.split()[:2]
    assert chunks[2].content.split()[-2:] == chunks[3].content.split()[:2]


def test_chunks_do_not_mix_pages() -> None:
    chunks = chunk_pages([(1, "a b c"), (2, "d e f")], words_per_chunk=2, overlap_words=0)

    assert {chunk.page_number for chunk in chunks} == {1, 2}
    assert all(chunk.page_number == 1 for chunk in chunks if "a" in chunk.content)
    assert all(chunk.page_number == 2 for chunk in chunks if "d" in chunk.content)


@pytest.mark.parametrize(
    ("words_per_chunk", "overlap_words"),
    [(0, 0), (5, 5), (5, -1)],
)
def test_invalid_chunk_configuration(words_per_chunk: int, overlap_words: int) -> None:
    with pytest.raises(ValueError):
        chunk_pages(
            [(1, "some words")],
            words_per_chunk=words_per_chunk,
            overlap_words=overlap_words,
        )
