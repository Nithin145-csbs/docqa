"""Test setup: everything runs in memory and offline.

Environment variables are set BEFORE the app is imported, so settings pick
them up: in-memory SQLite, in-memory Chroma, hashing embedder, extractive LLM.
"""

import os

os.environ.update(
    {
        "ENVIRONMENT": "test",
        "DATABASE_URL": "sqlite://",
        "CHROMA_PATH": "",
        "EMBEDDING_PROVIDER": "hash",
        "LLM_PROVIDER": "extractive",
        "MIN_SIMILARITY": "0.05",
        "JWT_SECRET": "test-secret-key-0123456789-abcdefghij",
        "RATE_LIMIT_CHAT_PER_MINUTE": "1000",
    }
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core import rate_limit  # noqa: E402
from app.db.session import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import rag, retrieval  # noqa: E402
from app.services.vector_store import get_vector_store  # noqa: E402


@pytest.fixture(autouse=True)
def clean_state():
    """Every test starts with empty databases, caches and rate limits."""
    from app.db import models  # noqa: F401

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    get_vector_store().reset()
    rag.answer_cache.clear()
    retrieval.clear_embedding_cache()
    for limiter in (rate_limit.chat_limiter, rate_limit.upload_limiter, rate_limit.auth_limiter):
        limiter.reset()
    yield


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


LEASE_TEXT = """RESIDENTIAL RENTAL AGREEMENT

1. Parties. This agreement is between Mr. Arjun Mehta (Landlord) and Ms. Priya Sharma (Tenant).

2. Rent. The Tenant shall pay a monthly rent of Rs. 25,000 on or before the 5th day of every month.

3. Security Deposit. The Tenant has paid a refundable security deposit of Rs. 1,00,000.
The deposit will be refunded within 30 days of the Tenant vacating the premises.

4. Pets. Pets are not allowed in the premises without written consent of the Landlord.

5. Notice Period. Either party may terminate this agreement by giving two months written notice.
"""


@pytest.fixture
def auth_headers(client: TestClient) -> dict[str, str]:
    r = client.post("/api/auth/register", json={"email": "priya@example.com", "password": "supersecret1"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
