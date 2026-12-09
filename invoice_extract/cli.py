"""Command line: one folder in, one workbook out."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from .batch import run_folder, totals_by_currency
from .extract import read_invoice
from .report import write_workbook


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="invoice_extract")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="process every PDF in a folder")
    p_run.add_argument("folder")
    p_run.add_argument("-o", "--output", default="out/invoices.xlsx")
    p_run.add_argument("--exceptions-csv", help="also write the doubtful rows as CSV")

    p_check = sub.add_parser("check", help="print what one PDF yields")
    p_check.add_argument("pdf")

    args = parser.parse_args(argv)

    if args.command == "check":
        invoice = read_invoice(args.pdf)
        print(json.dumps(invoice.to_row(), ensure_ascii=False, indent=2))
        print(f"pages={invoice.pages} text_chars={invoice.text_chars}")
        return 0

    result = run_folder(args.folder)
    target = write_workbook(result, args.output)
    if args.exceptions_csv:
        Path(args.exceptions_csv).parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(result.exceptions).to_csv(args.exceptions_csv, index=False,
                                               encoding="utf-8-sig")
    print(f"{len(result.invoices)} files -> {len(result.clean)} clean, "
          f"{len(result.exceptions)} flagged -> {target}")
    totals = totals_by_currency(result.rows)
    if totals:
        print("totals: " + ", ".join(f"{k} {v:,.2f}" for k, v in totals.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
