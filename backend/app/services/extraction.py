"""File validation and text extraction for PDF, TXT and DOCX.

Output is a list of `PageText`, so chunks can remember which page they came
from. Example for a 2-page PDF:

    [PageText(page=1, text="RENTAL AGREEMENT ..."), PageText(page=2, text="7. Notice ...")]

DOCX and TXT have no fixed pages (page layout depends on the viewer), so
their page is None and citations fall back to the chunk number + passage.
"""

import io
import re
from dataclasses import dataclass
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.errors import ValidationFailed

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".docx"}

# "Magic bytes": the first bytes of a real file of that type. Checking them
# stops someone renaming virus.exe to notes.pdf.
_MAGIC = {".pdf": b"%PDF-", ".docx": b"PK\x03\x04"}


@dataclass(frozen=True)
class PageText:
    page: int | None
    text: str


def validate_upload(filename: str, data: bytes, max_bytes: int) -> str:
    """Return the normalized extension or raise ValidationFailed."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationFailed(
            f"Unsupported file type '{ext or 'none'}'. Allowed: PDF, TXT, DOCX.", code="unsupported_file_type"
        )
    if len(data) == 0:
        raise ValidationFailed("The file is empty.", code="empty_file")
    if len(data) > max_bytes:
        raise ValidationFailed(
            f"File is too large ({len(data) / 1_048_576:.1f} MB). Max is {max_bytes // 1_048_576} MB.",
            code="file_too_large",
            status_code=413,
        )
    magic = _MAGIC.get(ext)
    if magic and not data.startswith(magic):
        raise ValidationFailed(f"File content does not look like a real {ext} file.", code="file_content_mismatch")
    if ext == ".txt" and b"\x00" in data[:4096]:
        raise ValidationFailed("This .txt file appears to be binary.", code="file_content_mismatch")
    return ext


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)  # collapse runs of spaces
    text = re.sub(r"\n{3,}", "\n\n", text)  # at most one blank line
    return text.strip()


_LINE_END = re.compile(r"[.:;!?]$")


def _unwrap_pdf_lines(text: str) -> str:
    """PDFs store visual lines, so a sentence comes out as
        "The deposit shall be\nrefunded within 15 days"
    Join a line to the next one unless it ends a sentence or is an ALL-CAPS heading."""
    out: list[str] = []
    for line in text.split("\n"):
        line = line.strip()
        if out and out[-1] and not _LINE_END.search(out[-1]) and not out[-1].isupper() and line:
            out[-1] = f"{out[-1]} {line}"
        else:
            out.append(line)
    return "\n".join(out)


def _extract_pdf(data: bytes) -> list[PageText]:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ValidationFailed("Password-protected PDFs are not supported.", code="encrypted_pdf")
        return [
            PageText(page=i + 1, text=_unwrap_pdf_lines(_clean(p.extract_text() or "")))
            for i, p in enumerate(reader.pages)
        ]
    except PdfReadError as exc:
        raise ValidationFailed("Could not read this PDF. Is it corrupted?", code="unreadable_file") from exc


def _extract_docx(data: bytes) -> list[PageText]:
    try:
        doc = DocxDocument(io.BytesIO(data))
    except Exception as exc:  # python-docx raises several different error types
        raise ValidationFailed("Could not read this DOCX file.", code="unreadable_file") from exc
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:  # tables often hold the important numbers in contracts
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return [PageText(page=None, text=_clean("\n".join(parts)))]


def _extract_txt(data: bytes) -> list[PageText]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    # Some exported .txt files keep page breaks as form-feed characters.
    if "\f" in text:
        return [PageText(page=i + 1, text=_clean(t)) for i, t in enumerate(text.split("\f"))]
    return [PageText(page=None, text=_clean(text))]


def extract_text(filename: str, data: bytes) -> list[PageText]:
    ext = Path(filename).suffix.lower()
    pages = {".pdf": _extract_pdf, ".docx": _extract_docx, ".txt": _extract_txt}[ext](data)
    pages = [p for p in pages if p.text]
    if not pages:
        raise ValidationFailed(
            "No text could be extracted. Scanned PDFs (images) need OCR, which is not supported yet.",
            code="no_text",
        )
    return pages
