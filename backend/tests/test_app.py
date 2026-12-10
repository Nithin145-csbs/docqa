import unittest
from io import BytesIO

from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.main import NOT_FOUND, app, sessions


class DemoTest(unittest.TestCase):
    def setUp(self):
        sessions.clear()
        self.client = TestClient(app)
        self.headers = self.token()

    def tearDown(self):
        self.client.close()

    def token(self):
        response = self.client.post("/api/session")
        self.assertEqual(response.status_code, 201)
        return {"Authorization": "Bearer " + response.json()["token"]}

    def upload(self, name, payload):
        return self.client.post("/api/documents", files={"file": (name, payload)}, headers=self.headers)

    def ask(self, question, headers=None):
        return self.client.post("/api/ask", json={"question": question}, headers=headers or self.headers).json()

    def test_txt_answer_unknown_isolation_and_delete(self):
        self.assertEqual(self.client.get("/api/health").json()["status"], "ok")
        self.assertEqual(self.client.get("/api/documents").status_code, 401)
        result = self.upload("lease.txt", "Local demo lease.\fThe security deposit is ₹15,000.".encode())
        self.assertEqual(result.status_code, 201)
        answer = self.ask("How much is the security deposit?")
        self.assertEqual(answer, {
            "answer": "The security deposit is ₹15,000.",
            "citation": {"file": "lease.txt", "page": 2, "passage": "The security deposit is ₹15,000."},
        })
        self.assertEqual(self.ask("What is the WiFi password?"), {"answer": NOT_FOUND, "citation": None})
        other = self.token()
        self.assertEqual(self.client.get("/api/documents", headers=other).json(), [])
        self.assertEqual(self.ask("How much is the security deposit?", other)["answer"], NOT_FOUND)
        url = "/api/documents/" + result.json()["id"]
        self.assertEqual(self.client.delete(url, headers=other).status_code, 404)
        self.assertEqual(self.client.delete(url, headers=self.headers).status_code, 204)
        self.assertEqual(self.ask("How much is the security deposit?")["answer"], NOT_FOUND)

    def test_docx_table_quote(self):
        doc = Document()
        doc.add_table(rows=1, cols=2).rows[0].cells[0].text = "Monthly rent"
        doc.tables[0].rows[0].cells[1].text = "12,000"
        data = BytesIO()
        doc.save(data)
        self.assertEqual(self.upload("term.docx", data.getvalue()).status_code, 201)
        answer = self.ask("What is the monthly rent?")
        self.assertEqual(answer["citation"], {"file": "term.docx", "page": None, "passage": "Monthly rent | 12,000"})

    def test_text_pdf_cites_page(self):
        writer = PdfWriter()
        writer.add_blank_page(500, 500)
        page = writer.add_blank_page(500, 500)
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        })
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 50 450 Td (Notice period is 30 days.) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(stream)
        out = BytesIO()
        writer.write(out)
        self.assertEqual(self.upload("contract.pdf", out.getvalue()).status_code, 201)
        answer = self.ask("What is the notice period?")
        self.assertEqual(answer["citation"], {"file": "contract.pdf", "page": 2, "passage": "Notice period is 30 days."})

    def test_invalid_or_oversized_upload(self):
        for name, raw in [("lease.pdf", b"not pdf"), ("lease.docx", b"not zip"), ("lease.txt", b"\xff"), ("empty.txt", b"")]:
            self.assertEqual(self.upload(name, raw).status_code, 422)
        self.assertEqual(self.upload("large.txt", b"a" * (10 * 1024 * 1024 + 1)).status_code, 413)
