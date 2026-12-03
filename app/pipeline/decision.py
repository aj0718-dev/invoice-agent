"""
Stage 7 - DECISION (rules only, no AI)

    any failed rule with severity REJECT  -> REJECT
    otherwise any failed rule with HOLD   -> HOLD FOR REVIEW
    otherwise                             -> APPROVE (warnings listed as notes)

The explanation is first written by a fixed template (always correct). If
the AI is available it may rephrase it into friendlier prose, but it is told
the decision and must echo it back; if it doesn't, the template is used.

On APPROVE the invoice is posted to the ledger: the PO balance goes down and
later duplicate checks will see it.
"""
from __future__ import annotations

from .. import db
from ..config import rules
from ..normalize import format_inr, invoice_number_key
from . import llm
from .base import RunContext, StageOutput

STAGE = "decision"

# Short phrases for the headline, per rule.
HEADLINE = {
    "file_readable": "file could not be read",
    "extraction_succeeded": "invoice could not be read",
    "required_fields_confident": "key fields read with low confidence",
    "required_fields_present": "required fields missing",
    "lines_sum_to_subtotal": "line items don't add up",
    "totals_add_up": "totals don't add up",
    "invoice_date_valid": "invoice date problem",
    "currency_allowed": "currency not accepted",
    "vendor_approved": "vendor not on the approved list",
    "vendor_active": "vendor is blocked",
    "gstin_matches_vendor_master": "GSTIN differs from vendor master",
    "po_identified": "PO could not be confirmed",
    "po_belongs_to_vendor": "PO belongs to another vendor",
    "po_open": "PO is not open",
    "within_po_balance": "over the PO's remaining balance",
    "not_exact_file_duplicate": "this exact file was already processed",
    "invoice_number_unique": "duplicate of an invoice already booked",
    "no_lookalike_invoice": "possible duplicate invoice",
    # notes (WARN)
    "all_fields_confident": "some fields read with lower confidence",
    "values_found_in_document": "some values not found word-for-word in the PDF",
    "line_math": "a line doesn't multiply out",
    "gst_rate_standard": "unusual GST rate or type",
    "gstin_format_valid": "GSTIN format problem",
    "vendor_match_certain": "vendor match not certain",
    "currency_allowed": "currency assumed",
}
LABEL = {"APPROVE": "Approved", "HOLD": "Held for review", "REJECT": "Rejected"}

# Phrases for checks that PASSED but are worth noting (outcome "warn").
NOTE_PHRASE = {
    "within_po_balance": "slightly over the PO, but within tolerance",
    "po_identified": "PO inferred (no PO number on the invoice)",
    "vendor_match_certain": "vendor identified by GSTIN; name written differently",
    "currency_allowed": "no currency printed; INR assumed",
}


def _note_phrase(r) -> str:
    if r.outcome == "warn":
        return NOTE_PHRASE.get(r.rule, r.title.lower())
    return HEADLINE.get(r.rule, r.title.lower())


def _template(decision: str, ctx: RunContext, blocking: list, notes: list) -> str:
    inv = ctx.val("invoice_number") or "(no number)"
    vendor = ctx.vendor["legal_name"] if ctx.vendor else (ctx.val("vendor_name") or "an unknown vendor")
    total = format_inr(ctx.val("total"))
    po = ctx.po["po_number"] if ctx.po else None
    if decision == "APPROVE":
        txt = (f"Approved. Invoice {inv} from {vendor} for {total} "
               + (f"matches {po}" + (" (PO inferred, no PO number on the invoice)"
                                     if ctx.po.get("method") == "inferred" else "") + " and " if po else "")
               + "passed every blocking check.")
        if notes:
            txt += f" {len(notes)} note{'s' if len(notes) > 1 else ''} for the file: " + \
                   "; ".join(_note_phrase(n) for n in notes) + "."
        return txt
    head = "Rejected" if decision == "REJECT" else "Held for review"
    reasons = "; ".join(HEADLINE.get(r.rule, r.title.lower()) for r in blocking)
    return f"{head}. Invoice {inv} from {vendor} for {total}: {reasons}. Reasons and next steps are below."


