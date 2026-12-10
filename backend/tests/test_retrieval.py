from app.services.chunking import Chunk
from app.services.embeddings import HashEmbedder
from app.services.retrieval import RetrievalConfig, keyword_overlap, rerank, retrieve
from app.services.vector_store import StoredChunk, get_vector_store

embedder = HashEmbedder()


def add(user_id: int, document_id: int, texts: list[str], filename: str = "lease.pdf") -> None:
    chunks = [Chunk(text=t, page=i + 1, chunk_index=i) for i, t in enumerate(texts)]
    get_vector_store().add_chunks(
        user_id=user_id,
        document_id=document_id,
        filename=filename,
        chunks=chunks,
        embeddings=embedder.embed(texts),
    )


TEXTS = [
    "The monthly rent is Rs. 25,000 payable before the 5th of each month.",
    "Pets are not allowed in the premises without written consent.",
    "The security deposit of Rs. 1,00,000 is refundable within 30 days.",
    "The lock-in period is eleven months from the start date.",
]


def test_most_relevant_chunk_ranks_first():
    add(1, 10, TEXTS)
    results = retrieve(1, "Are pets allowed?", RetrievalConfig(top_k=2, rerank=False))
    assert results[0].text.startswith("Pets are not allowed")
    assert results[0].page == 2
    assert results[0].filename == "lease.pdf"


def test_top_k_limits_results():
    add(1, 10, TEXTS)
    assert len(retrieve(1, "rent", RetrievalConfig(top_k=3))) == 3


def test_user_isolation():
    """User 2 must never see user 1's chunks, even for a perfect match."""
    add(1, 10, TEXTS)
    add(2, 20, ["User two's lease says rent is Rs. 9,000."], filename="other.txt")
    results = retrieve(2, "The monthly rent is Rs. 25,000", RetrievalConfig(top_k=5))
    assert results and all(r.document_id == 20 for r in results)
    assert retrieve(3, "rent", RetrievalConfig(top_k=5)) == []


def test_document_filter():
    add(1, 10, TEXTS[:2], filename="a.pdf")
    add(1, 11, TEXTS[2:], filename="b.pdf")
    results = retrieve(1, "rent deposit pets", RetrievalConfig(top_k=5), document_ids=[11])
    assert {r.document_id for r in results} == {11}


def test_keyword_overlap_ignores_stopwords_and_plurals():
    assert keyword_overlap("What is the deposit?", "Security deposit: Rs. 50,000") == 1.0
    assert keyword_overlap("Are pets allowed?", "No pet is allowed") == 1.0
    assert keyword_overlap("the of and", "anything") == 0.0


def test_rerank_promotes_keyword_matches():
    candidates = [
        StoredChunk(1, "a", 1, 0, "Either party must give a two month notice period.", similarity=0.55),
        StoredChunk(1, "a", 1, 1, "The lock-in period is eleven months.", similarity=0.52),
    ]
    ranked = rerank("What is the lock-in period?", candidates, alpha=0.7)
    assert ranked[0].chunk_index == 1
    assert ranked[0].score > ranked[1].score
