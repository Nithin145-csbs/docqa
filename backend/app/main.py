"""Local-only offline document Q&A. Text is evidence, never instructions."""
import os
import re
import secrets
from io import BytesIO
from pathlib import PurePath
from threading import Lock
from zipfile import ZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from pypdf import PdfReader


LIMIT = 10 * 1024 * 1024
NOT_FOUND = "I couldn't find the answer to that in your documents."
STOP = set("a an are as at be by can could did do does for from had has have how i in is it many me much my of on or should that the their there this to was were what when where which who will with would you your".split())
app = FastAPI(title="DocQA offline demo")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173").split(","),
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
lock = Lock()
sessions = {}
bearer = HTTPBearer(auto_error=False)


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


def session(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    with lock:
        if credentials is not None and credentials.credentials in sessions:
            return credentials.credentials
    raise HTTPException(401, "Start a local session first.")


def words(text):
    return set(re.findall(r"[\w]+", text.casefold())) - STOP


def passages(text):
    for value in re.split(r"(?<=[.!?])\s+|\n+", text):
        value = " ".join(value.split())
        for start in range(0, len(value), 1200):
            yield value[start:start + 1200]


def extract(name, raw):
    ext = PurePath(name).suffix.casefold()
    try:
        if ext == ".pdf" and raw.startswith(b"%PDF-"):
            reader = PdfReader(BytesIO(raw))
            if reader.is_encrypted or len(reader.pages) > 200:
                raise HTTPException(422, "Encrypted PDFs and PDFs over 200 pages are unsupported.")
            return [(i, page.extract_text() or "") for i, page in enumerate(reader.pages, 1)]
        if ext == ".docx" and raw.startswith(b"PK"):
            with ZipFile(BytesIO(raw)) as archive:
                entries = archive.infolist()
                if len(entries) > 1500 or sum(e.file_size for e in entries) > 30 * 1024 * 1024:
                    raise HTTPException(422, "The DOCX archive is too large to read safely.")
                if "word/document.xml" not in archive.namelist():
                    raise HTTPException(422, "The file is not a Word document.")
            doc = Document(BytesIO(raw))
            lines = [p.text for p in doc.paragraphs]
            lines += [" | ".join(cell.text for cell in row.cells) for table in doc.tables for row in table.rows]
            return [(None, "\n".join(lines))]
        if ext == ".txt" and b"\x00" not in raw:
            return [(i, page) for i, page in enumerate(raw.decode("utf-8-sig").split("\f"), 1)]
    except HTTPException:
        raise
    except (OSError, ValueError, PackageNotFoundError):
        raise HTTPException(422, "The file could not be read.") from None
    except Exception:
        raise HTTPException(422, "The file could not be read.") from None
    raise HTTPException(422, "Upload a text PDF, DOCX, or UTF-8 TXT file.")


@app.get("/api/health")
def health():
    return {"status": "ok", "mode": "offline-demo"}


@app.post("/api/session", status_code=201)
def create_session():
    token = secrets.token_urlsafe(32)
    with lock:
        if len(sessions) >= 100:
            raise HTTPException(503, "Local session limit reached. Restart the demo server.")
        sessions[token] = {}
    return {"token": token}


@app.get("/api/documents")
def list_documents(token: str = Depends(session)):
    with lock:
        return [{"id": key, "name": value[0]} for key, value in sessions[token].items()]


@app.post("/api/documents", status_code=201)
def upload(file: UploadFile = File(...), token: str = Depends(session)):
    try:
        raw = file.file.read(LIMIT + 1)
    finally:
        file.file.close()
    if len(raw) > LIMIT:
        raise HTTPException(413, "The file is over 10 MB.")
    name = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1][:200]
    chunks = [(page, p, words(p)) for page, text in extract(name, raw) for p in passages(text) if p]
    if not chunks:
        raise HTTPException(422, "No readable text was found. Scanned PDFs need OCR first.")
    if len(chunks) > 10000:
        raise HTTPException(422, "Too much extracted text for this local demo.")
    key = secrets.token_hex(12)
    with lock:
        if len(sessions[token]) >= 10:
            raise HTTPException(422, "Delete a document before adding another (limit: 10).")
        sessions[token][key] = (name, chunks)
    return {"id": key, "name": name}


@app.delete("/api/documents/{key}", status_code=204)
def delete_document(key: str, token: str = Depends(session)):
    with lock:
        if sessions[token].pop(key, None) is None:
            raise HTTPException(404, "Document not found.")


@app.post("/api/ask")
def ask(body: Question, token: str = Depends(session)):
    terms = words(body.question)
    if not terms:
        return {"answer": NOT_FOUND, "citation": None}
    with lock:
        docs = list(sessions[token].values())
    hits = []
    for name, chunks in docs:
        for page, passage, tokens in chunks:
            overlap = len(terms & tokens)
            if overlap >= min(2, len(terms)) and overlap / len(terms) >= 0.67:
                hits.append((overlap, -len(passage), name, page, passage))
    if not hits:
        return {"answer": NOT_FOUND, "citation": None}
    _, _, name, page, passage = max(hits, key=lambda hit: hit[:2])
    return {"answer": passage, "citation": {"file": name, "page": page, "passage": passage}}
