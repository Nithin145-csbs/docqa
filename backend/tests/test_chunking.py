import pytest

from app.services.chunking import chunk_pages
from app.services.extraction import PageText


def _long_text(n_sentences: int = 40) -> str:
    return " ".join(f"Sentence number {i} talks about clause {i} of the lease." for i in range(n_sentences))


def test_short_text_is_one_chunk():
    chunks = chunk_pages([PageText(page=1, text="Rent is Rs. 25,000.")], chunk_size=200, overlap=20)
    assert len(chunks) == 1
    assert chunks[0].text == "Rent is Rs. 25,000."
    assert chunks[0].page == 1
    assert chunks[0].chunk_index == 0


def test_chunks_respect_max_size():
    chunks = chunk_pages([PageText(page=1, text=_long_text())], chunk_size=200, overlap=40)
    assert len(chunks) > 5
    assert all(0 < len(c.text) <= 200 for c in chunks)


def test_consecutive_chunks_overlap():
    chunks = chunk_pages([PageText(page=1, text=_long_text())], chunk_size=200, overlap=80)
    for prev, nxt in zip(chunks, chunks[1:], strict=False):
        last_sentence = prev.text.split(". ")[-1].rstrip(".")
        assert last_sentence in nxt.text, "the end of each chunk should be repeated at the start of the next"


def test_zero_overlap_has_no_repetition():
    chunks = chunk_pages([PageText(page=1, text=_long_text())], chunk_size=200, overlap=0)
    joined = " ".join(c.text for c in chunks)
    assert joined.count("Sentence number 3 ") == 1


def test_all_text_is_covered():
    text = _long_text(25)
    chunks = chunk_pages([PageText(page=1, text=text)], chunk_size=150, overlap=30)
    for i in range(25):
        assert any(f"Sentence number {i} " in c.text for c in chunks)


def test_chunks_never_cross_pages_and_keep_page_numbers():
    pages = [PageText(page=1, text="Page one text. " * 30), PageText(page=2, text="Page two text. " * 30)]
    chunks = chunk_pages(pages, chunk_size=120, overlap=20)
    assert {c.page for c in chunks} == {1, 2}
    assert all("two" not in c.text for c in chunks if c.page == 1)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_paragraph_boundaries_are_preferred():
    text = "First paragraph about rent.\n\nSecond paragraph about the deposit."
    chunks = chunk_pages([PageText(page=None, text=text)], chunk_size=40, overlap=0)
    assert [c.text for c in chunks] == ["First paragraph about rent.", "Second paragraph about the deposit."]


def test_very_long_word_is_hard_split():
    chunks = chunk_pages([PageText(page=1, text="x" * 500)], chunk_size=100, overlap=10)
    assert all(len(c.text) <= 100 for c in chunks)
    assert sum(len(c.text) for c in chunks) >= 500


@pytest.mark.parametrize("size,overlap", [(0, 0), (100, 100), (100, -1)])
def test_invalid_arguments(size, overlap):
    with pytest.raises(ValueError):
        chunk_pages([PageText(page=1, text="abc")], chunk_size=size, overlap=overlap)
