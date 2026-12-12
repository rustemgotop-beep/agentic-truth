from io import BytesIO
import unittest
import tests
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
from rag.pdf import extract_pdf, fragments
from rag import QdrantMathStore
from agents.tester.models import summarize


def sample(encrypted=False):
    writer = PdfWriter()
    writer.add_blank_page(400, 400)
    page = writer.add_blank_page(400, 400)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    body = DecodedStreamObject()
    body.set_data(b"BT /F1 14 Tf 40 310 Td (Lemma. A bounded monotone sequence) Tj 0 -18 Td (converges.) Tj ET")
    page.replace_contents(body)
    if encrypted:
        writer.encrypt("sample")
    data = BytesIO()
    writer.write(data)
    return data.getvalue()


class TestPDF(unittest.TestCase):
    def test_extract_and_deduplicate(self):
        data = sample()
        parsed = extract_pdf(data, "notes.pdf")
        self.assertEqual(parsed["empty_pages"], [1])
        part, = parsed["items"]
        self.assertIn("monotone sequence", part["content"])
        self.assertEqual(part["source"], "notes · с. 2")
        db = QdrantMathStore(":memory:")
        try:
            self.assertEqual(db.add_many([part, part]), 1)
            self.assertEqual(db.add_many(extract_pdf(data, "copy.pdf", 2, 2)["items"]), 0)
            self.assertEqual(db.search("bounded monotone sequence")[0]["id"], part["id"])
        finally:
            db.close()

    def test_bad_inputs(self):
        for args in [(b"", "file"), (sample(True), "file"), (sample(), "file", 3, 5)]:
            with self.assertRaises(ValueError):
                extract_pdf(*args)

    def test_chunk_boundaries(self):
        text = ("Лемма. " + "x" * 75 + "\n") * 30
        chunks = list(fragments(text))
        self.assertLessEqual(max(map(len, chunks)), 900)
        self.assertEqual(sum(p.count("x") for p in chunks), 75*30)

    def test_model_errors_excluded_from_latency(self):
        rows = [dict(error="timeout", seconds=90), dict(error=None, verdict="REJECT", expected="ACCEPT",
                                                      seconds=1, tokens=50)]
        self.assertEqual(summarize(rows), dict(total=2, errors=1, correct=0, median_seconds=1, tokens=50))
