import tempfile
import unittest
from pathlib import Path

import pandas as pd

from invoice_extract.batch import blocking_flags, run_folder, totals_by_currency
from invoice_extract.extract import read_invoice
from invoice_extract.report import write_workbook
from invoice_extract.rules import (extract_fields, parse_amount, parse_date,
                                   reverse_lines)

SAMPLES = Path(__file__).parent.parent / "samples" / "invoices"

ENGLISH = """Nile Office Supplies
Vendor: Nile Office Supplies
Invoice No: NS-2026-0142
Date: 03/11/2026
Subtotal: 1,000.00 EGP
VAT 14%: 140.00 EGP
Total: 1,140.00 EGP
"""

ARABIC = """شركة النور للتوريدات
رقم الفاتورة: ١٠٠٢
التاريخ: 07/11/2026
المجموع الفرعي: ٢٬٢٠٠٫٠٠ ج.م
الإجمالي: ٢٬٥٠٠٫٠٠ ج.م
"""


class AmountTests(unittest.TestCase):
    def test_english_formats(self):
        self.assertEqual(parse_amount("1,250.00 EGP")[0], 1250.0)
        self.assertEqual(parse_amount("$4,250.00")[0], 4250.0)
        self.assertEqual(parse_amount("4.250,00 EUR")[0], 4250.0)

    def test_arabic_digits_and_separators(self):
        self.assertEqual(parse_amount("٢٬٥٠٠٫٠٠ ج.م")[0], 2500.0)

    def test_currency_detected(self):
        self.assertEqual(parse_amount("$4,250.00")[1], "USD")

    def test_junk_is_none(self):
        self.assertIsNone(parse_amount("not a number"))


class DateTests(unittest.TestCase):
    def test_day_first_flagged_ambiguous(self):
        self.assertEqual(parse_date("05/11/2026"), ("2026-11-05", True))

    def test_iso_is_not_ambiguous(self):
        self.assertEqual(parse_date("2026-11-15"), ("2026-11-15", False))

    def test_month_name(self):
        self.assertEqual(parse_date("12 Nov 2026"), ("2026-11-12", False))


class FieldTests(unittest.TestCase):
    def test_english_invoice(self):
        invoice = extract_fields(ENGLISH, "a.pdf")
        self.assertEqual(invoice.invoice_no.value, "NS-2026-0142")
        self.assertEqual(invoice.date.value, "2026-11-03")
        self.assertEqual(invoice.total.value, 1140.0)
        self.assertEqual(invoice.tax.value, 140.0)
        self.assertEqual(invoice.currency, "EGP")

    def test_subtotal_is_not_taken_as_total(self):
        invoice = extract_fields(ENGLISH, "a.pdf")
        self.assertNotEqual(invoice.total.value, 1000.0)

    def test_arabic_invoice(self):
        invoice = extract_fields(ARABIC, "b.pdf")
        self.assertEqual(invoice.invoice_no.value, "1002")
        self.assertEqual(invoice.total.value, 2500.0)
        self.assertEqual(invoice.vendor.value, "شركة النور للتوريدات")

    def test_visual_order_arabic_is_recovered(self):
        reversed_text = reverse_lines(ARABIC)
        invoice = extract_fields(reversed_text, "c.pdf")
        self.assertEqual(invoice.invoice_no.value, "1002")
        self.assertEqual(invoice.total.value, 2500.0)
        self.assertIn("arabic_text_reversed_in_pdf", invoice.flags)

    def test_missing_total_is_flagged(self):
        invoice = extract_fields("Some note\nDate: 2026-01-02\n", "d.pdf")
        self.assertIn("missing_total", invoice.flags)
        self.assertIn("missing_invoice_no", invoice.flags)


class PdfTests(unittest.TestCase):
    def test_scanned_pdf_is_flagged_not_crashed(self):
        invoice = read_invoice(SAMPLES / "04_scanned_receipt.pdf")
        self.assertIn("no_text_layer_needs_ocr", invoice.flags)
        self.assertEqual(invoice.pages, 1)

    def test_text_pdf_reads(self):
        invoice = read_invoice(SAMPLES / "01_nile_supplies.pdf")
        self.assertEqual(invoice.invoice_no.value, "NS-2026-0142")


class BatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = run_folder(SAMPLES)

    def test_every_pdf_read(self):
        self.assertEqual(len(self.result.invoices), 6)

    def test_duplicate_flagged(self):
        flagged = [row for row in self.result.rows if "duplicate_of:" in row["flags"]]
        self.assertEqual(len(flagged), 1)
        self.assertIn("duplicate_of:01_nile_supplies.pdf", flagged[0]["flags"])

    def test_totals_skip_duplicates(self):
        totals = totals_by_currency(self.result.rows)
        self.assertEqual(totals["EGP"], 1140.0 + 2500.0 + 912.0)
        self.assertEqual(totals["USD"], 4250.0)

    def test_advisory_flags_do_not_block_import(self):
        row = {"flags": "date_ambiguous_dmy; vendor_guessed"}
        self.assertEqual(blocking_flags(row), [])
        self.assertTrue(blocking_flags({"flags": "missing_total"}))
        self.assertTrue(blocking_flags({"flags": "duplicate_of:x.pdf"}))

    def test_clean_and_exception_split(self):
        self.assertEqual(len(self.result.clean), 3)
        self.assertEqual(len(self.result.exceptions), 3)

    def test_workbook_has_four_sheets(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_workbook(self.result, Path(tmp) / "out.xlsx")
            sheets = pd.ExcelFile(path).sheet_names
        self.assertEqual(sheets, ["invoices", "exceptions", "summary"])


if __name__ == "__main__":
    unittest.main()
