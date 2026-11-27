"""
Generate the sample invoice PDFs used for demos and automated tests.

    python scripts/generate_samples.py

Writes samples/*.pdf and samples/manifest.json (file, what it tests, the
expected decision). The invoices use four different layouts, different
label wording ("Invoice No." / "Bill No." / "Invoice #") and different date
formats, like real vendors do. Two of them are turned into "scans":
rendered to an image, rotated slightly, given noise and blur, and saved back
as an image-only PDF with no text layer.

All companies, GSTINs, addresses and bank details are FAKE.
"""
from __future__ import annotations

import io
import json
import random
import sys
from pathlib import Path

import fitz  # PyMuPDF
import numpy as np
from PIL import Image, ImageFilter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.normalize import indian_grouping  # noqa: E402

OUT = ROOT / "samples"

# ------------------------------------------------------------------ fonts --
# Fonts with the Rupee sign. Fall back to Helvetica + "Rs." if not present.
FONT_DIRS = [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu")]
RUPEE = "Rs."
FONTS = {"sans": "Helvetica", "sans-b": "Helvetica-Bold", "serif": "Times-Roman",
         "serif-b": "Times-Bold", "mono": "Courier", "mono-b": "Courier-Bold"}


def _register_fonts():
    global RUPEE
    wanted = {"sans": "arial.ttf", "sans-b": "arialbd.ttf", "serif": "georgia.ttf",
              "serif-b": "georgiab.ttf", "mono": "consola.ttf", "mono-b": "consolab.ttf"}
    for key, fname in wanted.items():
        for d in FONT_DIRS:
            if (d / fname).exists():
                pdfmetrics.registerFont(TTFont(f"F-{key}", str(d / fname)))
                FONTS[key] = f"F-{key}"
                break
    if FONTS["sans"].startswith("F-"):
        RUPEE = "₹"


# ------------------------------------------------------------ helpers -----

def money(x: float) -> str:
    return indian_grouping(x, True)


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
         "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen",
         "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _words_99(n):
    return _ONES[n] if n < 20 else (_TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else ""))


def _words_999(n):
    h, r = divmod(n, 100)
    return ((_ONES[h] + " Hundred" + (" " if r else "")) if h else "") + (_words_99(r) if r else "")


def amount_in_words(x: float) -> str:
    """Indian-style amount in words: 'Rupees One Lakh Eighteen Thousand Only'."""
    rupees = int(x)
    paise = round((x - rupees) * 100)
    parts = []
    for div, name in ((10_000_000, "Crore"), (100_000, "Lakh"), (1000, "Thousand")):
        q, rupees = divmod(rupees, div)
        if q:
            parts.append(_words_999(q) + " " + name)
    if rupees:
        parts.append(_words_999(rupees))
    text = "Rupees " + " ".join(parts)
    if paise:
        text += f" and {_words_99(paise)} Paise"
    return text + " Only"


def compute(spec: dict) -> dict:
    """Work out line amounts, tax and total for an invoice spec."""
    lines = [dict(desc=d, hsn=h, qty=q, unit=u, rate=r, amount=round(q * r, 2))
             for (d, h, q, u, r) in spec["lines"]]
    sub = round(sum(l["amount"] for l in lines), 2)
    rate = spec.get("gst_rate", 18)
    t = {"lines": lines, "subtotal": sub, "cgst": 0.0, "sgst": 0.0, "igst": 0.0}
    if spec["tax"] == "cgst_sgst":
        t["cgst"] = t["sgst"] = round(sub * rate / 2 / 100, 2)
    elif spec["tax"] == "igst":
        t["igst"] = round(sub * rate / 100, 2)
    t["tax"] = round(t["cgst"] + t["sgst"] + t["igst"], 2)
    t["total"] = round(sub + t["tax"], 2) if spec["tax"] != "inclusive" else sub
    return t


def S(name, font="sans", size=9, **kw):
    return ParagraphStyle(name, fontName=FONTS[font], fontSize=size, leading=size * 1.3, **kw)


BUYER = {
    "name": "Kaveri Consumer Goods Pvt. Ltd.",
    "address": ["No. 42, 3rd Cross, HAL 2nd Stage", "Indiranagar, Bengaluru 560038, Karnataka"],
    "gstin": "29AAGCK7781L1ZP",
}


