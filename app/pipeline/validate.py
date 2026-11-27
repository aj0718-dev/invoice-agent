"""
Stage 3 - VALIDATE
Does the invoice make sense on its own, before we compare it with anything?
Required fields present, the arithmetic adds up, the date is sensible, the
GSTIN is well-formed, the GST rate and type are plausible.
"""
from __future__ import annotations

from datetime import date

from ..config import rules, today
from ..normalize import GST_STATE_CODES, format_inr, gstin_problems
from .base import RunContext, StageOutput, rule

STAGE = "validate"


def run(ctx: RunContext) -> StageOutput:
    cfg = rules()
    v_cfg = cfg["validation"]
    tol = v_cfg["rounding_tolerance_inr"]
    if not ctx.extraction.get("fields"):
        return StageOutput(summary="Skipped: no extracted data to check", status="skipped",
                           rules=[rule("required_fields_present", "Required fields present", STAGE, None,
                                       "Skipped because nothing could be extracted.")])

    F = ctx.extraction["fields"]
    val = lambda n: F[n]["value"]  # noqa: E731
    items = ctx.extraction.get("line_items") or []
    out = []
    calc: dict = {}

    # 1. required fields
    missing = [F[n]["label"] for n in cfg["extraction"]["required_fields"] if val(n) is None]
    out.append(rule("required_fields_present", "Required fields present", STAGE, not missing,
                    "Vendor name, invoice number, invoice date and total are all present." if not missing else
                    f"Missing from the invoice: {', '.join(missing)}.",
                    f"Ask the vendor for a corrected invoice that shows: {', '.join(missing)}."))

    # 2. each line: qty x unit price = amount
    priced = [it for it in items if None not in (it.get("quantity"), it.get("unit_price"), it.get("amount"))]
    bad_lines = [f"line {i + 1} ({it['quantity']:g} × {format_inr(it['unit_price'])} ≠ {format_inr(it['amount'])})"
                 for i, it in enumerate(priced)
                 if abs(it["quantity"] * it["unit_price"] - it["amount"]) > tol]
    out.append(rule("line_math", "Each line: quantity × price = amount", STAGE,
                    None if not priced else not bad_lines,
                    "No itemised lines with quantity and price to check." if not priced else
                    f"All {len(priced)} line(s) multiply out correctly." if not bad_lines else
                    f"Lines that don't multiply out: {'; '.join(bad_lines)}.",
                    "Check the line amounts against the vendor's quotation/PO prices."))

    # 3. lines add up to the subtotal (or to the total, for tax-inclusive invoices)
    inclusive = bool(val("prices_include_tax"))
    line_sum = round(sum(it["amount"] for it in items if it.get("amount") is not None), 2) if items else None
    calc["sum_of_lines"] = line_sum
    sub, tax, total = val("subtotal"), val("tax_total"), val("total")
    if line_sum is None:
        out.append(rule("lines_sum_to_subtotal", "Line items add up", STAGE, None,
                        "Invoice has no itemised amounts (bundled billing), so there's nothing to add up."))
    else:
        target_name, target = ("subtotal", sub) if sub is not None else (("total", total) if inclusive else (None, None))
        if target is None:
            out.append(rule("lines_sum_to_subtotal", "Line items add up", STAGE, None,
                            "No subtotal printed to compare the lines against (checked against the total below)."))
        else:
            diff = round(line_sum - target, 2)
            calc["lines_vs_" + target_name] = diff
            out.append(rule("lines_sum_to_subtotal", "Line items add up", STAGE, abs(diff) <= tol,
                            f"Lines add up to {format_inr(line_sum)}, matching the {target_name} of {format_inr(target)}."
                            if abs(diff) <= tol else
                            f"Lines add up to {format_inr(line_sum)} but the {target_name} says {format_inr(target)} "
                            f"(difference {format_inr(diff)}).",
                            "Ask the vendor to correct the arithmetic, or check for a missing/extra line."))

    # 4. subtotal + tax = total
    if total is None:
        out.append(rule("totals_add_up", "Subtotal + GST = total", STAGE, None, "No total to check."))
    elif inclusive and tax is None:
        base = line_sum if line_sum is not None else sub
        ok = base is not None and abs(base - total) <= tol
        out.append(rule("totals_add_up", "Subtotal + GST = total", STAGE, None if base is None else ok,
                        "Prices include GST (no separate tax lines); the lines add up to the total of "
                        f"{format_inr(total)}." if ok else
                        f"Prices include GST, but the lines ({format_inr(base)}) don't add up to the total ({format_inr(total)}).",
                        "Ask the vendor to correct the totals."))
    else:
        base = sub if sub is not None else line_sum
        if base is None:
            out.append(rule("totals_add_up", "Subtotal + GST = total", STAGE, None,
                            "Neither a subtotal nor line amounts are available."))
        else:
            expected = round(base + (tax or 0.0), 2)
            diff = round(total - expected, 2)
            calc["expected_total"], calc["total_difference"] = expected, diff
            out.append(rule("totals_add_up", "Subtotal + GST = total", STAGE, abs(diff) <= tol,
                            f"{format_inr(base)} + GST {format_inr(tax or 0)} = {format_inr(expected)}, matching the total."
                            if abs(diff) <= tol else
                            f"{format_inr(base)} + GST {format_inr(tax or 0)} = {format_inr(expected)}, but the invoice total "
                            f"says {format_inr(total)} (difference {format_inr(diff)}).",
                            "Ask the vendor to correct the totals."))

    # 5. GST rate is a standard slab, and the GST type fits the vendor's state
    problems, notes = [], []
    if inclusive and tax is None:
        notes.append("GST is included in the prices, so the rate can't be checked separately.")
    elif sub and tax is not None:
        rate = round(tax / sub * 100, 2)
        calc["effective_gst_rate_pct"] = rate
        nearest = min(v_cfg["standard_gst_rates_pct"], key=lambda r: abs(r - rate))
        if abs(nearest - rate) > v_cfg["gst_rate_tolerance_pct"]:
            problems.append(f"effective GST rate is {rate}%, not a standard slab")
        else:
            notes.append(f"Effective GST rate {rate:g}% (standard slab).")
    cg, sg, ig = val("cgst"), val("sgst"), val("igst")
    if cg is not None and sg is not None and abs(cg - sg) > tol:
        problems.append("CGST and SGST should be equal")
    if ig and (cg or sg):
        problems.append("invoice charges both IGST and CGST/SGST")
    vendor_state = (val("vendor_gstin") or "")[:2]
    our_state = cfg["company"]["gstin"][:2]
    if vendor_state.isdigit() and (ig or cg or sg):
        inter = vendor_state != our_state
        vs = GST_STATE_CODES.get(vendor_state, f"state {vendor_state}")
        if inter and (cg or sg) and not ig:
            problems.append(f"vendor is in {vs} (inter-state), so IGST is expected, not CGST+SGST")
        elif not inter and ig:
            problems.append(f"vendor is in the same state ({vs}), so CGST+SGST is expected, not IGST")
        else:
            notes.append(f"GST type fits an {'inter' if inter else 'intra'}-state supply ({vs} → "
                         f"{GST_STATE_CODES.get(our_state, our_state)}).")
    out.append(rule("gst_rate_standard", "GST rate and type look right", STAGE,
                    None if not (problems or notes) else not problems,
                    " ".join(notes) if not problems else "Unusual GST: " + "; ".join(problems) + ".",
                    "Confirm the GST treatment with the tax team before paying."))

    # 6. invoice date
    d = val("invoice_date")
    if d is None:
        out.append(rule("invoice_date_valid", "Invoice date is valid", STAGE, None, "No invoice date to check."))
    else:
        try:
            dd = date.fromisoformat(d)
        except ValueError:
            dd = None
        now = today()
        if dd is None:
            out.append(rule("invoice_date_valid", "Invoice date is valid", STAGE, False,
                            f"The date '{F['invoice_date']['source'] or d}' could not be understood.",
                            "Confirm the invoice date with the vendor."))
        elif dd > now:
            out.append(rule("invoice_date_valid", "Invoice date is valid", STAGE, False,
                            f"Invoice is dated {dd:%d %b %Y}, which is in the future.",
                            "Confirm the date with the vendor; future-dated invoices aren't accepted."))
        else:
            age = (now - dd).days
            calc["invoice_age_days"] = age
            ok = age <= v_cfg["max_invoice_age_days"]
            out.append(rule("invoice_date_valid", "Invoice date is valid", STAGE, ok,
                            f"Dated {dd:%d %b %Y} ({age} days ago)." if ok else
                            f"Dated {dd:%d %b %Y}: {age} days old, beyond the {v_cfg['max_invoice_age_days']}-day limit.",
                            "Check whether this old invoice was already settled before paying."))

    # 7. GSTIN format
    g = val("vendor_gstin")
    probs = gstin_problems(g)
    out.append(rule("gstin_format_valid", "Vendor GSTIN is well-formed", STAGE, not probs,
                    f"GSTIN {g} is valid (format and check digit)." if not probs else
                    ("No GSTIN printed on the invoice." if probs == ["missing"] else f"GSTIN {g} {probs[0]}."),
                    "Ask the vendor to confirm their GSTIN."))

    # 8. currency
    cur = val("currency")
    allowed = v_cfg["allowed_currencies"]
    if cur is None:
        out.append(rule("currency_allowed", "Currency accepted", STAGE, True,
                        f"No currency printed; assumed {allowed[0]}.", note=True))
    else:
        out.append(rule("currency_allowed", "Currency accepted", STAGE, cur in allowed,
                        f"Currency {cur}." if cur in allowed else f"Currency {cur} is not accepted ({', '.join(allowed)} only).",
                        "Route to treasury for foreign-currency handling."))

    passed = sum(1 for r in out if r.outcome == "pass")
    checked = sum(1 for r in out if r.outcome != "skipped")
    return StageOutput(summary=f"{passed} of {checked} checks passed",
                       details={"calculations": calc}, rules=out)
