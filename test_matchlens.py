"""Run with python -m unittest -v. All fixtures are local and fictional."""
import io
import json
import unittest
from zipfile import ZipFile

from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app import app
from documents import DocumentError, MAX_BYTES, extract
from engine import ROOT, analyze


def sample():
    return json.loads((ROOT / "demo.json").read_text(encoding="utf-8"))


def skills(cv, jd):
    return {s["skill"]: s for s in analyze(cv, jd)["skills"]}


class AnalysisTests(unittest.TestCase):
    def test_demo(self):
        d = sample()
        result = analyze(d["resume"], d["job"])
        self.assertEqual(result["score"], 80)
        self.assertEqual(result["totals"]["required"], {"found": 7, "total": 8})
        self.assertEqual(result["totals"]["preferred"], {"found": 2, "total": 4})
        self.assertEqual(result["totals"]["listed"], 2)

    def test_aliases(self):
        result = analyze("JS, Postgres, K8s, Amazon Web Services", "JavaScript PostgreSQL Kubernetes AWS")
        self.assertEqual(result["score"], 100)
        self.assertEqual(len(result["skills"]), 4)

    def test_c_family(self):
        rows = skills("C++17 and C#", "C, C++ and C#")
        self.assertEqual(rows["C"]["status"], "missing")
        self.assertEqual(rows["C++"]["term"], "C++17")
        self.assertEqual(rows["C#"]["term"], "C#")

    def test_no_substring_hits(self):
        rows = skills("JavaScript, NoSQL, GitHub, React Native", "Java, SQL, Git, React")
        self.assertTrue(all(s["status"] == "missing" for s in rows.values()))

    def test_qualification_changes_inside_line(self):
        for jd in ["Python required, Docker preferred", "Docker is optional, Python is required."]:
            result = analyze("Python", jd)
            self.assertEqual(result["score"], 67)
            self.assertEqual(result["possible"], 3)

    def test_sections_and_repetition(self):
        rows = skills("SQL", "Required:\nSQL\nPreferred:\nSQL\nRequired:\nDocker")
        self.assertEqual([x["priority"] for x in rows.values()], ["required", "required"])

    def test_preferred_heading(self):
        rows = skills("SQL", "Minimum qualifications:\nPython\nNice-to-have:\nSQL\nAWS")
        self.assertEqual([x["priority"] for x in rows.values()], ["required", "preferred", "preferred"])

    def test_alternatives(self):
        for jd in ["Python, Java, or Go", "Python, Java or Go", "Python or Go"]:
            result = analyze("Go", jd)
            self.assertEqual((result["possible"], result["score"]), (2, 100))

    def test_negation(self):
        self.assertEqual(analyze("No experience with Docker.", "Docker")["score"], 0)
        self.assertEqual(analyze("Python", "Docker not required. Python required.")["possible"], 2)

    def test_prefer_specific_action(self):
        rows = skills("Skills: Postgres\nOptimized PostgreSQL queries for the billing team.", "Postgres")
        self.assertEqual(rows["PostgreSQL"]["status"], "supported")
        self.assertIn("billing", rows["PostgreSQL"]["evidence"])

    def test_missing_evidence(self):
        result = analyze("Wrote a billing tool.", "Build a billing tool with Rust.")
        self.assertFalse(result["requirements"][0]["evidence"])

    def test_no_identified_skills(self):
        result = analyze("Mentored three interns.", "Mentor junior colleagues.")
        self.assertIsNone(result["score"])
        self.assertEqual(len(result["requirements"]), 1)

    def test_custom_skill_literal_and_deduplication(self):
        result = analyze("Skills: A+B, Qdrant, PostgreSQL", "Postgres", ["A+B", "Qdrant", "qdrant", "Postgres"])
        self.assertEqual(result["score"], 100)
        self.assertEqual(len(result["skills"]), 1)
        self.assertEqual(len(result["tracking"]), 3)
        self.assertEqual(result["possible"], 2)

    def test_revision(self):
        a = analyze("Docker", "Docker, Python")
        b = analyze("Deployed Python apps with Docker.", "Docker, Python")
        self.assertEqual(b["score"] - a["score"], 50)
        self.assertEqual(b["totals"]["supported"], 2)

    def test_limits(self):
        for cv in ["", " \n", "x" * 40001]:
            with self.assertRaises(ValueError):
                analyze(cv, "Python")


def make_pdf(text=False, encrypted=False):
    pdf = PdfWriter()
    page = pdf.add_blank_page(width=300, height=300)
    if text:
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 30 210 Td (I built Python services.) Tj ET")
        page[NameObject("/Contents")] = stream
    if encrypted:
        pdf.encrypt("example")
    buf = io.BytesIO()
    pdf.write(buf)
    return buf.getvalue()


class DocumentTests(unittest.TestCase):
    def test_pdf_text(self):
        self.assertIn("Python", extract(make_pdf(True), "pdf")["text"])

    def test_blank_or_locked(self):
        for data, reason in [(make_pdf(), "OCR"), (make_pdf(True, True), "password protected")]:
            with self.assertRaisesRegex(DocumentError, reason):
                extract(data, "pdf")

    def test_docx_table(self):
        d = Document()
        d.add_paragraph("Projects")
        d.add_table(1, 1).cell(0, 0).text = "Used C++"
        buf = io.BytesIO()
        d.save(buf)
        self.assertEqual(extract(buf.getvalue(), "docx")["text"], "Projects\nUsed C++")

    def test_invalid_files(self):
        with io.BytesIO() as data:
            with ZipFile(data, "w") as archive:
                archive.writestr("other", "data")
            with self.assertRaises(DocumentError):
                extract(data.getvalue(), "docx")
        for data, ext in [(b"no", "pdf"), (b"bad", "docx"), (b"\xff", "txt"),
                          (b"x" * (MAX_BYTES+1), "txt"), (b"", "txt")]:
            with self.assertRaises(DocumentError):
                extract(data, ext)


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_assets(self):
        for path in ["/", "/assets/app.js", "/assets/styles.css", "/assets/demo.json", "/assets/mark.svg"]:
            r = self.client.get(path)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.headers["cache-control"], "no-store")
        self.assertEqual(self.client.get("/assets/engine.py").status_code, 404)

    def test_analyze(self):
        r = self.client.post("/api/analyze", json=sample())
        self.assertEqual(r.json()["score"], 80)
        self.assertEqual(self.client.post("/api/analyze", json={}).status_code, 422)

    def test_file(self):
        r = self.client.post("/api/extract/txt", content=b"Python",
                             headers={"Content-Type": "application/octet-stream"})
        self.assertEqual(r.json()["text"], "Python")

    def test_origin(self):
        r = self.client.post("/api/analyze", headers={"Origin":"https://example.com"}, json=sample())
        self.assertEqual(r.status_code, 403)
        r = self.client.post("/api/analyze", headers={"Host":"example.org"}, json=sample())
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()