# ========================================================= LAYOUT: classic ==
def layout_classic(spec, t):
    """Traditional Indian tax invoice: boxed header, gridded item table."""
    v = spec["vendor"]
    el = []
    head = Table([[
        [Paragraph(f"<b>{v['name']}</b>", S("vn", "sans-b", 15)),
         *[Paragraph(a, S("va", size=8.5)) for a in v["address"]],
         Paragraph(f"GSTIN: {v['gstin']}", S("vg", size=8.5)),
         Paragraph(f"Email: {v['email']}  |  Ph: {v['phone']}", S("ve", size=8))],
        Paragraph("<b>TAX INVOICE</b>", S("ti", "sans-b", 16, alignment=TA_RIGHT)),
    ]], colWidths=[120 * mm, 60 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                              ("BOX", (0, 0), (-1, -1), 0.8, colors.black),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    el += [head, Spacer(1, 4 * mm)]

    meta = []
    if spec.get("invoice_no"):
        meta.append(["Invoice No.", spec["invoice_no"]])
    if spec.get("date"):
        meta.append(["Invoice Date", spec["date"]])
    if spec.get("po"):
        meta.append(["PO No.", spec["po"]])
    meta.append(["Place of Supply", "Karnataka (29)"])
    bill = [Paragraph("<b>Bill To:</b>", S("bt", size=9)),
            Paragraph(f"<b>{BUYER['name']}</b>", S("bn", size=9)),
            *[Paragraph(a, S("ba", size=8.5)) for a in BUYER["address"]],
            Paragraph(f"GSTIN: {BUYER['gstin']}", S("bg", size=8.5))]
    meta_t = Table(meta, colWidths=[28 * mm, 52 * mm])
    meta_t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                                ("FONTNAME", (0, 0), (-1, -1), FONTS["sans"]),
                                ("FONTNAME", (0, 0), (0, -1), FONTS["sans-b"]),
                                ("FONTSIZE", (0, 0), (-1, -1), 8.5)]))
    row = Table([[bill, meta_t]], colWidths=[100 * mm, 80 * mm])
    row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    el += [row, Spacer(1, 5 * mm)]

    data = [["S.No", "Description", "HSN/SAC", "Qty", "Unit", f"Rate ({RUPEE})", f"Amount ({RUPEE})"]]
    for i, l in enumerate(t["lines"], 1):
        data.append([str(i), Paragraph(l["desc"], S("d", size=8.5)), l["hsn"], f"{l['qty']:g}",
                     l["unit"], money(l["rate"]), money(l["amount"])])
    items = Table(data, colWidths=[11 * mm, 70 * mm, 18 * mm, 14 * mm, 15 * mm, 24 * mm, 28 * mm],
                  repeatRows=1)
    items.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e8e8")),
        ("FONTNAME", (0, 0), (-1, 0), FONTS["sans-b"]),
        ("FONTNAME", (0, 1), (-1, -1), FONTS["sans"]),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ALIGN", (3, 1), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    el += [items, Spacer(1, 3 * mm)]

    tot = [["Sub Total", money(t["subtotal"])]]
    rate = spec.get("gst_rate", 18)
    if spec["tax"] == "cgst_sgst":
        tot += [[f"CGST @ {rate / 2:g}%", money(t["cgst"])], [f"SGST @ {rate / 2:g}%", money(t["sgst"])]]
    else:
        tot += [[f"IGST @ {rate:g}%", money(t["igst"])]]
    tot += [[f"Grand Total ({RUPEE})", money(t["total"])]]
    tt = Table(tot, colWidths=[40 * mm, 32 * mm], hAlign="RIGHT")
    tt.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                            ("FONTNAME", (0, 0), (-1, -1), FONTS["sans"]),
                            ("FONTNAME", (0, -1), (-1, -1), FONTS["sans-b"]),
                            ("FONTSIZE", (0, 0), (-1, -1), 9), ("ALIGN", (1, 0), (1, -1), "RIGHT")]))
    el += [tt, Spacer(1, 4 * mm),
           Paragraph(f"<b>Amount in words:</b> {amount_in_words(t['total'])}", S("aw", size=8.5)),
           Spacer(1, 5 * mm)]
    for note in spec.get("notes", []):
        el.append(Paragraph(f"<b>{note}</b>", S("nt", size=8.5)))
    el += [Paragraph(f"Bank: {v['bank']}", S("bk", size=8.5)),
           Paragraph(f"Payment terms: {v.get('terms', 'Net 30 days')}", S("pt", size=8.5)),
           Spacer(1, 12 * mm),
           Paragraph(f"For {v['name']}", S("sg", size=9, alignment=TA_RIGHT)),
           Spacer(1, 8 * mm),
           Paragraph("Authorised Signatory", S("as", size=8.5, alignment=TA_RIGHT))]
    return el


