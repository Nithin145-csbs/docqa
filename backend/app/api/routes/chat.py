"""Chat endpoints.

POST /api/chat/stream  -> Server-Sent Events (what the UI uses)
POST /api/chat         -> one JSON response (handy for scripts, curl and tests)

SSE is just a long HTTP response made of lines like:

    data: {"type": "token", "text": "The rent "}

    data: {"type": "token", "text": "is Rs. 25,000 [1]."}

The browser reads them as they arrive, so words appear while Claude is typing.
"""

import json
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.errors import NotFoundError
from app.core.rate_limit import chat_limiter, enforce
from app.db.models import Conversation, Message, User
from app.db.session import SessionLocal, get_db
from app.schemas.models import ChatRequest, ChatResponse, ConversationDetail, ConversationOut
from app.services.rag import RagPipeline

logger = logging.getLogger("docqa")
router = APIRouter(prefix="/api", tags=["chat"])


def _get_conversation(db: Session, user: User, conversation_id: int) -> Conversation:
    convo = db.get(Conversation, conversation_id)
    if convo is None or convo.user_id != user.id:
        raise NotFoundError("Conversation not found.")
    return convo


def _start_turn(db: Session, user: User, body: ChatRequest) -> tuple[int, list[dict[str, str]]]:
    """Find/create the conversation, load recent history, save the user's message."""
    if body.conversation_id:
        convo = _get_conversation(db, user, body.conversation_id)
    else:
        convo = Conversation(user_id=user.id, title=body.question.strip()[:80])
        db.add(convo)
        db.flush()
    n = get_settings().history_turns
    recent = list(
        db.scalars(select(Message).where(Message.conversation_id == convo.id).order_by(Message.id.desc()).limit(n))
    )
    history = [{"role": m.role, "content": m.content} for m in reversed(recent)]
    db.add(Message(conversation_id=convo.id, role="user", content=body.question))
    convo.updated_at = datetime.now(UTC)
    db.commit()
    return convo.id, history


def _save_answer(conversation_id: int, done: dict[str, Any]) -> int:
    # A fresh session: the request's session may already be closed while streaming.
    with SessionLocal() as db:
        msg = Message(
            conversation_id=conversation_id, role="assistant", content=done["answer"], sources=done["sources"]
        )
        db.add(msg)
        db.commit()
        return msg.id


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event)}\n\n"


@router.post("/chat/stream")
async def chat_stream(
    body: ChatRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> StreamingResponse:
    enforce(chat_limiter, f"chat:{user.id}")
    conversation_id, history = _start_turn(db, user, body)
    user_id = user.id

    async def events() -> AsyncIterator[str]:
        yield _sse({"type": "meta", "conversation_id": conversation_id})
        try:
            async for event in RagPipeline().stream(user_id, body.question, history, body.document_ids):
                if event["type"] == "done":
                    event["message_id"] = _save_answer(conversation_id, event)
                    event["conversation_id"] = conversation_id
                yield _sse(event)
        except Exception:
            logger.exception("Streaming chat failed")
            yield _sse({"type": "error", "message": "Something went wrong while generating the answer."})

    # X-Accel-Buffering stops proxies (nginx/Render) from buffering the stream.
    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@router.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ChatResponse:
    enforce(chat_limiter, f"chat:{user.id}")
    conversation_id, history = _start_turn(db, user, body)
    done = await RagPipeline().answer(user.id, body.question, history=history, document_ids=body.document_ids)
    message_id = _save_answer(conversation_id, done)
    return ChatResponse(
        conversation_id=conversation_id,
        message_id=message_id,
        answer=done["answer"],
        sources=done["sources"],
        found=done["found"],
        cached=done["cached"],
        latency_ms=done["latency_ms"],
    )


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[Conversation]:
    stmt = select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc())
    return list(db.scalars(stmt))


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Conversation:
    return _get_conversation(db, user, conversation_id)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> None:
    db.delete(_get_conversation(db, user, conversation_id))
    db.commit()
