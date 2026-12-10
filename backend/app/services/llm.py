"""LLM providers behind one interface.

  - AnthropicLLM:  Claude via the Anthropic Messages API, streamed token by token.
  - ExtractiveLLM: an offline stand-in that quotes the best-matching sentence.
                   It lets tests, CI and the demo run without an API key.

Both expose:
    stream_answer(question, chunks, history) -> async iterator of text pieces
    rewrite_query(question, history)          -> standalone question for retrieval
"""

import asyncio
import re
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Any, Protocol

from app.core.config import get_settings
from app.services.chunking import with_header
from app.services.prompts import ANSWER_SYSTEM_PROMPT, NOT_FOUND_MESSAGE, REWRITE_SYSTEM_PROMPT, build_user_message
from app.services.retrieval import RetrievedChunk, keyword_overlap, terms

Turn = dict[str, str]  # {"role": "user" | "assistant", "content": "..."}


class LLM(Protocol):
    name: str

    def stream_answer(self, question: str, chunks: list[RetrievedChunk], history: list[Turn]) -> AsyncIterator[str]: ...

    async def rewrite_query(self, question: str, history: list[Turn]) -> str: ...


class AnthropicLLM:
    def __init__(self, api_key: str, model: str, rewrite_model: str, max_tokens: int, client: Any = None):
        from anthropic import AsyncAnthropic

        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is required when LLM_PROVIDER=anthropic")
        # `client` can be injected in tests (see tests/test_anthropic_llm.py).
        self.client = client or AsyncAnthropic(api_key=api_key, max_retries=2, timeout=60)
        self.model = model
        self.rewrite_model = rewrite_model
        self.max_tokens = max_tokens
        self.name = f"anthropic:{model}"

    async def stream_answer(
        self, question: str, chunks: list[RetrievedChunk], history: list[Turn]
    ) -> AsyncIterator[str]:
        # Earlier turns give the model conversational context; sources are attached
        # only to the latest question so the prompt stays small.
        messages = [{"role": t["role"], "content": t["content"]} for t in history]
        messages.append({"role": "user", "content": build_user_message(question, chunks)})
        async with self.client.messages.stream(
            model=self.model,
            max_tokens=self.max_tokens,
            system=ANSWER_SYSTEM_PROMPT,
            messages=messages,
        ) as stream:
            async for text in stream.text_stream:
                yield text

    async def rewrite_query(self, question: str, history: list[Turn]) -> str:
        convo = "\n".join(f"{t['role'].upper()}: {t['content'][:500]}" for t in history)
        resp = await self.client.messages.create(
            model=self.rewrite_model,
            max_tokens=200,
            system=REWRITE_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": f"Conversation:\n{convo}\n\nLatest question: {question}"}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        return text or question


# Split on sentence ends, but not after abbreviations like "Rs." or "Mr.".
_SENT = re.compile(r"(?<=[.!?])(?<!Rs\.)(?<!Mr\.)(?<!Ms\.)(?<!Dr\.)(?<!No\.)(?<!Mrs\.)\s+")
_FOLLOW_UP_HINT = re.compile(r"\b(it|its|that|this|they|them|those|these|he|she|same|also|what about)\b", re.I)


class ExtractiveLLM:
    """No-API-key fallback: returns the single sentence that best matches the question."""

    name = "extractive"

    async def stream_answer(
        self, question: str, chunks: list[RetrievedChunk], history: list[Turn]
    ) -> AsyncIterator[str]:
        # For rewritten follow-ups ("When is it refunded? What is the deposit?") the
        # first sentence is the user's actual question, so it gets extra weight.
        focus = question.split("?")[0]
        best: tuple[float, int, str] = (0.0, 0, "")
        for i, chunk in enumerate(chunks, start=1):
            for sent in _SENT.split(chunk.text):
                if len(sent.split()) < 4:  # skip headings like "3. Security Deposit."
                    continue
                # The sentence itself must match at least a third of the question's words that are
                # NOT in the file name ("koramangala" identifies the lease, not the answer). The
                # file name then breaks ties between leases (Koramangala vs. Andheri deposit).
                own = keyword_overlap(" ".join(terms(question) - terms(chunk.filename)), sent)
                overlap = keyword_overlap(question, with_header(chunk.filename, sent))
                score = overlap + 0.5 * keyword_overlap(focus, sent)
                if own >= 0.34 and overlap >= 0.34 and score > best[0]:
                    best = (score, i, sent.strip())
        answer = f"{best[2]} [{best[1]}]" if best[2] else NOT_FOUND_MESSAGE
        for word in answer.split(" "):  # simulate streaming
            yield word + " "
            await asyncio.sleep(0)

    async def rewrite_query(self, question: str, history: list[Turn]) -> str:
        # Heuristic: questions with pronouns ("it", "that") get the previous question appended.
        last_user = next((t["content"] for t in reversed(history) if t["role"] == "user"), "")
        if last_user and _FOLLOW_UP_HINT.search(question):
            return f"{question} {last_user}"
        return question


@lru_cache
def get_llm() -> LLM:
    s = get_settings()
    if s.llm_provider == "extractive":
        return ExtractiveLLM()
    return AnthropicLLM(s.anthropic_api_key, s.anthropic_model, s.anthropic_rewrite_model, s.max_answer_tokens)