# ========================================================== LAYOUT: modern ==
def layout_modern(spec, t):
    """Modern template: coloured band, no grid lines, zebra rows."""
    v = spec["vendor"]
    accent = colors.HexColor(v.get("accent", "#1f4e79"))
    el = []
    band = Table([[
        [Paragraph(f"<font color='white'><b>{v['name']}</b></font>", S("vn", "sans-b", 14)),
         Paragraph(f"<font color='#dde6f0'>{' | '.join(v['address'])}</font>", S("va", size=8)),
         Paragraph(f"<font color='#dde6f0'>GST No: {v['gstin']}  ·  {v['email']}</font>", S("vg", size=8))],
        Paragraph("<font color='white'><b>INVOICE</b></font>", S("ti", "sans-b", 20, alignment=TA_RIGHT)),
    ]], colWidths=[130 * mm, 50 * mm])
    band.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), accent),
                              ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                              ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                              ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
    el += [band, Spacer(1, 6 * mm)]

    left = [Paragraph("<font color='#666666'>BILLED TO</font>", S("bt", size=8)),
            Paragraph(f"<b>{BUYER['name']}</b>", S("bn", size=10)),
            *[Paragraph(a, S("ba", size=8.5)) for a in BUYER["address"]],
            Paragraph(f"GSTIN {BUYER['gstin']}", S("bg", size=8.5))]
    meta = []
    if spec.get("invoice_no"):
        meta.append(["Invoice #", spec["invoice_no"]])
    if spec.get("date"):
        meta.append(["Date", spec["date"]])
    if spec.get("po"):
        meta.append(["Your PO Ref.", spec["po"]])
    meta.append(["Terms", v.get("terms", "Net 45")])
    mt = Table(meta, colWidths=[28 * mm, 42 * mm])
    mt.setStyle(TableStyle([("FONTNAME", (0, 0), (0, -1), FONTS["sans"]),
                            ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#666666")),
                            ("FONTNAME", (1, 0), (1, -1), FONTS["sans-b"]),
                            ("FONTSIZE", (0, 0), (-1, -1), 9), ("ALIGN", (1, 0), (1, -1), "RIGHT")]))
    row = Table([[left, mt]], colWidths=[110 * mm, 70 * mm])
    row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    el += [row, Spacer(1, 6 * mm)]

    data = [["Item", "Qty", "Price", "Total"]]
    for l in t["lines"]:
        data.append([Paragraph(l["desc"], S("d", size=9)), f"{l['qty']:g}", money(l["rate"]), money(l["amount"])])
    items = Table(data, colWidths=[100 * mm, 20 * mm, 28 * mm, 32 * mm])
    style = [("FONTNAME", (0, 0), (-1, 0), FONTS["sans-b"]), ("FONTNAME", (0, 1), (-1, -1), FONTS["sans"]),
             ("FONTSIZE", (0, 0), (-1, -1), 9), ("TEXTCOLOR", (0, 0), (-1, 0), accent),
             ("LINEBELOW", (0, 0), (-1, 0), 1, accent), ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
             ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
    for r in range(1, len(data)):
        if r % 2 == 0:
            style.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#f2f5f9")))
    items.setStyle(TableStyle(style))
    el += [items, Spacer(1, 4 * mm)]

    rate = spec.get("gst_rate", 18)
    tot = [["Taxable Value", f"{RUPEE} {money(t['subtotal'])}"]]
    if spec["tax"] == "igst":
        tot.append([f"IGST {rate:g}%", f"{RUPEE} {money(t['igst'])}"])
    else:
        tot += [[f"CGST {rate / 2:g}%", f"{RUPEE} {money(t['cgst'])}"],
                [f"SGST {rate / 2:g}%", f"{RUPEE} {money(t['sgst'])}"]]
    tot.append(["Total Amount Due (INR)", f"{RUPEE} {money(t['total'])}"])
    tt = Table(tot, colWidths=[50 * mm, 36 * mm], hAlign="RIGHT")
    tt.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), FONTS["sans"]),
                            ("FONTNAME", (0, -1), (-1, -1), FONTS["sans-b"]),
                            ("FONTSIZE", (0, 0), (-1, -1), 9.5), ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                            ("LINEABOVE", (0, -1), (-1, -1), 1, accent),
                            ("TEXTCOLOR", (0, -1), (-1, -1), accent)]))
    el += [tt, Spacer(1, 10 * mm),
           Paragraph(f"Please pay to: {v['bank']}", S("bk", size=8.5)),
           Paragraph("Thank you for your business!", S("ty", size=8.5, textColor=colors.HexColor("#666666")))]
    return el


