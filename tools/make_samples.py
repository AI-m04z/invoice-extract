"""Build the sample invoice PDFs this repo demos on.

Needs reportlab, arabic-reshaper and python-bidi, which are only used here (to draw a realistic
Arabic invoice), not by the tool itself.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from PIL import Image, ImageDraw

OUT = Path("samples/invoices")
ARABIC_FONT = "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf"


def line(c, x, y, text, size=11, font="Helvetica"):
    c.setFont(font, size)
    c.drawString(x, y, text)


def invoice(filename: str, header: list[str], rows: list[tuple[str, str]], footer: list[str]):
    path = OUT / filename
    c = canvas.Canvas(str(path), pagesize=A4)
    y = 780
    for index, text in enumerate(header):
        line(c, 60, y, text, size=14 if index == 0 else 11)
        y -= 24
    y -= 20
    for label, value in rows:
        line(c, 60, y, label)
        line(c, 380, y, value)
        y -= 18
    y -= 20
    for text in footer:
        line(c, 60, y, text, size=12)
        y -= 20
    c.showPage()
    c.save()
    print("wrote", path)


def arabic_invoice():
    import arabic_reshaper
    from bidi.algorithm import get_display

    pdfmetrics.registerFont(TTFont("NotoNaskh", ARABIC_FONT))

    def ar(text):
        return get_display(arabic_reshaper.reshape(text))

    path = OUT / "03_alnour_arabic.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("NotoNaskh", 16)
    c.drawRightString(535, 780, ar("شركة النور للتوريدات"))
    c.setFont("NotoNaskh", 12)
    # Note: Noto Naskh Arabic has no "/" glyph, so the date uses dots, a format Egyptian
    # invoices use anyway.
    lines = [
        "رقم الفاتورة: 1002",
        "التاريخ: 07.11.2026",
        "المجموع الفرعي: 2,200.00 ج.م",
        "الإجمالي: 2,500.00 ج.م",
    ]
    y = 740
    for text in lines:
        c.drawRightString(535, y, ar(text))
        y -= 22
    c.showPage()
    c.save()
    print("wrote", path)


def scanned():
    image = Image.new("RGB", (1240, 1754), "white")
    draw = ImageDraw.Draw(image)
    y = 120
    for text in ["FAST PRINT SHOP", "Receipt 4471", "Date: 09/11/2026",
                 "Printing service", "Total: 380.00 EGP"]:
        draw.text((100, y), text, fill="black")
        y += 70
    png = OUT / "_scan.png"
    image.save(png)
    path = OUT / "04_scanned_receipt.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.drawImage(str(png), 40, 40, width=515, height=760)
    c.showPage()
    c.save()
    png.unlink()
    print("wrote", path)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.pdf"):
        old.unlink()

    invoice("01_nile_supplies.pdf",
            ["Nile Office Supplies", "Vendor: Nile Office Supplies"],
            [("Invoice No: NS-2026-0142", ""), ("Date: 03/11/2026", ""),
             ("Subtotal", "1,000.00 EGP"), ("VAT 14%", "140.00 EGP")],
            ["Total: 1,140.00 EGP"])

    invoice("02_delta_trading.pdf",
            ["Delta Trading FZE"],
            [("Invoice Number: D-77", ""), ("Date: 12 Nov 2026", "")],
            ["Total due: $4,250.00"])

    arabic_invoice()
    scanned()

    invoice("06_missing_number.pdf",
            ["Cairo Packaging Co", "Vendor: Cairo Packaging Co"],
            [("Date: 2026-11-15", ""), ("Subtotal", "800.00 EGP")],
            ["Total: 912.00 EGP"])

    shutil.copyfile(OUT / "01_nile_supplies.pdf", OUT / "05_nile_supplies_copy.pdf")
    print("done")


if __name__ == "__main__":
    main()
