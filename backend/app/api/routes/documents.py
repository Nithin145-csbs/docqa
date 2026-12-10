from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.errors import NotFoundError, ValidationFailed
from app.core.rate_limit import enforce, upload_limiter
from app.db.models import Document, User
from app.db.session import get_db
from app.schemas.models import DocumentOut
from app.services.ingestion import delete_document, ingest_document

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.get("", response_model=list[DocumentOut])
def list_documents(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[Document]:
    return list(db.scalars(select(Document).where(Document.user_id == user.id).order_by(Document.created_at.desc())))


@router.post("", response_model=DocumentOut, status_code=201)
async def upload_document(
    file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Document:
    enforce(upload_limiter, f"upload:{user.id}")
    max_bytes = get_settings().max_upload_bytes
    # Read at most max+1 bytes so a huge upload can't fill our memory.
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValidationFailed(
            f"File is too large. Max is {get_settings().max_upload_mb} MB.", code="file_too_large", status_code=413
        )
    # Extraction + embedding are CPU-heavy: run them off the event loop.
    return await run_in_threadpool(ingest_document, db, user.id, file.filename or "upload", data)


def _owned_document(db: Session, user: User, document_id: int) -> Document:
    doc = db.get(Document, document_id)
    if doc is None or doc.user_id != user.id:  # don't reveal other users' document ids
        raise NotFoundError("Document not found.")
    return doc


@router.delete("/{document_id}", status_code=204)
def remove_document(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    delete_document(db, _owned_document(db, user, document_id))
