import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import DEVELOPMENT_JWT_SECRET, Settings


def test_env_example_starts_without_hosted_services(monkeypatch):
    names = ("LLM_PROVIDER", "EMBEDDING_PROVIDER", "JWT_SECRET", "ENVIRONMENT", "ANTHROPIC_API_KEY")
    for name in names:
        if name in os.environ:
            monkeypatch.delenv(name)
    settings = Settings(_env_file=Path(__file__).resolve().parents[2] / ".env.example")
    assert settings.llm_provider == "extractive"
    assert settings.embedding_provider == "hash"
    assert settings.jwt_secret == DEVELOPMENT_JWT_SECRET


@pytest.mark.parametrize("secret", [DEVELOPMENT_JWT_SECRET, "a" * 24, " " * 40])
def test_production_rejects_missing_or_short_secret(secret):
    with pytest.raises(ValidationError, match="Production requires a unique JWT_SECRET"):
        Settings(_env_file=None, environment="production", jwt_secret=secret)


def test_production_accepts_a_long_unique_secret():
    settings = Settings(_env_file=None, environment="production", jwt_secret="local-test-only-long-secret-value-123")
    assert settings.environment == "production"