def run(ctx: RunContext) -> StageOutput:
    all_rules = ctx.all_rules
    rejects = [r for r in all_rules if r.effect == "REJECT"]
    holds = [r for r in all_rules if r.effect == "HOLD"]
    notes = [r for r in all_rules if r.effect == "WARN"]
    decision = "REJECT" if rejects else "HOLD" if holds else "APPROVE"
    blocking = rejects + holds

    if decision == "APPROVE":
        headline = "Approved" + (f": matches {ctx.po['po_number']}" if ctx.po else "")
        if notes:
            headline += f" ({len(notes)} note{'s' if len(notes) > 1 else ''})"
    else:
        first = blocking[0]
        headline = f"{LABEL[decision]}: {HEADLINE.get(first.rule, first.title.lower())}"
        if len(blocking) > 1:
            headline += f" (+{len(blocking) - 1} more)"

    actions = []
    for r in blocking:
        if r.next_action and r.next_action not in actions:
            actions.append(r.next_action)
    if decision == "APPROVE":
        actions = ["Schedule payment per the vendor's payment terms."] + \
                  [f"Note for the file: {_note_phrase(n)}." for n in notes if n.outcome == "warn"]

    template = _template(decision, ctx, blocking, notes)
    explanation, source = template, "template"
    if rules()["ai"].get("ai_explanation") and llm.available():
        ctx.log("Asking the AI to phrase the explanation (the decision is already fixed)…")
        facts = {
            "decision": decision,
            "invoice": {"number": ctx.val("invoice_number"), "vendor": ctx.vendor["legal_name"] if ctx.vendor
                        else ctx.val("vendor_name"), "total_inr": ctx.val("total"),
                        "po": ctx.po["po_number"] if ctx.po else None,
                        "po_inferred": bool(ctx.po and ctx.po.get("method") == "inferred")},
            "blocking_problems": [{"rule": r.title, "severity": r.severity, "detail": r.detail} for r in blocking],
            "notes": [{"rule": r.title, "detail": r.detail} for r in notes],
            "next_actions": actions,
        }
        try:
            ai_text = llm.write_explanation(facts, log=ctx.log)
            if ai_text:
                explanation, source = ai_text, "ai"
            else:
                ctx.log("AI explanation didn't echo the decision; using the template instead")
        except Exception as e:
            ctx.log(f"AI explanation failed ({e.__class__.__name__}); using the template")

    posted = None
    if decision == "APPROVE" and ctx.vendor:
        with db.write_session() as conn:
            conn.execute(
                "INSERT INTO invoice_ledger (vendor_id, invoice_number, invoice_number_key, invoice_date, po_number,"
                " subtotal, tax, total, status, source, run_id, file_hash, posted_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ctx.vendor["vendor_id"], ctx.val("invoice_number"), invoice_number_key(ctx.val("invoice_number")),
                 ctx.val("invoice_date"), ctx.po["po_number"] if ctx.po else None, ctx.val("subtotal"),
                 ctx.val("tax_total"), ctx.val("total"), "approved", "run", ctx.run_id, ctx.file_hash, db.now_iso()))
            if ctx.po:
                left = round(ctx.po["total"] - db.po_invoiced_amount(conn, ctx.po["po_number"]), 2)
                posted = {"po_number": ctx.po["po_number"], "remaining_after": left}
        if posted:
            left = posted["remaining_after"]
            posted["summary"] = (f"{posted['po_number']} now has {format_inr(left)} remaining" if left > 1 else
                                 f"{posted['po_number']} is now fully billed" +
                                 (f" ({format_inr(-left)} over, within tolerance)" if left < -1 else ""))
        ctx.log("Posted to the invoice ledger" + (f"; {posted['summary']}" if posted else ""))

    counts = {k: sum(1 for r in all_rules if r.outcome == k) for k in ("pass", "warn", "fail", "skipped")}
    ctx.decision = {
        "decision": decision, "label": LABEL[decision], "headline": headline,
        "explanation": explanation, "explanation_source": source, "template_explanation": template,
        "next_actions": actions, "counts": counts,
        "blocking": [r.to_dict() for r in blocking], "notes": [r.to_dict() for r in notes],
        "posted_to_ledger": decision == "APPROVE" and bool(ctx.vendor), "po_after": posted,
        "decided_by": "rules engine (config/rules.yaml)",
    }
    status = {"APPROVE": "passed", "HOLD": "warning", "REJECT": "failed"}[decision]
    return StageOutput(summary=headline, details=ctx.decision, status=status)
