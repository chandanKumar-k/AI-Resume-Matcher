"""Bounded, in-memory text extraction for local use with your own documents."""
from io import BytesIO
from zipfile import ZipFile

from docx import Document
from docx.table import Table
from pypdf import PdfReader

from engine import MAX_TEXT, clean

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES = 15


class DocumentError(ValueError):
    pass


def _pdf(data):
    if b"%PDF-" not in data[:1024]:
        raise DocumentError("This file doesn't look like a PDF. Check its extension.")
    reader = PdfReader(BytesIO(data), strict=False)
    if reader.is_encrypted:
        raise DocumentError("This PDF is password protected. Use an unlocked copy or paste text.")
    if len(reader.pages) > MAX_PAGES:
        raise DocumentError(f"Please use a PDF of {MAX_PAGES} pages or fewer.")
    pages = [p.extract_text() or "" for p in reader.pages]
    warnings = []
    blanks = [str(i) for i, content in enumerate(pages, 1) if not content.strip()]
    if blanks:
        warnings.append("No readable text on PDF pages " + ", ".join(blanks) + ". Check the preview.")
    return "\n".join(pages), warnings


def _docx(data):
    with ZipFile(BytesIO(data)) as archive:
        info = archive.infolist()
        if len(info) > 800 or sum(item.file_size for item in info) > 24 * 1024 * 1024:
            raise DocumentError("This Word file is too complex. Paste its text instead.")
        if "word/document.xml" not in archive.namelist():
            raise DocumentError("Choose a valid .docx file.")
    doc = Document(BytesIO(data))
    blocks = []
    for block in doc.iter_inner_content():
        if isinstance(block, Table):
            for row in block.rows:
                blocks.extend(cell.text for cell in row.cells)
        else:
            blocks.append(block.text)
    return "\n".join(blocks), []


def extract(data: bytes, kind: str) -> dict:
    if len(data) > MAX_BYTES:
        raise DocumentError("The file exceeds 5 MB. Try a smaller copy or paste text.")
    if not data:
        raise DocumentError("The selected file is empty.")
    try:
        if kind == "pdf":
            text, warnings = _pdf(data)
        elif kind == "docx":
            text, warnings = _docx(data)
        elif kind == "txt":
            text, warnings = data.decode("utf-8-sig"), []
            if "\0" in text:
                raise DocumentError("This file isn't UTF-8 text.")
        else:
            raise DocumentError("Choose a PDF, DOCX or UTF-8 TXT file.")
    except DocumentError:
        raise
    except Exception as exc:
        # Don't send parser internals or partial document data to the client.
        raise DocumentError("Could not read this file. Export a fresh copy or paste its text.") from exc
    text = clean(text)
    if not text:
        raise DocumentError("No readable text. For a scan, copy the text using OCR and paste it here.")
    if len(text) > MAX_TEXT:
        raise DocumentError("This document exceeds 40,000 characters. Paste the relevant parts.")
    return {"text": text, "warnings": warnings}

