"""Field rules for invoices written in English or Arabic.

Everything here is pure text -> value. No PDF library, no file system, so it is cheap to test
against the layouts clients actually send.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "ج.م": "EGP", "ر.س": "SAR",
                    "د.إ": "AED", "EGP": "EGP", "USD": "USD", "EUR": "EUR",
                    "SAR": "SAR", "AED": "AED", "GBP": "GBP"}
MONTHS = {name: index for index, name in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}

LABELS = {
    "invoice_no": [
        r"(?:invoice|inv|bill)\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9\-/_]{1,24})",
        r"رقم\s*الفاتورة\s*[:\-]?\s*([A-Za-z0-9\u0660-\u0669][A-Za-z0-9\-/_]{1,24})",
    ],
    "vendor": [
        r"(?:vendor|seller|supplier|from)\s*[:\-]\s*(.+)",
        r"(?:البائع|المورد)\s*[:\-]\s*(.+)",
    ],
    "date": [
        r"(?:invoice\s*date|date)\s*[:\-]?\s*([0-9]{1,4}[./\-][0-9]{1,2}[./\-][0-9]{2,4})",
        r"(?:invoice\s*date|date)\s*[:\-]?\s*([0-9]{1,2}\s+[A-Za-z]{3,9}\s+[0-9]{4})",
        r"التاريخ\s*[:\-]?\s*([0-9]{1,4}[./\-][0-9]{1,2}[./\-][0-9]{2,4})",
    ],
    "total": [
        r"\b(?:grand\s*total|total\s*due|amount\s*due|total)\b\s*[:\-]?\s*"
        r"([\$€£]?\s*[0-9][0-9.,\s]*\s*(?:EGP|USD|EUR|SAR|AED|GBP|ج\.م|ر\.س|د\.إ)?)",
        r"(?:الإجمالي|المجموع|اجمالي)\s*[:\-]?\s*"
        r"([\$€£]?\s*[0-9\u0660-\u0669][0-9.,\u0660-\u0669\s]*)",
    ],
    "tax": [
        r"(?:vat|tax|ضريبة(?:\s*القيمة\s*المضافة)?)\s*(?:\(?[0-9]{1,2}%\)?)?\s*[:\-]?\s*"
        r"([\$€£]?\s*[0-9][0-9.,\s]*)",
    ],
}

SUBSTRING_GUARDS = {
    "total": [r"sub\s*-?\s*total", r"subtotal", r"المجموع\s*الفرعي"],
}


def normalize(text: str) -> str:
    """Arabic-Indic digits to ASCII, tidy whitespace, keep line structure."""
    text = unicodedata.normalize("NFKC", text)   # Arabic presentation forms -> base letters
    text = text.translate(ARABIC_DIGITS)
    text = text.replace("\u066c", ",").replace("\u066b", ".").replace("\u066a", "%")
    text = text.replace("\u00a0", " ")
    return "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines())


def parse_amount(raw: str | None):
    if not raw:
        return None
    cleaned = raw.strip().translate(ARABIC_DIGITS)
    cleaned = cleaned.replace("\u066c", ",").replace("\u066b", ".").replace("\u066a", "%")
    currency = None
    for token, code in CURRENCY_SYMBOLS.items():
        if token in cleaned:
            currency = code
            cleaned = cleaned.replace(token, "")
    cleaned = re.sub(r"[^\d.,\-]", "", cleaned)
    if not cleaned or not re.search(r"\d", cleaned):
        return None
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        cleaned = "".join(parts) if all(len(p) == 3 for p in parts[1:]) else cleaned.replace(",", ".")
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return value, currency


def parse_date(raw: str | None):
    if not raw:
        return None
    text = raw.strip()
    match = re.fullmatch(r"(\d{1,4})[./\-](\d{1,2})[./\-](\d{2,4})", text)
    if match:
        first, second, third = (int(g) for g in match.groups())
        if first > 31:                       # yyyy-mm-dd
            year, month, day = first, second, third
        else:                                # dd/mm/yyyy, the convention in Egypt and the Gulf
            day, month, year = first, second, third
            if year < 100:
                year += 2000
        try:
            return date(year, month, day).isoformat(), first <= 12 and second <= 12
        except ValueError:
            return None
    match = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})", text)
    if match:
        day, month_name, year = match.groups()
        month = MONTHS.get(month_name[:3].lower())
        if month:
            try:
                return date(int(year), month, int(day)).isoformat(), False
            except ValueError:
                return None
    return None


@dataclass
class Field:
    value: object = None
    confidence: float = 0.0
    note: str = ""


@dataclass
class Invoice:
    source: str
    invoice_no: Field = field(default_factory=Field)
    vendor: Field = field(default_factory=Field)
    date: Field = field(default_factory=Field)
    total: Field = field(default_factory=Field)
    tax: Field = field(default_factory=Field)
    currency: str | None = None
    pages: int = 0
    text_chars: int = 0
    flags: list[str] = field(default_factory=list)

    def to_row(self) -> dict:
        return {
            "source_file": self.source,
            "vendor": self.vendor.value,
            "invoice_no": self.invoice_no.value,
            "date": self.date.value,
            "total": self.total.value,
            "tax": self.tax.value,
            "currency": self.currency,
            "confidence": round(min(self.total.confidence, self.date.confidence), 2),
            "flags": "; ".join(self.flags),
        }


def _total_candidates(text: str) -> list[str]:
    """Amounts labelled total, with subtotals and per-line totals excluded."""
    found = []
    for pattern in LABELS["total"]:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            label_region = text[max(0, match.start() - 12):match.end()]
            if any(re.search(guard, label_region, re.IGNORECASE)
                   for guard in SUBSTRING_GUARDS["total"]):
                continue
            found.append(match.group(1).strip())
    return found


def _matches(patterns: list[str], text: str) -> list[str]:
    found = []
    for pattern in patterns:
        found.extend(m.group(1).strip() for m in re.finditer(pattern, text, re.IGNORECASE))
    return found


NUMBER_RUN = re.compile(r"[0-9][0-9.,:/\-]*")


def _unvisualise_line(line: str) -> str:
    """Undo visual-order extraction: reverse the line, then put each number back the right way."""
    return NUMBER_RUN.sub(lambda m: m.group(0)[::-1], line[::-1])


def reverse_lines(text: str) -> str:
    """Many Arabic PDFs extract letters in visual order. Reversing a line restores it."""
    return "\n".join(_unvisualise_line(line) for line in text.splitlines())


def _score(invoice: Invoice) -> int:
    return sum(1 for field in (invoice.invoice_no, invoice.date, invoice.total)
               if field.value not in (None, ""))


def extract_fields(text: str, source: str = "") -> Invoice:
    """Parse the text as extracted, and again with lines reversed if the first read is poor."""
    forward = _parse(text, source)
    if _score(forward) >= 3:
        return forward
    backward = _parse(reverse_lines(text), source)
    if _score(backward) > _score(forward):
        backward.flags.append("arabic_text_reversed_in_pdf")
        return backward
    return forward


def _parse(raw_text: str, source: str = "") -> Invoice:
    text = normalize(raw_text)
    invoice = Invoice(source=source)

    candidates = _matches(LABELS["invoice_no"], text)
    if candidates:
        invoice.invoice_no = Field(candidates[0], 1.0 if len(candidates) == 1 else 0.6,
                                   f"{len(candidates)} candidates")
    else:
        invoice.flags.append("missing_invoice_no")

    vendors = _matches(LABELS["vendor"], text)
    if vendors:
        invoice.vendor = Field(re.sub(r"\s{2,}", " ", vendors[0]).strip(), 0.9)
    else:
        first_line = next((line for line in text.splitlines() if line), "")
        if first_line and not re.search(r"\d{3,}", first_line):
            invoice.vendor = Field(first_line[:80], 0.4, "guessed from the first line")
            invoice.flags.append("vendor_guessed")
        else:
            invoice.flags.append("missing_vendor")

    dates = _matches(LABELS["date"], text)
    parsed = [parse_date(d) for d in dates]
    parsed = [p for p in parsed if p]
    if parsed:
        iso, ambiguous = parsed[0]
        invoice.date = Field(iso, 0.8 if ambiguous else 1.0,
                             "day/month read day-first" if ambiguous else "")
        if ambiguous:
            invoice.flags.append("date_ambiguous_dmy")
    else:
        invoice.flags.append("missing_date")

    totals = _total_candidates(text)
    parsed_totals = [parse_amount(t) for t in totals]
    parsed_totals = [p for p in parsed_totals if p]
    if parsed_totals:
        value, currency = max(parsed_totals, key=lambda p: p[0])
        invoice.total = Field(value, 1.0 if len(parsed_totals) == 1 else 0.6,
                              f"{len(parsed_totals)} amount candidates, took the largest")
        invoice.currency = currency
        if len(parsed_totals) > 1:
            invoice.flags.append("multiple_total_candidates")
    else:
        invoice.flags.append("missing_total")

    taxes = _matches(LABELS["tax"], text)
    parsed_taxes = [parse_amount(t) for t in taxes]
    parsed_taxes = [p for p in parsed_taxes if p]
    if parsed_taxes:
        invoice.tax = Field(parsed_taxes[0][0], 0.9)

    if invoice.currency is None:
        for token, code in CURRENCY_SYMBOLS.items():
            if token in text:
                invoice.currency = code
                break

    return invoice
