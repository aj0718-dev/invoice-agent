"""
Stage 5 - PO MATCH
Find the purchase order this invoice bills against, then check the amount
against what's LEFT on that PO (split billing).

  * PO number on the invoice -> clean it up and look it up
  * no PO number              -> score each of the vendor's open POs on
                                 amount fit, item fit and date fit, and use the
                                 best one only if confidence is high enough
  * remaining balance = PO value - invoices already approved against it
  * invoice may exceed the remaining balance by the LOWER of
    tolerance_pct% and tolerance_max_inr (config/rules.yaml)
"""
from __future__ import annotations

from datetime import date

from rapidfuzz import fuzz

from .. import db
from ..config import rules
from ..normalize import format_inr, po_number_key
from .base import RunContext, StageOutput, rule

STAGE = "po_match"


def _amount_fit(invoice_total: float, target: float) -> float:
    """1.0 = exact, falls to 0 at 10% difference."""
    if not target:
        return 0.0
    return max(0.0, 1 - abs(invoice_total - target) / target / 0.10)


def _item_fit(inv_items: list[dict], po_lines: list[dict]) -> float:
    """Average of 'how well each invoice line matches its closest PO line' (0-1)."""
    descs = [it.get("description") for it in inv_items if it.get("description")]
    if not descs or not po_lines:
        return 0.5  # nothing to compare: neutral
    best = [max(fuzz.token_set_ratio(d.lower(), pl["description"].lower()) for pl in po_lines) / 100
            for d in descs]
    return sum(best) / len(best)


def infer_po(conn, vendor_id: str, total: float | None, items: list[dict], inv_date: str | None) -> dict:
    """Score the vendor's open POs. Returns {'candidates': [...], 'best': {...}|None, 'confidence': float}."""
    cfg = rules()["po_matching"]
    w = cfg["inference_weights"]
    pos = db.rows(conn, "SELECT * FROM purchase_orders WHERE vendor_id=? AND status='open'", (vendor_id,))
    cands = []
    for po in pos:
        lines = db.rows(conn, "SELECT * FROM po_lines WHERE po_number=? ORDER BY line_no", (po["po_number"],))
        invoiced = db.po_invoiced_amount(conn, po["po_number"])
        remaining = round(po["total"] - invoiced, 2)
        if remaining <= 0:
            continue
        a = max(_amount_fit(total, remaining), _amount_fit(total, po["total"])) if total else 0.0
        i = _item_fit(items, lines)
        if inv_date:
            d = 1.0 if date.fromisoformat(po["po_date"]) <= date.fromisoformat(inv_date) else 0.0
        else:
            d = 0.5
        score = w["amount"] * a + w["items"] * i + w["date"] * d
        cands.append({"po_number": po["po_number"], "description": po["description"], "po_date": po["po_date"],
                      "po_total": po["total"], "remaining": remaining,
                      "amount_fit": round(a, 2), "item_fit": round(i, 2), "date_fit": round(d, 2),
                      "score": round(score, 3)})
    cands.sort(key=lambda c: c["score"], reverse=True)
    if not cands:
        return {"candidates": [], "best": None, "confidence": 0.0, "margin": None}
    best = cands[0]
    margin = best["score"] - cands[1]["score"] if len(cands) > 1 else 1.0
    # A close runner-up means we can't really tell which PO it is -> reduce confidence.
    factor = min(1.0, 0.5 + margin / (2 * cfg["ambiguity_margin"]))
    conf = round(best["score"] * factor, 3)
    return {"candidates": cands, "best": best, "confidence": conf, "margin": round(margin, 3)}