# ========================================================= LAYOUT: minimal ==
def layout_minimal(spec, t):
    """Letterhead style: centred serif header, 'Bill No.' / 'Dated' / 'Order Ref.'"""
    v = spec["vendor"]
    el = [Paragraph(f"<b>{v['name'].upper()}</b>", S("vn", "serif-b", 16, alignment=TA_CENTER)),
          Paragraph(", ".join(v["address"]), S("va", "serif", 8.5, alignment=TA_CENTER)),
          Paragraph(f"GSTIN: {v['gstin']}   ·   {v['phone']}", S("vg", "serif", 8.5, alignment=TA_CENTER)),
          Spacer(1, 3 * mm)]
    rule_t = Table([[""]], colWidths=[180 * mm])
    rule_t.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, -1), 1.2, colors.black)]))
    el += [rule_t, Paragraph("<b>TAX INVOICE</b>", S("ti", "serif-b", 12, alignment=TA_CENTER)),
           Spacer(1, 4 * mm)]
    meta_lines = []
    if spec.get("invoice_no"):
        meta_lines.append(f"Bill No.: <b>{spec['invoice_no']}</b>")
    if spec.get("date"):
        meta_lines.append(f"Dated: <b>{spec['date']}</b>")
    if spec.get("po"):
        meta_lines.append(f"Order Ref.: <b>{spec['po']}</b>")
    left = [Paragraph("To,", S("to", "serif", 9.5)),
            Paragraph(f"M/s. {BUYER['name']}", S("bn", "serif-b", 9.5)),
            *[Paragraph(a, S("ba", "serif", 9)) for a in BUYER["address"]],
            Paragraph(f"GSTIN: {BUYER['gstin']}", S("bg", "serif", 9))]
    right = [Paragraph(m, S(f"m{i}", "serif", 9.5)) for i, m in enumerate(meta_lines)]
    row = Table([[left, right]], colWidths=[110 * mm, 70 * mm])
    row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    el += [row, Spacer(1, 5 * mm)]

    data = [["Sl.", "Particulars", "Qty", "Rate", "Amount"]]
    for i, l in enumerate(t["lines"], 1):
        data.append([f"{i}.", Paragraph(l["desc"], S("d", "serif", 9.5)), f"{l['qty']:g}",
                     money(l["rate"]), money(l["amount"])])
    items = Table(data, colWidths=[12 * mm, 98 * mm, 18 * mm, 24 * mm, 28 * mm])
    items.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, 0), FONTS["serif-b"]),
                               ("FONTNAME", (0, 1), (-1, -1), FONTS["serif"]),
                               ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                               ("LINEABOVE", (0, 0), (-1, 0), 0.8, colors.black),
                               ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black),
                               ("LINEBELOW", (0, -1), (-1, -1), 0.8, colors.black),
                               ("ALIGN", (2, 0), (-1, -1), "RIGHT")]))
    el += [items, Spacer(1, 3 * mm)]
    rate = spec.get("gst_rate", 18)
    tot = [["Sub-total", money(t["subtotal"])]]
    if spec["tax"] == "igst":
        tot.append([f"Add: IGST @ {rate:g}%", money(t["igst"])])
    else:
        tot += [[f"Add: CGST @ {rate / 2:g}%", money(t["cgst"])], [f"Add: SGST @ {rate / 2:g}%", money(t["sgst"])]]
    tot.append([f"Net Payable ({RUPEE})", money(t["total"])])
    tt = Table(tot, colWidths=[45 * mm, 30 * mm], hAlign="RIGHT")
    tt.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), FONTS["serif"]),
                            ("FONTNAME", (0, -1), (-1, -1), FONTS["serif-b"]),
                            ("FONTSIZE", (0, 0), (-1, -1), 9.5), ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                            ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.black)]))
    el += [tt, Spacer(1, 3 * mm),
           Paragraph(f"({amount_in_words(t['total'])})", S("aw", "serif", 9)),
           Spacer(1, 6 * mm),
           Paragraph(f"Bank details: {v['bank']}", S("bk", "serif", 8.5)),
           Paragraph("E. &amp; O.E.", S("eoe", "serif", 8)),
           Spacer(1, 10 * mm),
           Paragraph(f"for {v['name']}", S("sg", "serif", 9.5, alignment=TA_RIGHT)),
           Spacer(1, 8 * mm),
           Paragraph("Authorised Signatory", S("as", "serif", 8.5, alignment=TA_RIGHT))]
    return el


