"""
Stage 2 - EXTRACT
Turn the PDF into structured fields, each with a confidence score.

  text PDF    -> pdfplumber text  -> AI (Gemini) maps it to fields
  scanned PDF -> page images      -> AI vision reads the fields
  no AI available -> text PDFs use the offline pattern reader; scans can't be read

Then the GROUNDING CHECK (text PDFs): every number/ID the AI returned must
literally appear in the PDF text. If it doesn't, its confidence is cut and
it's flagged. This catches the AI misreading or inventing a value.
"""
from __future__ import annotations

import re

import fitz
from rapidfuzz import fuzz

from ..config import gemini_model, rules
from ..normalize import clean_gstin, money_renderings, parse_date, parse_money
from . import extract_offline, llm
from .base import RunContext, StageOutput, rule

STAGE = "extract"

FIELD_LABELS = {
    "vendor_name": "Vendor name", "vendor_gstin": "Vendor GSTIN", "buyer_name": "Bill-to (buyer)",
    "invoice_number": "Invoice number", "invoice_date": "Invoice date", "po_number": "PO number",
    "currency": "Currency", "subtotal": "Subtotal (before tax)", "cgst": "CGST", "sgst": "SGST",
    "igst": "IGST", "tax_total": "Total tax", "total": "Invoice total",
    "prices_include_tax": "Prices include GST?",
}
NUMERIC = {"subtotal", "cgst", "sgst", "igst", "tax_total", "total"}
GROUND_EXACT = {"invoice_number", "po_number", "vendor_gstin"}
DATE_TOKEN = re.compile(extract_offline.DATE)


def _compact(s: str) -> str:
    return re.sub(r"\s+", "", s or "").upper()


def _currency_code(raw: str) -> str:
    """'₹', 'Rs.', 'Rupees', 'inr' -> 'INR'. Other values are upper-cased as-is ('USD')."""
    s = raw.strip()
    if "₹" in s or re.fullmatch(r"(?i)(rs\.?|rupees?|inr|indian rupees?)", s):
        return "INR"
    return s.upper()


def _normalise(raw: dict) -> dict:
    """Clean every field's value into a standard form (numbers, ISO dates, GSTIN...)."""
    fields = {}
    for name in FIELD_LABELS:
        f = dict(raw.get(name) or {})
        val = f.get("value")
        flags: list[str] = []
        if isinstance(val, str):
            val = re.sub(r"\s+", " ", val).strip() or None  # "Acme  Supplies" -> "Acme Supplies"
        if name == "prices_include_tax" and val is False:
            val = None  # only meaningful when the invoice SAYS prices include tax; otherwise "not stated"
        if val is not None:
            if name in NUMERIC:
                val = parse_money(val)
            elif name == "invoice_date":
                d = parse_date(val) or parse_date(f.get("source_text"))
                if d:
                    val = d.isoformat()
                else:
                    flags.append("date could not be understood")
            elif name == "vendor_gstin":
                val = clean_gstin(val)
            elif name == "currency":
                val = _currency_code(str(val))
        conf = float(f.get("confidence") or 0.0) if val is not None else 0.0
        fields[name] = {"label": FIELD_LABELS[name], "value": val, "confidence": round(conf, 2),
                        "source": f.get("source_text"), "grounded": None, "flags": flags}

    # Total tax: if not printed as one figure, add up CGST + SGST + IGST (derived, not invented).
    tax_parts = [fields[k] for k in ("cgst", "sgst", "igst") if fields[k]["value"] is not None]
    if fields["tax_total"]["value"] is None and tax_parts:
        fields["tax_total"].update(
            value=round(sum(p["value"] for p in tax_parts), 2),
            confidence=min(p["confidence"] for p in tax_parts),
            source="calculated: " + " + ".join(p["label"] for p in tax_parts))
        fields["tax_total"]["derived"] = True
    return fields