def run(ctx: RunContext) -> StageOutput:
    cfg = rules()["po_matching"]
    if not ctx.extraction.get("fields"):
        return StageOutput(summary="Skipped: no extracted data", status="skipped",
                           rules=[rule("po_identified", "Matching PO found", STAGE, None, "Skipped.")])

    quoted = ctx.val("po_number")
    total = ctx.val("total")
    vendor = ctx.vendor
    out, details = [], {"po_number_on_invoice": quoted}
    po = None

    with db.session() as conn:
        # ---------- 1. identify the PO ----------
        if quoted:
            key = po_number_key(quoted)
            ctx.log(f"Looking up PO '{quoted}' (normalised key {key}) in the PO register…")
            po = next((p for p in db.rows(conn, "SELECT * FROM purchase_orders") if po_number_key(p["po_number"]) == key), None)
            details["method"] = "quoted"
            out.append(rule("po_identified", "Matching PO found", STAGE, po is not None,
                            f"PO {po['po_number']} found in the PO register." if po else
                            f"PO '{quoted}' does not exist in the PO register.",
                            "Ask the requesting department or vendor for the correct PO number."))
        elif not vendor:
            details["method"] = "none"
            out.append(rule("po_identified", "Matching PO found", STAGE, False,
                            "No PO number on the invoice, and the vendor is unknown, so the PO can't be inferred.",
                            "Ask the vendor for the PO number."))
        else:
            ctx.log(f"No PO number on the invoice: scoring {vendor['legal_name']}'s open POs…")
            inf = infer_po(conn, vendor["vendor_id"], total, ctx.extraction.get("line_items") or [],
                           ctx.val("invoice_date"))
            details.update(method="inferred", inference=inf, inference_min_confidence=cfg["inference_min_confidence"])
            for c in inf["candidates"][:4]:
                ctx.log(f"  {c['po_number']}: amount {c['amount_fit']:.2f} · items {c['item_fit']:.2f} · "
                        f"date {c['date_fit']:.0f} → score {c['score']:.2f}")
            if not inf["best"]:
                out.append(rule("po_identified", "Matching PO found", STAGE, False,
                                "No PO number on the invoice, and the vendor has no open POs with a balance left.",
                                "Ask the vendor which PO this is for; a PO may need to be raised."))
            elif inf["confidence"] >= cfg["inference_min_confidence"]:
                po = db.row(conn, "SELECT * FROM purchase_orders WHERE po_number=?", (inf["best"]["po_number"],))
                out.append(rule("po_identified", "Matching PO found", STAGE, True,
                                f"No PO number on the invoice. Inferred {po['po_number']} "
                                f"('{po['description']}') with {inf['confidence']:.0%} confidence "
                                f"(amount fit {inf['best']['amount_fit']:.0%}, item fit {inf['best']['item_fit']:.0%}).",
                                note=True))
            else:
                runner = inf["candidates"][1] if len(inf["candidates"]) > 1 else None
                why = (f"{runner['po_number']} fits almost as well (score {runner['score']:.2f} vs "
                       f"{inf['best']['score']:.2f})" if runner and inf["margin"] < cfg["ambiguity_margin"]
                       else "the fit is weak")
                out.append(rule("po_identified", "Matching PO found", STAGE, False,
                                f"No PO number on the invoice. Best guess is {inf['best']['po_number']} but only "
                                f"{inf['confidence']:.0%} confident (needs {cfg['inference_min_confidence']:.0%}): {why}.",
                                "Ask the vendor for the PO number, or pick the right PO from the candidates shown."))

        if not po:
            for rid, title in (("po_belongs_to_vendor", "PO belongs to this vendor"), ("po_open", "PO is open"),
                               ("within_po_balance", "Amount within PO's remaining balance")):
                out.append(rule(rid, title, STAGE, None, "Skipped: no PO identified."))
            return StageOutput(summary="No PO confirmed" if quoted or details.get("method") == "none"
                               else "PO could not be inferred confidently", details=details, rules=out)

        # ---------- 2. PO sanity ----------
        lines = db.rows(conn, "SELECT * FROM po_lines WHERE po_number=? ORDER BY line_no", (po["po_number"],))
        ledger = db.rows(conn, "SELECT invoice_number, invoice_date, total, source FROM invoice_ledger "
                               "WHERE po_number=? ORDER BY invoice_date", (po["po_number"],))
        invoiced = round(sum(l["total"] for l in ledger), 2)

    owner = po["vendor_id"]
    if vendor:
        out.append(rule("po_belongs_to_vendor", "PO belongs to this vendor", STAGE, owner == vendor["vendor_id"],
                        f"{po['po_number']} was raised on {vendor['legal_name']}." if owner == vendor["vendor_id"] else
                        f"{po['po_number']} was raised on a different vendor ({owner}), not {vendor['legal_name']}.",
                        "Confirm the PO number with the vendor; they may have quoted another company's PO."))
    else:
        out.append(rule("po_belongs_to_vendor", "PO belongs to this vendor", STAGE, None,
                        "Vendor not identified, so ownership can't be checked."))
    out.append(rule("po_open", "PO is open", STAGE, po["status"] == "open",
                    f"PO status: {po['status']}.",
                    f"The PO is {po['status']}. Check with {po['department']} whether this purchase is still valid."))

    # ---------- 3. amount vs remaining balance ----------
    remaining = round(po["total"] - invoiced, 2)
    balance = {"po_total": po["total"], "already_invoiced": invoiced, "previous_invoices": ledger,
               "remaining_before": remaining, "this_invoice": total}
    if total is None:
        out.append(rule("within_po_balance", "Amount within PO's remaining balance", STAGE, None,
                        "No invoice total to compare."))
    else:
        over = round(total - remaining, 2)
        allowed = round(min(max(remaining, 0) * cfg["tolerance_pct"] / 100, cfg["tolerance_max_inr"]), 2)
        pct = (over / remaining * 100) if remaining > 0 else None
        balance.update(over_by=over, over_pct=None if pct is None else round(pct, 2), tolerance_inr=allowed,
                       remaining_after=round(remaining - total, 2))
        split = f" ({format_inr(invoiced)} already invoiced against it)" if invoiced else ""
        base = f"PO value {format_inr(po['total'])}{split}, so {format_inr(remaining)} remains."
        tol_txt = f"tolerance is the lower of {cfg['tolerance_pct']:g}% and {format_inr(cfg['tolerance_max_inr'], False)} = {format_inr(allowed)}"
        if over <= rules()["validation"]["rounding_tolerance_inr"]:
            left = remaining - total
            out.append(rule("within_po_balance", "Amount within PO's remaining balance", STAGE, True,
                            f"{base} Invoice of {format_inr(total)} fits"
                            + (f"; {format_inr(left)} will remain open on the PO." if left > 1 else
                               "; the PO is now fully billed.")))
        elif over <= allowed:
            out.append(rule("within_po_balance", "Amount within PO's remaining balance", STAGE, True,
                            f"{base} Invoice of {format_inr(total)} is {format_inr(over)} ({pct:.1f}%) over, "
                            f"which is within tolerance ({tol_txt}).", note=True))
        else:
            pct_txt = f" ({pct:.1f}%)" if pct is not None else ""
            out.append(rule("within_po_balance", "Amount within PO's remaining balance", STAGE, False,
                            f"{base} Invoice of {format_inr(total)} is {format_inr(over)}{pct_txt} over: "
                            f"beyond tolerance ({tol_txt}).",
                            f"Ask {po['department']} (PO owner) to approve a PO amendment for {format_inr(over)}, "
                            f"or ask the vendor for a credit note."))

    details.update(po={k: po[k] for k in ("po_number", "vendor_id", "po_date", "description", "department",
                                          "status", "subtotal", "tax_rate_pct", "total")},
                   po_lines=lines, balance=balance)
    ctx.po = {**details["po"], "remaining_before": remaining, "method": details["method"]}
    verb = "Inferred" if details["method"] == "inferred" else "Matched"
    return StageOutput(summary=f"{verb} {po['po_number']}: {format_inr(remaining)} remaining before this invoice",
                       details=details, rules=out)