# ======================================================= LAYOUT: inclusive ==
def layout_inclusive(spec, t):
    """Small printing press: monospace, rates INCLUSIVE of GST, no tax lines."""
    v = spec["vendor"]
    el = [Paragraph(f"<b>{v['name']}</b>", S("vn", "mono-b", 15)),
          Paragraph(" / ".join(v["address"]), S("va", "mono", 8.5)),
          Paragraph(f"GSTIN {v['gstin']}  Mob {v['phone']}", S("vg", "mono", 8.5)),
          Spacer(1, 4 * mm),
          Paragraph("<b>INVOICE</b>", S("ti", "mono-b", 12)), Spacer(1, 2 * mm)]
    meta = [f"Invoice No : {spec['invoice_no']}", f"Date       : {spec['date']}",
            f"P.O. No.   : {spec['po']}",
            f"Customer   : {BUYER['name']}, Indiranagar, Bengaluru"]
    for m in meta:
        el.append(Paragraph(m.replace(" ", "&nbsp;"), S("m", "mono", 9)))
    el.append(Spacer(1, 4 * mm))
    data = [["#", "Item", "Qty", "Rate (incl. GST)", "Total"]]
    for i, l in enumerate(t["lines"], 1):
        data.append([str(i), Paragraph(l["desc"], S("d", "mono", 9)), f"{l['qty']:g}",
                     money(l["rate"]), money(l["amount"])])
    data.append(["", "TOTAL (inclusive of GST)", "", "", money(t["total"])])
    items = Table(data, colWidths=[8 * mm, 92 * mm, 16 * mm, 32 * mm, 30 * mm])
    items.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), FONTS["mono"]),
                               ("FONTNAME", (0, 0), (-1, 0), FONTS["mono-b"]),
                               ("FONTNAME", (0, -1), (-1, -1), FONTS["mono-b"]),
                               ("FONTSIZE", (0, 0), (-1, -1), 9),
                               ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black),
                               ("LINEABOVE", (0, -1), (-1, -1), 0.6, colors.black),
                               ("ALIGN", (2, 0), (-1, -1), "RIGHT")]))
    el += [items, Spacer(1, 4 * mm),
           Paragraph(f"Note: All rates are inclusive of GST @ {spec.get('gst_rate', 18)}% "
                     f"(CGST {spec.get('gst_rate', 18) / 2:g}% + SGST {spec.get('gst_rate', 18) / 2:g}%).",
                     S("n", "mono", 8.5)),
           Paragraph(amount_in_words(t["total"]), S("aw", "mono", 8.5)),
           Spacer(1, 4 * mm), Paragraph(f"Bank: {v['bank']}", S("bk", "mono", 8.5)),
           Spacer(1, 10 * mm), Paragraph(f"For {v['name']}", S("sg", "mono", 9, alignment=TA_RIGHT))]
    return el


LAYOUTS = {"classic": layout_classic, "modern": layout_modern,
           "minimal": layout_minimal, "inclusive": layout_inclusive}


