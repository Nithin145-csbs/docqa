"""End-to-end API test: register -> upload -> ask -> follow-up -> history -> delete."""

import json

from fastapi.testclient import TestClient

from tests.conftest import LEASE_TEXT


def upload(client: TestClient, headers: dict, name: str = "lease.txt", data: bytes = LEASE_TEXT.encode()):
    return client.post("/api/documents", headers=headers, files={"file": (name, data, "text/plain")})


def test_full_user_journey(client: TestClient):
    # Register + login
    r = client.post("/api/auth/register", json={"email": "Priya@Example.com", "password": "supersecret1"})
    assert r.status_code == 201
    r = client.post("/api/auth/login", json={"email": "priya@example.com", "password": "supersecret1"})
    assert r.status_code == 200
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=headers).json()["email"] == "priya@example.com"

    # Upload
    r = upload(client, headers)
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["filename"] == "lease.txt" and doc["num_chunks"] >= 1
    assert len(client.get("/api/documents", headers=headers).json()) == 1

    # Ask (non-streaming)
    r = client.post("/api/chat", headers=headers, json={"question": "What is the monthly rent?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["found"] is True
    assert "25,000" in body["answer"]
    assert body["sources"][0]["filename"] == "lease.txt"
    assert "25,000" in body["sources"][0]["text"]
    convo_id = body["conversation_id"]

    # Follow-up (streaming) in the same conversation
    with client.stream(
        "POST",
        "/api/chat/stream",
        headers=headers,
        json={"question": "What is the security deposit amount?", "conversation_id": convo_id},
    ) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        events = [json.loads(line[6:]) for line in resp.iter_lines() if line.startswith("data: ")]
    types = [e["type"] for e in events]
    assert types[0] == "meta" and "sources" in types and "token" in types and types[-1] == "done"
    assert "1,00,000" in events[-1]["answer"]

    # Unanswerable question -> fallback, no sources
    r = client.post(
        "/api/chat", headers=headers, json={"question": "What is the wifi password?", "conversation_id": convo_id}
    )
    assert r.json()["found"] is False and r.json()["sources"] == []

    # History is stored
    detail = client.get(f"/api/conversations/{convo_id}", headers=headers).json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"] * 3
    assert detail["messages"][1]["sources"][0]["filename"] == "lease.txt"

    # Delete the document -> answers disappear
    assert client.delete(f"/api/documents/{doc['id']}", headers=headers).status_code == 204
    r = client.post("/api/chat", headers=headers, json={"question": "What is the monthly rent?"})
    assert r.json()["found"] is False


def test_requires_auth(client: TestClient):
    r = client.get("/api/documents")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"


def test_users_cannot_see_each_others_documents(client: TestClient, auth_headers):
    doc_id = upload(client, auth_headers).json()["id"]
    r = client.post("/api/auth/register", json={"email": "other@example.com", "password": "supersecret2"})
    other = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/documents", headers=other).json() == []
    assert client.delete(f"/api/documents/{doc_id}", headers=other).status_code == 404
    r = client.post("/api/chat", headers=other, json={"question": "What is the monthly rent?"})
    assert r.json()["found"] is False


def test_rejects_bad_uploads(client: TestClient, auth_headers):
    r = upload(client, auth_headers, name="malware.exe", data=b"MZ")
    assert r.status_code == 422 and r.json()["error"]["code"] == "unsupported_file_type"
    r = upload(client, auth_headers, name="fake.pdf", data=b"not a pdf")
    assert r.json()["error"]["code"] == "file_content_mismatch"


def test_duplicate_email_and_bad_password(client: TestClient, auth_headers):
    r = client.post("/api/auth/register", json={"email": "priya@example.com", "password": "supersecret1"})
    assert r.status_code == 409
    r = client.post("/api/auth/login", json={"email": "priya@example.com", "password": "wrong-password"})
    assert r.status_code == 401
    r = client.post("/api/auth/register", json={"email": "not-an-email", "password": "supersecret1"})
    assert r.status_code == 422


def test_upload_rate_limit(client: TestClient, auth_headers):
    codes = [upload(client, auth_headers, name=f"l{i}.txt").status_code for i in range(11)]
    assert codes[:10] == [201] * 10
    assert codes[10] == 429
