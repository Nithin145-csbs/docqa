"""The RAG pipeline: question -> retrieved sources -> streamed, cited answer.

    question ─► (follow-up?) rewrite ─► answer cache? ─hit─► done
                                            │ miss
                                            ▼
                                   retrieve top-k chunks
                                            │
                       best score < min_similarity? ─yes─► "I couldn't find..." (no LLM call)
                                            │ no
                                            ▼
                             stream LLM answer with [n] citations
                                            │
                              parse citations ─► cache ─► done

It yields small event dicts, which the API turns into Server-Sent Events:
    {"type": "status",  "message": "Searching your documents..."}
    {"type": "sources", "sources": [...]}      # what we retrieved
    {"type": "token",   "text": "The rent "}   # many of these
    {"type": "done",    "answer": ..., "sources": [...cited only], "found": true, ...}
"""

import asyncio
import re
import time
from collections.abc import AsyncIterator
from typing import Any

from app.core.config import get_settings
from app.schemas.models import Source
from app.services.cache import TTLCache, normalize_question, user_doc_version
from app.services.llm import LLM, Turn, get_llm
from app.services.prompts import NOT_FOUND_MESSAGE
from app.services.retrieval import RetrievalConfig, RetrievedChunk, retrieve

_CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")

answer_cache = TTLCache(max_items=get_settings().cache_max_items, ttl_seconds=get_settings().cache_ttl_seconds)


def to_sources(chunks: list[RetrievedChunk]) -> list[Source]:
    return [
        Source(
            index=i,
            document_id=c.document_id,
            filename=c.filename,
            page=c.page,
            chunk_index=c.chunk_index,
            text=c.text,
            score=round(c.score, 4),
        )
        for i, c in enumerate(chunks, start=1)
    ]


def cited_indices(answer: str) -> list[int]:
    """'Rent is Rs. 25,000 [1][3] and due on the 5th [1, 2].' -> [1, 3, 2]"""
    seen: list[int] = []
    for group in _CITATION.findall(answer):
        for n in group.split(","):
            idx = int(n.strip())
            if idx not in seen:
                seen.append(idx)
    return seen


def is_not_found(answer: str) -> bool:
    return NOT_FOUND_MESSAGE.lower().rstrip(".") in answer.lower()


class RagPipeline:
    def __init__(
        self, llm: LLM | None = None, config: RetrievalConfig | None = None, min_similarity: float | None = None
    ):
        s = get_settings()
        self.llm = llm or get_llm()
        self.config = config or RetrievalConfig.from_settings()
        self.min_similarity = s.min_similarity if min_similarity is None else min_similarity
        self.cache_enabled = s.cache_enabled

    def _cache_key(self, user_id: int, question: str, document_ids: list[int] | None) -> tuple:
        docs = tuple(sorted(document_ids)) if document_ids else None
        return (user_id, user_doc_version(user_id), normalize_question(question), docs, self.config, self.llm.name)

    async def stream(
        self,
        user_id: int,
        question: str,
        history: list[Turn] | None = None,
        document_ids: list[int] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        start = time.perf_counter()
        history = history or []

        def done(answer: str, sources: list[Source], found: bool, cached: bool, query: str) -> dict[str, Any]:
            return {
                "type": "done",
                "answer": answer,
                "sources": [s.model_dump() for s in sources],
                "found": found,
                "cached": cached,
                "standalone_question": query,
                "latency_ms": round((time.perf_counter() - start) * 1000, 1),
            }

        # 1. Follow-ups like "and what about the deposit?" need the conversation to make sense.
        query = question
        if history:
            yield {"type": "status", "message": "Understanding your follow-up..."}
            query = await self.llm.rewrite_query(question, history)

        # 2. Answer cache.
        key = self._cache_key(user_id, query, document_ids)
        if self.cache_enabled and (hit := answer_cache.get(key)) is not None:
            yield {"type": "sources", "sources": [s.model_dump() for s in hit["sources"]]}
            yield {"type": "token", "text": hit["answer"]}
            yield done(hit["answer"], hit["sources"], hit["found"], True, query)
            return

        # 3. Retrieval (CPU-bound embedding -> run in a thread so we don't block the event loop).
        yield {"type": "status", "message": "Searching your documents..."}
        chunks = await asyncio.to_thread(retrieve, user_id, query, self.config, document_ids)
        sources = to_sources(chunks)
        yield {"type": "sources", "sources": [s.model_dump() for s in sources]}

        # 4. "I don't know" guard: nothing relevant enough -> don't even ask the LLM.
        if not chunks or max(c.similarity for c in chunks) < self.min_similarity:
            yield {"type": "token", "text": NOT_FOUND_MESSAGE}
            result = {"answer": NOT_FOUND_MESSAGE, "sources": [], "found": False}
        else:
            # 5. Stream the answer.
            parts: list[str] = []
            async for text in self.llm.stream_answer(query, chunks, history):
                parts.append(text)
                yield {"type": "token", "text": text}
            answer = "".join(parts).strip()

            # 6. Keep only the sources the answer actually cites.
            if is_not_found(answer):
                result = {"answer": answer, "sources": [], "found": False}
            else:
                idx = [i for i in cited_indices(answer) if 1 <= i <= len(sources)]
                cited = [sources[i - 1] for i in idx] if idx else sources
                result = {"answer": answer, "sources": cited, "found": True}

        if self.cache_enabled:
            answer_cache.set(key, result)
        yield done(result["answer"], result["sources"], result["found"], False, query)

    async def answer(self, user_id: int, question: str, **kwargs: Any) -> dict[str, Any]:
        """Non-streaming helper (used by the evaluation script and tests)."""
        final: dict[str, Any] = {}
        async for event in self.stream(user_id, question, **kwargs):
            if event["type"] == "done":
                final = event
        return final