# ============================================================== vendors ====
VENDORS = {
    "acme": dict(name="Acme Supplies Pvt. Ltd.", gstin="29AABCA4521M1ZM",
                 address=["Plot 17, 2nd Main, Peenya Industrial Area", "Bengaluru 560058, Karnataka"],
                 email="accounts@acmesupplies.example", phone="+91 80 4123 5678",
                 bank="Union Co-operative Bank, A/c 50200012345678, IFSC UCBA0001234"),
    "sharma": dict(name="SHARMA ELECTRICALS & LIGHTING PVT LTD", gstin="27AAECS8812K1ZZ",
                   address=["Shop 4, Laxmi Road", "Pune 411030, Maharashtra"],
                   email="billing@sharmaelectricals.example", phone="+91 20 2445 1180",
                   bank="Deccan Urban Bank, A/c 0112004455667, IFSC DUBK0000112", accent="#7a1f1f",
                   terms="Net 45"),
    "bluewave": dict(name="BlueWave IT Solutions LLP", gstin="36AAKFB3390R1ZS",
                     address=["8-2-293, Road No. 12, Banjara Hills", "Hyderabad 500034, Telangana"],
                     email="ar@bluewaveit.example", phone="+91 40 6655 2200",
                     bank="Charminar Commercial Bank, A/c 3344556677, IFSC CCBK0000456"),
    "greenleaf": dict(name="Greenleaf Facility Services Private Limited", gstin="29AAFCG6614D1ZP",
                      address=["No. 9, 1st Floor, Koramangala 5th Block", "Bengaluru 560095"],
                      email="finance@greenleaffs.example", phone="+91 80 4990 1212",
                      bank="Union Co-operative Bank, A/c 50200077788899, IFSC UCBA0001234"),
    "deccan": dict(name="Deccan Packaging Industries Pvt. Ltd.", gstin="33AADCD2207N1ZV",
                   address=["B-14, SIDCO Industrial Estate, Ambattur", "Chennai 600098, Tamil Nadu"],
                   email="accounts@deccanpack.example", phone="+91 44 2625 7788",
                   bank="Coromandel Bank, A/c 6020001234, IFSC CRBK0000602"),
    "nilgiri": dict(name="Nilgiri Office Furniture Pvt. Ltd.", gstin="33AAGCN5109B1Z0",
                    address=["42/3 Avinashi Road, Peelamedu", "Coimbatore 641004, Tamil Nadu"],
                    email="sales@nilgirifurniture.example", phone="+91 422 257 3300",
                    bank="Coromandel Bank, A/c 6020009876, IFSC CRBK0000602", accent="#2f5d3a",
                    terms="Net 30"),
    "prakash": dict(name="Prakash Printing Press", gstin="29ABEPP4417Q1Z0",
                    address=["17, Sultanpet Main Road", "Bengaluru 560053"],
                    email="prakashpress@mail.example", phone="98450 12345",
                    bank="Union Co-operative Bank, A/c 50100044556677, IFSC UCBA0001234"),
    "metro": dict(name="Metro Courier & Logistics Pvt. Ltd.", gstin="29AAHCM9032P1ZQ",  # NOT the GSTIN on file
                  address=["Unit 5, Whitefield Main Road", "Bengaluru 560066, Karnataka"],
                  email="billing@metrocourier-in.example", phone="+91 80 4567 0099",
                  bank="Sapphire Payments Bank, A/c 9988776655443, IFSC SPBK0000991"),
    "quickfix": dict(name="Quickfix Facility Solutions", gstin="29AAJFQ5521K1ZU",
                     address=["No. 88, 4th Cross, Jayanagar", "Bengaluru 560041"],
                     email="quickfix.blr@mail.example", phone="99001 88776",
                     bank="Union Co-operative Bank, A/c 50100099887766, IFSC UCBA0001234"),
}

