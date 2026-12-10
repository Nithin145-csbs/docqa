"""Pydantic request/response models (the API contract).

Keeping them in one file makes it easy to see every shape the API returns.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

# ----------------------------- Auth -----------------------------------------


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str


# ----------------------------- Documents ------------------------------------


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    filename: str
    file_type: str
    size_bytes: int
    num_pages: int
    num_chunks: int
    created_at: datetime


# ----------------------------- Retrieval / chat -----------------------------


class Source(BaseModel):
    """One citation shown to the user."""

    index: int  # the [n] number used in the answer text
    document_id: int
    filename: str
    page: int | None  # real page for PDFs; None for TXT/DOCX (no fixed pages)
    chunk_index: int
    text: str  # the exact source passage
    score: float


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: int | None = None
    document_ids: list[int] | None = None  # optionally restrict to some documents


class ChatResponse(BaseModel):
    conversation_id: int
    message_id: int
    answer: str
    sources: list[Source]
    found: bool  # False => the "I don't know" fallback was used
    cached: bool
    latency_ms: float


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    role: str
    content: str
    sources: list[Source] | None = None
    created_at: datetime


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]
