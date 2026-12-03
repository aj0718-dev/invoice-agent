"""
OFFLINE (no-AI) invoice reader: a fallback, used when the AI is
unavailable (no API key, network down, service error).

It looks for common labels ("Invoice No.", "Bill No.", "Dated", "PO No.",
"Grand Total"...) with pattern matching. It only works on text PDFs and is
less flexible than the AI, so its confidence scores are set lower. Its one
advantage: every value it returns was copied straight from the PDF text, so
it can never "invent" a number.

Output has the same shape as the AI's output (see llm.InvoiceExtraction).
"""
from __future__ import annotations

import re

from ..normalize import parse_date, parse_money

LABEL_CONF = 0.85      # value found right after a clear label
HEURISTIC_CONF = 0.70  # value found by position/guesswork (e.g. vendor name = first line)

MONEY = r"(?:₹\s*|Rs\.?\s*|INR\s*)?([\d,]+\.\d{2})"
DATE = (r"(\d{4}-\d{2}-\d{2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{1,2}[- ][A-Za-z]{3,9},?[- ]\d{4}"
        r"|[A-Za-z]{3,9}\s\d{1,2},?\s\d{4})")
GSTIN_RE = re.compile(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z])\b")

INVOICE_NO_RE = re.compile(
    r"\b(?:Invoice|Bill|Inv)\s*(?:No\.?|Number|#)\s*[:.]?\s*([A-Z0-9][A-Z0-9/\-_.]*[A-Z0-9])", re.I)
DATE_RE = re.compile(r"\b(?:Invoice\s+Date|Bill\s+Date|Dated|Date)\s*[:.]?\s*" + DATE, re.I)
PO_RE = re.compile(
    r"(?:\bP\.?\s?O\.?\s*(?:No\.?|Number|Ref\.?|#)|\bYour\s+PO\s+Ref\.?|\bOrder\s+Ref\.?"
    r"|\bPurchase\s+Order(?:\s+No\.?)?)\s*[:.]?\s*([A-Z0-9][A-Z0-9/\-]*\d)", re.I)

TOTAL_LINES = [  # (field, regex) checked in this order on each line
    ("subtotal", re.compile(r"\b(Sub[\s-]?Total|Taxable\s+(?:Value|Amount))\b.*?" + MONEY + r"\s*$", re.I)),
    # tax lines: the FIRST amount after the keyword ("IGST @ 18% 33,660.00", "IGST ₹39.51 ₹259.00")
    ("cgst", re.compile(r"\bCGST\b.*?" + MONEY, re.I)),
    ("sgst", re.compile(r"\b(?:SGST|UTGST)\b.*?" + MONEY, re.I)),
    ("igst", re.compile(r"\bIGST\b.*?" + MONEY, re.I)),
    ("total", re.compile(r"\b(Grand\s+Total|Total\s+Amount(?:\s+Due)?|Net\s+Payable|Amount\s+Payable"
                         r"|Total\s+Payable|TOTAL)\b.*?" + MONEY + r"\s*$", re.I)),
]

ITEM_RE = re.compile(
    r"^(?:\d{1,3}\.?\s+)?(?P<desc>.+?)\s+(?:(?P<hsn>\d{4,8})\s+)?(?P<qty>\d+(?:\.\d+)?)\s+"
    r"(?:(?P<unit>[A-Za-z][A-Za-z\-]*)\s+)?(?P<rate>[\d,]+\.\d{2})\s+(?P<amt>[\d,]+\.\d{2})$")
ITEM_HEADER_RE = re.compile(r"\b(Qty|Quantity)\b", re.I)
TITLE_WORDS = re.compile(r"^(TAX\s+INVOICE|INVOICE|BILL|CASH\s+MEMO|ORIGINAL|DUPLICATE)$", re.I)
# Lines that are document titles/boilerplate, never a company name ("Tax Invoice/Bill of Supply/Cash Memo").
DOC_TITLE = re.compile(r"tax\s+invoice|bill\s+of\s+supply|cash\s+memo|original\s+for\s+recipient|"
                       r"duplicate\s+for|proforma|credit\s+note|debit\s+note", re.I)
SELLER_LABEL = re.compile(r"\b(?:Sold\s+By|Seller|Supplier|Vendor|Billed\s+By|From)\s*:\s*(.*)$", re.I)


def _f(value=None, conf=0.0, src=None) -> dict:
    return {"value": value, "confidence": conf if value is not None else 0.0, "source_text": src}


