"""Read one PDF and hand back the fields plus the reasons to distrust them."""
from __future__ import annotations

from pathlib import Path

import pdfplumber

from .rules import Invoice, extract_fields

MIN_TEXT_CHARS = 40     # below this the page is a picture, not text


def pdf_text(path: str | Path) -> tuple[str, int, int]:
    with pdfplumber.open(str(path)) as pdf:
        pages = [(page.extract_text() or "") for page in pdf.pages]
    text = "\n".join(pages)
    return text, len(pages), len(text.strip())


def read_invoice(path: str | Path) -> Invoice:
    path = Path(path)
    text, pages, chars = pdf_text(path)
    invoice = extract_fields(text, source=path.name)
    invoice.pages = pages
    invoice.text_chars = chars
    if chars < MIN_TEXT_CHARS:
        invoice.flags.append("no_text_layer_needs_ocr")
    return invoice
