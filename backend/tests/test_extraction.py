import io

import pytest
from docx import Document as DocxDocument
from reportlab.pdfgen import canvas

from app.core.errors import ValidationFailed
from app.services.extraction import extract_text, validate_upload

MB = 1024 * 1024


def make_pdf(pages: list[str]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for text in pages:
        c.drawString(72, 750, text)
        c.showPage()
    c.save()
    return buf.getvalue()


def make_docx(paragraphs: list[str]) -> bytes:
    doc = DocxDocument()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_pdf_pages_are_numbered():
    pages = extract_text("lease.pdf", make_pdf(["Rent is Rs. 25,000.", "Deposit is Rs. 50,000."]))
    assert [p.page for p in pages] == [1, 2]
    assert "Deposit" in pages[1].text


def test_docx_extraction():
    pages = extract_text("lease.docx", make_docx(["Clause 1: Rent.", "Clause 2: Deposit."]))
    assert len(pages) == 1 and pages[0].page is None
    assert "Clause 2: Deposit." in pages[0].text


def test_txt_form_feed_becomes_pages():
    pages = extract_text("lease.txt", b"page one\fpage two")
    assert [(p.page, p.text) for p in pages] == [(1, "page one"), (2, "page two")]


@pytest.mark.parametrize(
    "name,data,code",
    [
        ("virus.exe", b"MZ...", "unsupported_file_type"),
        ("notes.pdf", b"this is not a pdf", "file_content_mismatch"),
        ("notes.docx", b"plain text", "file_content_mismatch"),
        ("notes.txt", b"\x00\x01\x02binary", "file_content_mismatch"),
        ("empty.txt", b"", "empty_file"),
    ],
)
def test_validation_rejects_bad_files(name, data, code):
    with pytest.raises(ValidationFailed) as err:
        validate_upload(name, data, max_bytes=MB)
    assert err.value.code == code


def test_validation_rejects_large_files():
    with pytest.raises(ValidationFailed) as err:
        validate_upload("big.txt", b"a" * (MB + 1), max_bytes=MB)
    assert err.value.code == "file_too_large"
    assert err.value.status_code == 413


def test_pdf_without_text_is_rejected():
    with pytest.raises(ValidationFailed) as err:
        extract_text("scan.pdf", make_pdf([""]))
    assert err.value.code == "no_text"


def test_pdf_visual_lines_are_unwrapped():
    from app.services.extraction import _unwrap_pdf_lines

    raw = "RENTAL AGREEMENT\nThe deposit shall be\nrefunded within 15 days.\nPets are not allowed."
    assert _unwrap_pdf_lines(raw) == (
        "RENTAL AGREEMENT\nThe deposit shall be refunded within 15 days.\nPets are not allowed."
    )