# ============================================================== samples ====
# Each line: (description, HSN/SAC, qty, unit, rate)
SAMPLES = [
    dict(id="01_happy_path", title="Happy path: clean invoice, exact PO match",
         tests="Clean text PDF from an approved vendor. PO number present, amounts exactly match PO-2026-1001. "
               "The vendor name is written differently ('Acme Supplies Pvt. Ltd.' vs 'ACME Supplies Private Limited') "
               "but fuzzy matching handles it.",
         expected="APPROVE", key_rules=[], layout="classic", vendor="acme",
         invoice_no="ACME/INV/2026/0934", date="12-Nov-2026", po="PO-2026-1001", tax="cgst_sgst",
         lines=[("A4 copier paper 75 GSM (ream of 500)", "4802", 100, "ream", 285.00),
                ("Ball pen blue (box of 50)", "9608", 50, "box", 120.00),
                ("Heavy duty stapler", "8472", 20, "nos", 210.00),
                ("Box file foolscap", "4820", 200, "nos", 35.00)]),
    dict(id="02a_split_po_within_balance", title="Split PO: 2nd invoice fits remaining balance",
         tests="PO-2026-1002 (Rs 4,13,000) was already billed Rs 2,39,540 by an earlier invoice. "
               "This second invoice is for exactly the remaining Rs 1,73,460, so the PO is now fully billed.",
         expected="APPROVE", key_rules=[], layout="modern", vendor="sharma",
         invoice_no="SE/26-27/0231", date="18/11/2026", po="PO-2026-1002", tax="igst",
         lines=[("LED panel light 2x2 ft 36W", "9405", 60, "nos", 1450.00),
                ("Installation and commissioning", "9954", 1, "job", 60000.00)]),
    dict(id="02b_split_po_over_balance", title="Split PO: 2nd invoice exceeds remaining balance",
         tests="Same partly-billed PO-2026-1002, but this version adds unplanned wiring work, so it is "
               "Rs 47,200 over the remaining balance. Run this BEFORE 02a in a live demo.",
         expected="HOLD", key_rules=["within_po_balance"], layout="modern", vendor="sharma",
         invoice_no="SE/26-27/0232", date="19/11/2026", po="PO-2026-1002", tax="igst",
         lines=[("LED panel light 2x2 ft 36W", "9405", 60, "nos", 1450.00),
                ("Installation and commissioning", "9954", 1, "job", 60000.00),
                ("Additional wiring and conduit work", "9954", 1, "job", 40000.00)]),
    dict(id="03a_near_match_1_5pct", title="Near-match: 1.5% over PO (within tolerance)",
         tests="Vendor added a freight charge not on PO-2026-1003, making the invoice 1.5% (Rs 2,835.54) "
               "over the PO. That's under the 2% / Rs 5,000 tolerance, so approve with a note.",
         expected="APPROVE", key_rules=["within_po_balance"], layout="minimal", vendor="bluewave",
         invoice_no="BW-INV-5702", date="14 November 2026", po="PO-2026-1003", tax="igst",
         lines=[("24 inch IPS monitor Full HD", "8528", 12, "nos", 11500.00),
                ("Wireless keyboard and mouse combo", "8471", 12, "nos", 1850.00),
                ("Freight and handling charges", "9965", 1, "lot", 2403.00)]),
    dict(id="03b_near_match_8pct", title="Near-match: 8% over PO (outside tolerance)",
         tests="Vendor billed the antivirus licences at Rs 1,432 instead of the PO price of Rs 1,200. "
               "The invoice is 8% (Rs 13,688) over PO-2026-1004, so it is held.",
         expected="HOLD", key_rules=["within_po_balance"], layout="minimal", vendor="bluewave",
         invoice_no="BW-INV-5718", date="21 November 2026", po="PO-2026-1004", tax="igst",
         lines=[("Endpoint antivirus licence (1 year)", "9973", 50, "licence", 1432.00),
                ("Next-gen firewall appliance", "8517", 1, "nos", 85000.00)]),
    dict(id="04_disguised_duplicate", title="Disguised duplicate of an already-booked invoice",
         tests="Same invoice as DPI/2026/0042 (already in the ledger), re-sent with the number written as "
               "'DPI-2026-42', the date as '14.10.2026' and a different layout. The amount even fits the PO's "
               "remaining balance, so only the duplicate check catches it.",
         expected="REJECT", key_rules=["invoice_number_unique"], layout="classic", vendor="deccan",
         invoice_no="DPI-2026-42", date="14.10.2026", po="PO-2026-1005", tax="igst",
         lines=[("BOPP packing tape 48mm x 65m", "3919", 600, "roll", 42.00),
                ("Stretch wrap film 18 inch 23 micron", "3920", 80, "roll", 610.00),
                ("Bubble wrap roll 1m x 100m", "3923", 20, "roll", 1150.00)]),
    dict(id="05a_scanned_no_po_clear", title="Scanned invoice, no PO number: PO inferred confidently",
         tests="Image-only PDF (rotated, noisy scan) with no PO number. The vendor has two open POs, but only "
               "PO-2026-1006 fits the amount and items, so it is inferred with high confidence and the invoice "
               "is approved. Needs the AI (vision) to read.",
         expected="APPROVE", key_rules=["po_identified"], layout="modern", vendor="nilgiri", scanned=True,
         invoice_no="NOF/1147", date="16-11-2026", po=None, tax="igst",
         lines=[("Ergonomic mesh chair (high back)", "9401", 15, "nos", 8500.00),
                ("Workstation desk 1200 x 600 mm", "9403", 5, "nos", 14000.00)]),
    dict(id="05b_scanned_no_po_ambiguous", title="Scanned invoice, no PO number: two POs fit equally",
         tests="Image-only PDF with no PO number from the housekeeping vendor, which has two identical open "
               "monthly POs (October and November, Rs 1,18,000 each). The system can't tell which one, so "
               "confidence is low and it is held with both candidates shown.",
         expected="HOLD", key_rules=["po_identified"], layout="minimal", vendor="greenleaf", scanned=True,
         invoice_no="GFS/2611", date="24 Nov 2026", po=None, tax="cgst_sgst",
         lines=[("Housekeeping manpower charges (4 staff)", "9985", 4, "person-month", 22500.00),
                ("Cleaning consumables", "3402", 1, "lot", 10000.00)]),
    dict(id="06_unapproved_vendor", title="Vendor not on the approved list",
         tests="Invoice from 'Quickfix Facility Solutions', which is not an approved vendor, quoting a PO "
               "number that doesn't exist. Rejected. All other problems are still listed.",
         expected="REJECT", key_rules=["vendor_approved"], layout="minimal", vendor="quickfix",
         invoice_no="QFS/118", date="20/11/2026", po="PO-2026-1099", tax="cgst_sgst",
         lines=[("Plumbing repairs - 3rd floor washrooms", "9954", 1, "job", 18500.00),
                ("Electrical fault rectification", "9954", 1, "job", 9800.00)]),
    dict(id="07_missing_fields", title="Missing invoice number and date",
         tests="Otherwise valid invoice against PO-2026-1010, but the vendor left out the invoice number and "
               "date. These can't be invented, so it's held and the vendor is asked for a corrected invoice.",
         expected="HOLD", key_rules=["required_fields_present"], layout="modern", vendor="sharma",
         invoice_no=None, date=None, po="PO-2026-1010", tax="igst",
         lines=[("Heavy duty extension board (6 socket)", "8536", 30, "nos", 650.00)]),
    dict(id="08_tax_inclusive", title="GST included in prices (no separate tax lines)",
         tests="Small vendor whose rates already include 18% GST, with no separate tax lines. "
               "The totals check uses the tax-inclusive path, and Rs 59,000 matches PO-2026-1011.",
         expected="APPROVE", key_rules=[], layout="inclusive", vendor="prakash",
         invoice_no="PPP/1893", date="17-Nov-2026", po="PO-2026-1011", tax="inclusive",
         lines=[("Tri-fold brochure A4 170 GSM art paper", "4911", 2000, "nos", 23.60),
                ("Visiting cards (box of 100)", "4911", 20, "box", 590.00)]),
    dict(id="09_gstin_mismatch", title="Known vendor name, different GSTIN (possible fraud)",
         tests="The name matches approved vendor Metro Courier, and the amount matches PO-2026-1012, but the "
               "GSTIN and bank account differ from the vendor master. This is a classic impersonation / "
               "bank-change fraud pattern, so it's held for verification.",
         expected="HOLD", key_rules=["gstin_matches_vendor_master"], layout="classic", vendor="metro",
         invoice_no="MCL/26/3310", date="25 Nov, 2026", po="PO-2026-1012", tax="cgst_sgst",
         notes=["Please note: our bank account has changed. Kindly remit to the new account below."],
         lines=[("Courier and document delivery services - November 2026", "9968", 1, "month", 24000.00)]),
]


