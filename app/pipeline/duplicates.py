"""
Stage 6 - DUPLICATE CHECK
Have we already booked this invoice? Compared against the invoice ledger
(historical invoices + every invoice this system has approved).

  1. exact same file (same SHA-256 fingerprint)                      -> REJECT
  2. same vendor + same invoice number once formatting is ignored
     ('DPI/2026/0042' == 'DPI-2026-42')                             -> REJECT
  3. look-alike: same vendor + same amount + dates within N days,
     but a different number (could be a re-numbered resend)          -> HOLD
"""
from __future__ import annotations

from datetime import date

from .. import db
from ..config import rules
from ..normalize import format_inr, invoice_number_key
from .base import RunContext, StageOutput, rule

STAGE = "duplicates"


def _fmt(l: dict) -> str:
    d = date.fromisoformat(l["invoice_date"]).strftime("%d %b %Y") if l.get("invoice_date") else "undated"
    return f"'{l['invoice_number']}' ({d}, {format_inr(l['total'])})"


def run(ctx: RunContext) -> StageOutput:
    cfg = rules()
    d_cfg = cfg["duplicates"]
    out = []
    with db.session() as conn:
        ledger = db.rows(conn, "SELECT * FROM invoice_ledger")
    ctx.log(f"Comparing against {len(ledger)} invoices in the ledger…")

    # 1. exact file
    same_file = [l for l in ledger if l.get("file_hash") and l["file_hash"] == ctx.file_hash]
    out.append(rule("not_exact_file_duplicate", "Not the exact same file as a booked invoice", STAGE, not same_file,
                    "This file's fingerprint has not been seen before." if not same_file else
                    f"This exact file was already processed and approved as invoice {_fmt(same_file[0])}.",
                    "Do not pay again. Tell the sender this invoice is already being processed."))

    if not ctx.extraction.get("fields"):
        for rid, t in (("invoice_number_unique", "Invoice number not already booked"),
                       ("no_lookalike_invoice", "No look-alike invoice")):
            out.append(rule(rid, t, STAGE, None, "Skipped: no extracted data."))
        return StageOutput(summary="Only the file fingerprint could be checked", rules=out)

    vendor_id = ctx.vendor["vendor_id"] if ctx.vendor else None
    inv_no, total, inv_date = ctx.val("invoice_number"), ctx.val("total"), ctx.val("invoice_date")
    key = invoice_number_key(inv_no)
    mine = [l for l in ledger if l["vendor_id"] == vendor_id] if vendor_id else []
    details = {"normalised_invoice_number": key, "ledger_size": len(ledger),
               "vendor_invoices_in_ledger": len(mine), "matches": []}

    # 2. same invoice number (normalised)
    if not inv_no:
        out.append(rule("invoice_number_unique", "Invoice number not already booked", STAGE, None,
                        "No invoice number on the invoice, so it can't be compared."))
    elif not vendor_id:
        out.append(rule("invoice_number_unique", "Invoice number not already booked", STAGE, None,
                        "Vendor not identified, so its invoice history can't be checked."))
    else:
        hits = [l for l in mine if l["invoice_number_key"] == key]
        details["matches"] += [{**h, "match": "invoice number"} for h in hits]
        if hits:
            h = hits[0]
            same_text = h["invoice_number"] == inv_no
            detail = (f"Invoice number '{inv_no}' was already booked as {_fmt(h)}"
                      + ("." if same_text else
                         f": the same number once formatting is ignored (both normalise to '{key}')."))
        else:
            detail = f"No invoice from this vendor with number '{inv_no}' (normalised '{key}') in the ledger."
        out.append(rule("invoice_number_unique", "Invoice number not already booked", STAGE, not hits, detail,
                        "Do not pay. This invoice has already been booked; reply to the vendor with the "
                        "original booking reference."))

    # 3. look-alike: same vendor + same amount + close dates, different number
    if not vendor_id or total is None:
        out.append(rule("no_lookalike_invoice", "No look-alike invoice", STAGE, None,
                        "Vendor or total unknown, so look-alikes can't be checked."))
    else:
        window = d_cfg["lookalike_window_days"]
        alike = []
        for l in mine:
            if key and l["invoice_number_key"] == key:
                continue  # already reported above
            if abs(l["total"] - total) > d_cfg["lookalike_amount_tolerance_inr"]:
                continue
            if inv_date and l["invoice_date"]:
                gap = abs((date.fromisoformat(inv_date) - date.fromisoformat(l["invoice_date"])).days)
                if gap > window:
                    continue
                alike.append({**l, "days_apart": gap})
            else:
                alike.append({**l, "days_apart": None})
        details["matches"] += [{**a, "match": "look-alike"} for a in alike]
        if alike:
            a = alike[0]
            when = f"{a['days_apart']} days apart" if a["days_apart"] is not None else "date unknown"
            detail = (f"Same vendor and same amount ({format_inr(total)}) as already-booked invoice {_fmt(a)}, "
                      f"{when}, but a different invoice number. Could be a re-numbered resend.")
        else:
            detail = (f"No other invoice from this vendor for {format_inr(total)} within {window} days.")
        out.append(rule("no_lookalike_invoice", "No look-alike invoice", STAGE, not alike, detail,
                        "Compare both invoices side by side (items, delivery dates) before paying."))

    found = [r for r in out if r.outcome == "fail"]
    summary = "No duplicates found" if not found else f"{len(found)} duplicate signal(s) found"
    return StageOutput(summary=summary, details=details, rules=out)
