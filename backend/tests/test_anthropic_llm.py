"""Exercise AnthropicLLM against a fake Anthropic API (no network, no key).

httpx2.MockTransport answers the SDK's HTTP calls with the same Server-Sent
Events Anthropic sends, so the real streaming code path runs end to end.
"""

import asyncio
import json

import httpx2 as httpx  # the Anthropic SDK v2 is built on httpx2
from anthropic import AsyncAnthropic

from app.services.llm import AnthropicLLM
from app.services.retrieval import RetrievedChunk


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _stream_body(pieces: list[str]) -> bytes:
    events = [
        _sse(
            "message_start",
            {
                "type": "message_start",
                "message": {
                    "id": "msg_1",
                    "type": "message",
                    "role": "assistant",
                    "model": "claude-test",
                    "content": [],
                    "stop_reason": None,
                    "stop_sequence": None,
                    "usage": {"input_tokens": 10, "output_tokens": 1},
                },
            },
        ),
        _sse(
            "content_block_start",
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        ),
        *[
            _sse(
                "content_block_delta",
                {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": p}},
            )
            for p in pieces
        ],
        _sse("content_block_stop", {"type": "content_block_stop", "index": 0}),
        _sse(
            "message_delta",
            {
                "type": "message_delta",
                "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                "usage": {"output_tokens": 5},
            },
        ),
        _sse("message_stop", {"type": "message_stop"}),
    ]
    return "".join(events).encode()


def make_llm(requests: list[dict]) -> AnthropicLLM:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        if body.get("stream"):
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                content=_stream_body(["Rent is ", "Rs. 32,000 [1]."]),
            )
        return httpx.Response(
            200,
            json={
                "id": "msg_2",
                "type": "message",
                "role": "assistant",
                "model": "claude-test",
                "content": [{"type": "text", "text": "When is the security deposit refunded?"}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 5, "output_tokens": 5},
            },
        )

    client = AsyncAnthropic(api_key="test", http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return AnthropicLLM("test", "claude-test", "claude-test-small", 300, client=client)


CHUNK = RetrievedChunk(1, "lease.pdf", 1, 0, "The monthly rent is Rs. 32,000.", similarity=0.8, score=0.8)


async def _collect(llm: AnthropicLLM, history: list) -> str:
    return "".join([t async for t in llm.stream_answer("What is the rent?", [CHUNK], history)])


def test_streams_answer_and_sends_sources_in_prompt():
    requests: list[dict] = []
    llm = make_llm(requests)
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]
    answer = asyncio.run(_collect(llm, history))

    assert answer == "Rent is Rs. 32,000 [1]."
    sent = requests[0]
    assert sent["model"] == "claude-test" and sent["stream"] is True
    assert "ONLY" in sent["system"]
    assert [m["role"] for m in sent["messages"]] == ["user", "assistant", "user"]
    assert '<source id="1" file="lease.pdf" page="1">' in sent["messages"][-1]["content"]


def test_rewrite_query_uses_small_model():
    requests: list[dict] = []
    llm = make_llm(requests)
    history = [
        {"role": "user", "content": "What is the security deposit?"},
        {"role": "assistant", "content": "Rs. 1,60,000 [1]."},
    ]
    out = asyncio.run(llm.rewrite_query("When is it refunded?", history))
    assert out == "When is the security deposit refunded?"
    assert requests[0]["model"] == "claude-test-small"