def _ground(fields: dict, items: list[dict], text: str, cap: float) -> list[str]:
    """Check each extracted value really appears in the PDF text. Returns ungrounded field labels."""
    t = _compact(text)
    flat = re.sub(r"\s+", " ", text).lower()  # headings are often letter-spaced: "SHARMA   ELECTRICALS"
    date_values = {d.isoformat() for d in (parse_date(m) for m in DATE_TOKEN.findall(text)) if d}
    missing = []
    # A total-tax figure that isn't printed but equals the printed CGST+SGST+IGST is a
    # (harmless) calculation, not an invented number: label it "calculated" instead of flagging it.
    parts = [fields[k]["value"] for k in ("cgst", "sgst", "igst") if fields[k]["value"] is not None]
    tt = fields["tax_total"]
    if tt["value"] is not None and parts and not any(r.upper() in t for r in money_renderings(float(tt["value"]))) \
            and abs(sum(parts) - tt["value"]) <= 1.0:
        tt.update(derived=True, source="calculated: CGST + SGST + IGST")
    for name, f in fields.items():
        v = f["value"]
        if v is None or f.get("derived") or name in ("currency", "prices_include_tax"):
            continue
        if name in NUMERIC:
            ok = any(r.upper() in t for r in money_renderings(float(v)))
        elif name in GROUND_EXACT:
            ok = _compact(str(v)) in t
        elif name == "invoice_date":
            ok = v in date_values
        else:  # names: allow small differences in spacing/case
            ok = fuzz.partial_ratio(re.sub(r"\s+", " ", str(v)).lower(), flat) >= 90
        f["grounded"] = ok
        if not ok:
            f["confidence"] = min(f["confidence"], cap)
            f["flags"].append("not found in the PDF text")
            missing.append(f["label"])
    for i, it in enumerate(items, 1):
        if it.get("amount") is not None:
            ok = any(r.upper() in t for r in money_renderings(float(it["amount"])))
            it["grounded"] = ok
            if not ok:
                it["confidence"] = min(it.get("confidence", 0.0), cap)
                missing.append(f"line {i} amount")
    return missing


def _page_images(file_bytes: bytes, dpi: int, max_pages: int = 5) -> list[bytes]:
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    imgs = [doc[i].get_pixmap(dpi=dpi).tobytes("png") for i in range(min(len(doc), max_pages))]
    doc.close()
    return imgs


