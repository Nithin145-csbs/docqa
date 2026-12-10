"""Application settings.

All configuration comes from environment variables (or a local `.env` file).
Nothing secret is hard-coded: see `.env.example` at the repo root.

Example:
    >>> from app.core.config import get_settings
    >>> get_settings().chunk_size
    800
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEVELOPMENT_JWT_SECRET = "change-me-in-production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- General ---------------------------------------------------------
    app_name: str = "DocQA - Document Q&A Assistant"
    environment: Literal["development", "test", "production"] = "development"
    cors_origins: str = "http://localhost:5173"  # comma-separated list

    # --- Storage ---------------------------------------------------------
    database_url: str = "sqlite:///./data/docqa.db"
    chroma_path: str = "./data/chroma"  # empty string => in-memory (used by tests)
    chroma_collection: str = "doc_chunks"

    # --- Auth ------------------------------------------------------------
    jwt_secret: str = Field(default=DEVELOPMENT_JWT_SECRET, min_length=16)
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24

    # --- Uploads ---------------------------------------------------------
    max_upload_mb: int = 10
    max_documents_per_user: int = 50

    # --- Chunking --------------------------------------------------------
    chunk_size: int = 800  # characters
    chunk_overlap: int = 150  # characters

    # --- Embeddings ------------------------------------------------------
    # "onnx"  -> all-MiniLM-L6-v2 running locally via onnxruntime (no API key, default)
    # "voyage" -> Voyage AI API (Anthropic's recommended embedding partner)
    # "hash"  -> deterministic hashing embedder; fast, offline, used in tests/CI
    embedding_provider: Literal["onnx", "voyage", "hash"] = "onnx"
    voyage_api_key: str = ""
    voyage_model: str = "voyage-3-lite"

    # --- Retrieval -------------------------------------------------------
    top_k: int = 4
    fetch_k: int = 12  # candidates fetched before reranking
    rerank: bool = True
    rerank_alpha: float = 0.7  # weight of vector score vs keyword score
    min_similarity: float = 0.2  # below this, we say "not found" without calling the LLM

    # --- LLM -------------------------------------------------------------
    # "anthropic"  -> Claude via the Anthropic API (production)
    # "extractive" -> offline, no-API-key mode that quotes the best sentence (tests/demo)
    llm_provider: Literal["anthropic", "extractive"] = "anthropic"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-5-5"
    anthropic_rewrite_model: str = "claude-haiku-5-5"
    max_answer_tokens: int = 700
    history_turns: int = 4  # previous messages sent for follow-up context

    # --- Caching ---------------------------------------------------------
    cache_enabled: bool = True
    cache_ttl_seconds: int = 3600
    cache_max_items: int = 1000

    # --- Rate limiting ---------------------------------------------------
    rate_limit_enabled: bool = True
    rate_limit_chat_per_minute: int = 20
    rate_limit_upload_per_minute: int = 10
    rate_limit_auth_per_minute: int = 10

    @model_validator(mode="after")
    def validate_production_secret(self) -> "Settings":
        if self.environment == "production" and (
            self.jwt_secret == DEVELOPMENT_JWT_SECRET or len(self.jwt_secret.strip()) < 32
        ):
            raise ValueError("Production requires a unique JWT_SECRET of at least 32 characters.")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
