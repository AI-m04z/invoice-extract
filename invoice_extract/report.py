"""One workbook the accountant can open: every invoice, the doubtful ones, and a summary."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import pandas as pd

from .batch import BatchResult, totals_by_currency

COLUMNS = ["source_file", "vendor", "invoice_no", "date", "total", "tax",
           "currency", "confidence", "flags"]


def write_workbook(result: BatchResult, path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    rows = result.rows
    clean = result.clean
    exceptions = result.exceptions

    flag_counts = Counter(
        flag for row in rows for flag in row["flags"].split("; ") if flag)

    summary = pd.DataFrame([
        ("pdf files read", len(result.invoices)),
        ("rows ready to import", len(clean)),
        ("rows needing a human look", len(exceptions)),
        ("duplicates found", sum(1 for row in rows if "duplicate_of:" in row["flags"])),
        ("pages with no text layer", flag_counts.get("no_text_layer_needs_ocr", 0)),
        ("totals", "; ".join(f"{code}: {amount:,.2f}"
                             for code, amount in totals_by_currency(rows).items()) or "none"),
    ], columns=["metric", "value"])

    flags = pd.DataFrame(sorted(flag_counts.items(), key=lambda kv: -kv[1]),
                         columns=["flag", "rows"])

    with pd.ExcelWriter(target, engine="openpyxl") as writer:
        pd.DataFrame(rows, columns=COLUMNS).to_excel(writer, sheet_name="invoices", index=False)
        pd.DataFrame(exceptions, columns=COLUMNS).to_excel(
            writer, sheet_name="exceptions", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)
        flags.to_excel(writer, sheet_name="summary", index=False,
                       startrow=len(summary) + 2)
    return target