def _collapse(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip()


def extract(page_texts: list[str]) -> dict:
    raw_lines = [l for t in page_texts for l in t.splitlines()]
    lines = [_collapse(l) for l in raw_lines if l.strip()]
    text = "\n".join(lines)
    out: dict = {}

    # --- vendor name: an explicit "Sold By / Seller / Supplier" label wins; otherwise the
    #     first meaningful line at the top that isn't a document title ---
    vendor, vconf = None, HEURISTIC_CONF
    raw_nonblank = [l for l in raw_lines if l.strip()]
    first_col = lambda s: _collapse(re.split(r"\s{3,}", s.strip())[0]).strip(" :*")  # noqa: E731 (left column only)
    for i, raw in enumerate(raw_nonblank):
        m = SELLER_LABEL.search(raw)
        if m:
            rest = first_col(m.group(1)) if m.group(1).strip() else ""
            if re.match(r"(?i)(billing|shipping|bill\s+to)\b", rest):
                rest = ""
            nxt = first_col(raw_nonblank[i + 1]) if i + 1 < len(raw_nonblank) else ""
            vendor, vconf = (rest or nxt or None), LABEL_CONF
            break
    if not vendor:
        for l in lines[:8]:
            cand = re.sub(r"\s*\b(TAX\s+INVOICE|INVOICE)\s*$", "", l, flags=re.I).strip()
            if cand and not TITLE_WORDS.match(cand) and not DOC_TITLE.search(cand) and len(cand) > 3 \
                    and not GSTIN_RE.search(cand):
                vendor = cand
                break
    out["vendor_name"] = _f(vendor, vconf, vendor)

    # --- GSTINs: first one is the seller's (header), a later one after "Bill To" is the buyer's ---
    gstins = GSTIN_RE.findall(text)
    out["vendor_gstin"] = _f(gstins[0] if gstins else None, LABEL_CONF, gstins[0] if gstins else None)

    # --- buyer: first company-looking name after a "Bill To" / "To," / "Customer" label ---
    buyer = None
    company_rx = re.compile(r"((?:M/s\.?\s*)?[A-Z][\w&.\- ]*?\b(?:Pvt\.?\s*Ltd\.?|Private\s+Limited|Limited"
                            r"|Ltd\.?|LLP|Industries|Corporation))", re.I)
    label_at = next((i for i, l in enumerate(lines)
                     if re.search(r"\b(Bill(?:ed)?\s+To|Customer|Buyer)\b", l, re.I) or re.match(r"^To,", l)), None)
    if label_at is not None:
        for l in lines[label_at:label_at + 4]:
            m = company_rx.search(re.sub(r"^.*?\b(Bill(?:ed)?\s+To|Customer|Buyer)\b\s*:?", "", l, flags=re.I))
            if m:
                buyer = re.sub(r"^M/s\.?\s*", "", m.group(1)).strip()
                break
    out["buyer_name"] = _f(buyer, HEURISTIC_CONF, buyer)

    m = INVOICE_NO_RE.search(text)
    out["invoice_number"] = _f(m.group(1) if m else None, LABEL_CONF, m.group(0) if m else None)

    m = DATE_RE.search(text)
    d = parse_date(m.group(1)) if m else None
    out["invoice_date"] = _f(d.isoformat() if d else (m.group(1) if m else None),
                             LABEL_CONF if d else 0.4, m.group(1) if m else None)

    m = PO_RE.search(text)
    out["po_number"] = _f(m.group(1) if m else None, LABEL_CONF, m.group(0) if m else None)

    cur = "INR" if re.search(r"₹|\bINR\b|\bRs\.?\b|Rupees", text) else None
    out["currency"] = _f(cur, 0.9, cur)

    # --- totals block ---
    for key in ("subtotal", "cgst", "sgst", "igst", "total", "tax_total"):
        out[key] = _f()
    for l in lines:
        for key, rx in TOTAL_LINES:
            mm = rx.search(l)
            if mm and out[key]["value"] is None:
                if key == "total" and re.search(r"\bsub", l, re.I):
                    continue
                out[key] = _f(parse_money(mm.groups()[-1]), LABEL_CONF, l)
                break

    incl = re.search(r"inclusive\s+of\s+(GST|tax)|incl\.?\s+GST", text, re.I)
    # Only set when the invoice SAYS so; otherwise "not stated" (treated as tax shown separately).
    out["prices_include_tax"] = _f(True if incl else None, LABEL_CONF, incl.group(0) if incl else None)

    # --- line items: rows between the header (has 'Qty') and the totals block ---
    items: list[dict] = []
    start = next((i for i, l in enumerate(lines) if ITEM_HEADER_RE.search(l)), None)
    if start is not None:
        pending: list[str] = []
        wrap_target = None
        for l in lines[start + 1:]:
            if any(rx.search(l) for _, rx in TOTAL_LINES) or re.match(r"^(Amount in words|\(Rupees|Rupees)", l, re.I):
                break
            mm = ITEM_RE.match(l)
            if mm:
                desc = mm.group("desc").strip()
                if re.fullmatch(r"\d{4,8}", desc):  # description wrapped around the number row
                    desc = " ".join(pending)
                    wrap_target = len(items)
                elif pending and items:
                    items[-1]["description"] += " " + " ".join(pending)
                    wrap_target = None
                else:
                    wrap_target = None
                pending = []
                items.append({"description": desc, "quantity": float(mm.group("qty")),
                              "unit_price": parse_money(mm.group("rate")),
                              "amount": parse_money(mm.group("amt")), "confidence": 0.8})
            elif wrap_target is not None:
                items[wrap_target]["description"] = (items[wrap_target]["description"] + " " + l).strip()
            else:
                pending.append(l)
        if pending and items:
            items[-1]["description"] += " " + " ".join(pending)
    out["line_items"] = items
    out["notes"] = []
    return out