def run(ctx: RunContext) -> StageOutput:
    cfg = rules()
    ex_cfg = cfg["extraction"]
    if not ctx.ingest.get("readable"):
        return StageOutput(summary="Skipped: the file could not be read", status="skipped",
                           rules=[rule("extraction_succeeded", "Invoice data extracted", STAGE, None,
                                       "Skipped because the file could not be opened.")])

    input_type = ctx.ingest["input_type"]
    text = "\n".join(ctx.ingest["page_texts"])
    ai_ok = llm.available()
    raw, meta, method, notes = None, {}, None, []

    if input_type == "text":
        if ai_ok:
            ctx.log(f"Sending the PDF text to Gemini ({gemini_model()}) to map it into fields…")
            try:
                raw, meta = llm.extract_invoice(text=text, log=ctx.log)
                method = "ai_text"
            except Exception as e:
                notes.append(f"AI reader failed ({e.__class__.__name__}: {str(e)[:160]}). Used the offline reader instead.")
                ctx.log("AI reader failed; falling back to the offline rule-based reader")
        else:
            notes.append("No AI key configured: used the offline rule-based reader.")
        if raw is None:
            ctx.log("Reading fields with the offline pattern-matching reader…")
            raw, method = extract_offline.extract(ctx.ingest["page_texts"]), "offline_rules"
    else:
        if not ai_ok:
            ctx.extraction = {"method": None, "fields": {}, "line_items": []}
            return StageOutput(
                summary="Scanned invoice, but the AI reader is not configured",
                details={"input_type": input_type},
                rules=[rule("extraction_succeeded", "Invoice data extracted", STAGE, False,
                            "This is a scanned image, which needs the AI vision reader, and no AI key is configured.",
                            "Key the invoice in manually, or configure the AI key and re-run.")])
        ctx.log(f"Rendering {ctx.ingest['page_count']} page(s) as images for the AI vision reader…")
        try:
            imgs = _page_images(ctx.file_bytes, cfg["ai"]["page_image_dpi"])
            ctx.log(f"Sending page images to Gemini vision ({gemini_model()})…")
            raw, meta = llm.extract_invoice(images=imgs, log=ctx.log)
            method = "ai_vision"
        except Exception as e:
            ctx.extraction = {"method": None, "fields": {}, "line_items": []}
            return StageOutput(
                summary="The AI vision reader failed on this scanned invoice",
                details={"error": f"{e.__class__.__name__}: {str(e)[:300]}"},
                rules=[rule("extraction_succeeded", "Invoice data extracted", STAGE, False,
                            f"The AI vision reader returned an error: {e.__class__.__name__}.",
                            "Retry later, or key the invoice in manually.")])

    if meta:
        ctx.log(f"AI ({meta.get('model')}) answered in {meta.get('seconds')}s")

    fields = _normalise(raw)
    items = [dict(it) for it in (raw.get("line_items") or [])]
    notes += [n for n in (raw.get("notes") or []) if n]

    ungrounded: list[str] = []
    if input_type == "text":
        ctx.log("Grounding check: confirming each value appears in the PDF text…")
        ungrounded = _ground(fields, items, text, ex_cfg["ungrounded_confidence_cap"])

    ctx.extraction = {"method": method, "fields": fields, "line_items": items, "notes": notes, "meta": meta}

    # ---- rules ----
    method_text = {"ai_text": "AI read the PDF text", "ai_vision": "AI vision read the scanned image",
                   "offline_rules": "offline pattern reader (no AI)"}[method]
    found = [f["label"] for f in fields.values() if f["value"] is not None]
    out_rules = [rule("extraction_succeeded", "Invoice data extracted", STAGE, True,
                      f"{method_text}: {len(found)} fields and {len(items)} line item(s) found.")]

    if input_type == "text":
        out_rules.append(rule(
            "values_found_in_document", "Every extracted value appears in the PDF", STAGE, not ungrounded,
            "All numbers and IDs were found word-for-word in the PDF text." if not ungrounded else
            f"Could not find these in the PDF text: {', '.join(ungrounded)}. Their confidence was lowered.",
            "Compare the flagged values against the original PDF."))
    else:
        out_rules.append(rule("values_found_in_document", "Every extracted value appears in the PDF", STAGE, None,
                              "Scanned image: there's no text layer to cross-check against. The arithmetic "
                              "checks in the next stage act as the safety net."))

    min_req = ex_cfg["required_field_min_confidence"]
    weak_required = [f"{fields[n]['label']} ({fields[n]['confidence']:.0%})" for n in ex_cfg["required_fields"]
                     if n in fields and fields[n]["value"] is not None and fields[n]["confidence"] < min_req]
    out_rules.append(rule(
        "required_fields_confident", "Key fields were read with confidence", STAGE, not weak_required,
        f"All key fields read with at least {min_req:.0%} confidence." if not weak_required else
        f"Low confidence on key field(s): {', '.join(weak_required)}.",
        "Check these values against the original document before processing."))

    low = ex_cfg["low_confidence_threshold"]
    weak = [f"{f['label']} ({f['confidence']:.0%})" for f in fields.values()
            if f["value"] is not None and f["confidence"] < low]
    out_rules.append(rule(
        "all_fields_confident", f"All fields read with ≥{low:.0%} confidence", STAGE, not weak,
        "Every extracted field is above the confidence threshold." if not weak else
        f"Lower-confidence field(s): {', '.join(weak)}.",
        "Glance at these fields on the original."))

    missing = [f["label"] for n, f in fields.items() if f["value"] is None and n in ex_cfg["required_fields"]]
    summary = f"{len(found)} fields, {len(items)} line item(s) via {method_text}"
    if missing:
        summary += f"; missing: {', '.join(missing)}"
    return StageOutput(
        summary=summary,
        details={"method": method, "method_label": method_text, "meta": meta, "fields": fields,
                 "line_items": items, "notes": notes, "ungrounded": ungrounded,
                 "thresholds": {"low_confidence": low, "required_min": min_req}},
        rules=out_rules)
