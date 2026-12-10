import asyncio

from app.services.chunking import chunk_pages
from app.services.embeddings import get_embedder
from app.services.extraction import PageText
from app.services.llm import ExtractiveLLM
from app.services.prompts import NOT_FOUND_MESSAGE
from app.services.rag import RagPipeline, cited_indices, is_not_found
from app.services.vector_store import get_vector_store
from tests.conftest import LEASE_TEXT


def ingest(user_id: int = 1) -> None:
    chunks = chunk_pages([PageText(page=1, text=LEASE_TEXT)], chunk_size=200, overlap=40)
    get_vector_store().add_chunks(
        user_id=user_id,
        document_id=1,
        filename="lease.txt",
        chunks=chunks,
        embeddings=get_embedder().embed([c.text for c in chunks]),
    )


def run(coro):
    return asyncio.run(coro)


def test_cited_indices():
    assert cited_indices("Rent is Rs. 25,000 [1][3] and due on the 5th [1, 2].") == [1, 3, 2]
    assert cited_indices("No citations here.") == []


def test_is_not_found():
    assert is_not_found(NOT_FOUND_MESSAGE)
    assert not is_not_found("The rent is Rs. 25,000 [1].")


def test_answer_has_citation_with_source_passage():
    ingest()
    result = run(RagPipeline(llm=ExtractiveLLM()).answer(1, "What is the monthly rent?"))
    assert result["found"] is True
    assert "25,000" in result["answer"]
    src = result["sources"][0]
    assert src["filename"] == "lease.txt"
    assert "25,000" in src["text"]


def test_no_documents_means_not_found_without_llm_call():
    class ExplodingLLM(ExtractiveLLM):
        async def stream_answer(self, *args, **kwargs):  # pragma: no cover - must not be called
            raise AssertionError("LLM should not be called when nothing is retrieved")
            yield ""

    result = run(RagPipeline(llm=ExplodingLLM()).answer(1, "What is the rent?"))
    assert result["found"] is False
    assert result["answer"] == NOT_FOUND_MESSAGE
    assert result["sources"] == []


def test_unanswerable_question_says_so():
    ingest()
    result = run(RagPipeline(llm=ExtractiveLLM()).answer(1, "Who won the cricket world cup in 2011?"))
    assert result["found"] is False


def test_second_identical_question_is_cached():
    ingest()
    pipe = RagPipeline(llm=ExtractiveLLM())
    first = run(pipe.answer(1, "What is the monthly rent?"))
    second = run(pipe.answer(1, "what is the monthly rent"))  # normalized to the same key
    assert first["cached"] is False and second["cached"] is True
    assert first["answer"] == second["answer"]


def test_follow_up_question_uses_history():
    ingest()
    history = [
        {"role": "user", "content": "What is the security deposit?"},
        {"role": "assistant", "content": "It is Rs. 1,00,000 [1]."},
    ]
    result = run(RagPipeline(llm=ExtractiveLLM()).answer(1, "When is it refunded?", history=history))
    assert "30 days" in result["answer"]
    assert "deposit" in result["standalone_question"].lower()