def make_scanned(pdf_bytes: bytes, seed: int) -> bytes:
    """Turn a clean PDF into a realistic 'scan': image only, rotated, noisy, blurred."""
    rnd = random.Random(seed)
    src = fitz.open(stream=pdf_bytes, filetype="pdf")
    out = fitz.open()
    for page in src:
        pix = page.get_pixmap(dpi=150)
        img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("L")
        img = img.rotate(rnd.uniform(-1.8, 1.8), resample=Image.BICUBIC, expand=True, fillcolor=245)
        arr = np.asarray(img).astype(np.float32)
        rng = np.random.default_rng(seed)
        arr = arr * 0.92 + 12                                  # lower contrast, greyish paper
        arr += rng.normal(0, 9, arr.shape)                     # sensor noise
        speckle = rng.random(arr.shape) < 0.0015               # toner specks
        arr[speckle] = rng.uniform(40, 120, speckle.sum())
        h = arr.shape[0]                                       # uneven lighting from the scanner lid
        arr *= np.linspace(1.0, 0.93, h)[:, None]
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=72)
        rect = fitz.paper_rect("a4")
        p = out.new_page(width=rect.width, height=rect.height)
        p.insert_image(rect, stream=buf.getvalue())
    out.set_metadata({"producer": "Scanner", "creator": "Office MFP Scan"})
    data = out.tobytes(deflate=True, garbage=4)
    return data


def build(spec: dict) -> tuple[bytes, dict]:
    spec = dict(spec)
    spec["vendor"] = VENDORS[spec["vendor"]]
    t = compute(spec)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm,
                            title=f"Invoice {spec.get('invoice_no') or ''}".strip(),
                            author=spec["vendor"]["name"])
    doc.build(LAYOUTS[spec["layout"]](spec, t))
    data = buf.getvalue()
    if spec.get("scanned"):
        data = make_scanned(data, seed=sum(map(ord, spec["id"])))
    return data, t


def main():
    _register_fonts()
    OUT.mkdir(exist_ok=True)
    manifest = []
    for spec in SAMPLES:
        data, t = build(spec)
        fname = f"{spec['id']}.pdf"
        (OUT / fname).write_bytes(data)
        manifest.append({
            "id": spec["id"], "file": fname, "title": spec["title"], "tests": spec["tests"],
            "expected_decision": spec["expected"], "key_rules": spec["key_rules"],
            "input_type": "scanned" if spec.get("scanned") else "text",
            "vendor_on_invoice": VENDORS[spec["vendor"]]["name"],
            "invoice_number": spec.get("invoice_no"), "po_number": spec.get("po"),
            "total": t["total"],
        })
        print(f"  {fname:38s} {spec['expected']:8s} total {money(t['total']):>12s}")
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {len(manifest)} samples + manifest.json to {OUT}")


if __name__ == "__main__":
    main()
