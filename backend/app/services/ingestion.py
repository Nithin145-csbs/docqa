"""Upload pipeline: validate -> extract -> chunk -> embed -> store.

lease.pdf (bytes)
  │ validate_upload   type, size, magic bytes
  │ extract_text      [PageText(page=1, ...), PageText(page=2, ...)]
  │ chunk_pages       [Chunk(page=1, idx=0), Chunk(page=1, idx=1), ...]
  │ embedder.embed    "[file name] chunk text" -> [[0.01, -0.3, ...], ...]   (in batches)
  ▼ vector_store.add  + a row in the `documents` table
"""

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ValidationFailed
from app.db.models import Document
from app.services.cache import bump_user_doc_version
from app.services.chunking import chunk_pages, with_header
from app.services.embeddings import get_embedder
from app.services.extraction import extract_text, validate_upload
from app.services.vector_store import get_vector_store

logger = logging.getLogger("docqa")
EMBED_BATCH = 64


def ingest_document(db: Session, user_id: int, filename: str, data: bytes) -> Document:
    s = get_settings()
    filename = filename.replace("\\", "/").split("/")[-1][:255] or "upload"  # strip any path parts
    ext = validate_upload(filename, data, s.max_upload_bytes)

    count = db.scalar(select(func.count()).select_from(Document).where(Document.user_id == user_id)) or 0
    if count >= s.max_documents_per_user:
        raise ValidationFailed(
            f"You can store at most {s.max_documents_per_user} documents.", code="too_many_documents"
        )

    pages = extract_text(filename, data)
    chunks = chunk_pages(pages, s.chunk_size, s.chunk_overlap)

    embedder = get_embedder()
    embeddings: list[list[float]] = []
    for i in range(0, len(chunks), EMBED_BATCH):
        embeddings.extend(embedder.embed([with_header(filename, c.text) for c in chunks[i : i + EMBED_BATCH]]))

    doc = Document(
        user_id=user_id,
        filename=filename,
        file_type=ext.lstrip("."),
        size_bytes=len(data),
        num_pages=len(pages),
        num_chunks=len(chunks),
    )
    db.add(doc)
    db.flush()  # assigns doc.id without committing yet

    try:
        get_vector_store().add_chunks(
            user_id=user_id, document_id=doc.id, filename=filename, chunks=chunks, embeddings=embeddings
        )
    except Exception:
        db.rollback()  # keep SQL and Chroma consistent
        raise
    db.commit()
    bump_user_doc_version(user_id)
    logger.info("Ingested %s for user %s: %d pages, %d chunks", filename, user_id, len(pages), len(chunks))
    return doc


def delete_document(db: Session, doc: Document) -> None:
    get_vector_store().delete_document(user_id=doc.user_id, document_id=doc.id)
    db.delete(doc)
    db.commit()
    bump_user_doc_version(doc.user_id)
