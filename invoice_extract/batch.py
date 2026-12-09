"""Run a folder of invoices, drop repeats, and split clean rows from doubtful ones."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .extract import read_invoice
from .rules import Invoice


@dataclass
class BatchResult:
    invoices: list[Invoice] = field(default_factory=list)

    @property
    def rows(self) -> list[dict]:
        return [invoice.to_row() for invoice in self.invoices]

    @property
    def exceptions(self) -> list[dict]:
        return [row for row in self.rows if blocking_flags(row)]

    @property
    def clean(self) -> list[dict]:
        return [row for row in self.rows if not blocking_flags(row)]


BLOCKING_PREFIXES = ("missing_", "no_text_layer_needs_ocr", "duplicate_of:")


def blocking_flags(row: dict) -> list[str]:
    """Flags that mean a person has to look. Advisory flags (an ambiguous date read
    day-first, a vendor guessed from the header) stay visible but do not block import."""
    flags = [flag for flag in str(row.get("flags", "")).split("; ") if flag]
    return [flag for flag in flags if flag.startswith(BLOCKING_PREFIXES)]


def _dedupe_key(invoice: Invoice):
    if invoice.invoice_no.value is None or invoice.total.value is None:
        return None
    vendor = re.sub(r"\W+", "", str(invoice.vendor.value or "").casefold())
    return (vendor, str(invoice.invoice_no.value).casefold(), round(float(invoice.total.value), 2))


def run_folder(folder: str | Path) -> BatchResult:
    folder = Path(folder)
    files = sorted(p for p in folder.iterdir()
                   if p.is_file() and p.suffix.lower() == ".pdf")
    if not files:
        raise FileNotFoundError(f"no PDFs in {folder}")

    result = BatchResult()
    seen: dict[tuple, str] = {}
    for path in files:
        invoice = read_invoice(path)
        key = _dedupe_key(invoice)
        if key and key in seen:
            invoice.flags.append(f"duplicate_of:{seen[key]}")
        elif key:
            seen[key] = path.name
        result.invoices.append(invoice)
    return result


def totals_by_currency(rows: list[dict]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for row in rows:
        if row["total"] is None or "duplicate_of:" in row["flags"]:
            continue
        currency = row["currency"] or "unknown"
        totals[currency] = round(totals.get(currency, 0.0) + float(row["total"]), 2)
    return totals
