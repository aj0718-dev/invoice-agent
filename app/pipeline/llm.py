"""
The ONLY file that talks to the AI (Google Gemini, via its REST API).

Two jobs, both "reading/writing", never deciding:
  1. extract_invoice(...)   - read an invoice (text or page images) into fields
  2. write_explanation(...) - turn the rule results into a friendly paragraph

Why plain HTTP instead of Google's Python SDK: the current SDK takes ~23 s
just to import on this machine and hung in testing, while the same REST call
answers immediately. It's the same API and the same structured-output feature
(see docs/DECISIONS.md, D20).

Robustness: responses are streamed (keeps long calls alive), transient errors
(dropped connection, 429/500/503 "high demand") are retried, and then a
fallback model is tried. Switching AI provider later means changing this file.
"""
from __future__ import annotations

import base64
import json
import os
import time
from typing import Callable, Optional

import httpx
from pydantic import BaseModel, Field, ValidationError

from ..config import gemini_api_key, gemini_model, rules

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def available() -> bool:
    """True if an API key is set (and the AI hasn't been switched off with AI_DISABLED=1)."""
    if os.environ.get("AI_DISABLED") == "1":
        return False
    return bool(gemini_api_key())


class AIError(RuntimeError):
    pass


# ------------------------------------------------------------ the schema --
# The AI must answer in exactly this shape (structured output). Text fields
# carry the exact characters they were read from; numbers are checked against
# the PDF text by the grounding check instead, which keeps the answer short.

class TextField(BaseModel):
    value: Optional[str] = Field(None, description="Value exactly as printed, or null if not on the invoice.")
    confidence: float = Field(..., description="0-1: how sure you are this value is printed and read correctly. 0 if missing.")
    source_text: Optional[str] = Field(None, description="The exact characters on the page this value came from.")


class NumberField(BaseModel):
    value: Optional[float] = Field(None, description="Plain number, no commas or currency symbols. null if not printed.")
    confidence: float


class BoolField(BaseModel):
    value: Optional[bool] = None
    confidence: float


class LineItem(BaseModel):
    description: str
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    amount: Optional[float] = None
    confidence: float


class InvoiceExtraction(BaseModel):
    vendor_name: TextField = Field(..., description="The SELLER issuing the invoice (not the 'Bill To' buyer).")
    vendor_gstin: TextField = Field(..., description="The seller's 15-character GSTIN.")
    buyer_name: TextField
    invoice_number: TextField
    invoice_date: TextField = Field(..., description="Value converted to YYYY-MM-DD; source_text exactly as printed.")
    po_number: TextField = Field(..., description="Purchase order / order reference, only if explicitly printed. Never use the invoice number.")
    currency: TextField = Field(..., description="3-letter code, e.g. INR, if printed or shown by a currency symbol.")
    line_items: list[LineItem]
    subtotal: NumberField = Field(..., description="Taxable value / sub-total before tax, if printed.")
    cgst: NumberField
    sgst: NumberField
    igst: NumberField
    tax_total: NumberField = Field(..., description="Total tax amount, only if printed as a single figure.")
    total: NumberField = Field(..., description="Final amount payable (grand total).")
    prices_include_tax: BoolField = Field(..., description="true only if the invoice states prices/rates are inclusive of GST/tax.")
    notes: list[str] = Field(default_factory=list, description="Anything unusual: illegible parts, handwritten changes, stamps.")


EXTRACTION_INSTRUCTIONS = """You are a careful accounts-payable data-entry specialist reading one vendor invoice (Indian context: INR, GST).

Extract the fields in the schema. Strict rules:
1. Copy values exactly as printed. NEVER guess, infer, or calculate a value that is not printed on the invoice
   (the only conversion allowed: invoice_date to YYYY-MM-DD, and amounts to plain numbers).
2. If a field is not on the invoice, or is illegible, return value null and confidence 0. Missing is fine; invented is not.
3. confidence = how sure you are the value is printed AND you read it correctly: 1.0 crisp and clear,
   ~0.8 readable but slightly unclear, below 0.5 hard to read.
4. source_text = the exact characters on the page you read it from (for dates, the date as printed).
5. The vendor is the SELLER issuing the invoice, not the buyer in "Bill To"/"Buyer".
6. po_number only if a purchase order / order reference is explicitly printed. Do not reuse the invoice number,
   challan number, quotation number or any other reference.
7. Line items: one entry per printed row; amount is the row amount as printed.
8. Indian dates are day-first: 05/11/2026 is 5 November 2026.
9. Keep notes short; leave the list empty if nothing is unusual."""


# --------------------------------------------------------------- calling --

def _stream_once(model: str, body: dict, timeout_s: float) -> tuple[str, dict]:
    """One streaming call. Returns (answer_text, usage). Raises httpx errors / AIError."""
    chunks, usage, finish = [], {}, None
    with httpx.stream("POST", API.format(model=model), json=body,
                      headers={"x-goog-api-key": gemini_api_key() or ""},
                      timeout=httpx.Timeout(timeout_s, connect=15)) as r:
        if r.status_code != 200:
            detail = r.read().decode("utf-8", "replace")[:300]
            err = AIError(f"Gemini HTTP {r.status_code}: {detail}")
            err.status = r.status_code
            raise err
        for line in r.iter_lines():
            if not line.startswith("data:"):
                continue
            ev = json.loads(line[5:])
            usage = ev.get("usageMetadata", usage)
            cand = (ev.get("candidates") or [{}])[0]
            finish = cand.get("finishReason", finish)
            for p in cand.get("content", {}).get("parts", []):
                if "text" in p and not p.get("thought"):
                    chunks.append(p["text"])
    if finish is None:  # stream ended without Google's "finished" marker: the answer may be cut off
        raise AIError("Gemini's answer ended early (incomplete response)")
    if finish != "STOP":
        raise AIError(f"Gemini stopped early: {finish}")
    return "".join(chunks), usage


def _call(body: dict, log: Callable[[str], None] | None = None) -> tuple[str, dict]:
    """Call Gemini with retries and model fallback. Returns (answer_text, meta)."""
    cfg = rules()["ai"]
    models = [gemini_model()] + [m for m in cfg.get("fallback_models", []) if m != gemini_model()]
    retries = int(cfg.get("max_retries", 2))
    timeout_s = float(cfg["request_timeout_seconds"])
    gen = body.setdefault("generationConfig", {})
    if cfg.get("thinking_level"):
        gen["thinkingConfig"] = {"thinkingLevel": cfg["thinking_level"]}
    say = log or (lambda _m: None)
    last_err: Exception | None = None
    attempts = 0
    for model in models:
        for attempt in range(retries + 1):
            attempts += 1
            t0 = time.perf_counter()
            try:
                text, usage = _stream_once(model, body, timeout_s)
                return text, {"model": model, "seconds": round(time.perf_counter() - t0, 2), "attempts": attempts,
                              "input_tokens": usage.get("promptTokenCount"),
                              "output_tokens": usage.get("candidatesTokenCount")}
            except (httpx.TransportError, AIError) as e:
                last_err = e
                status = getattr(e, "status", None)
                if isinstance(e, AIError) and status is not None and status not in RETRYABLE_STATUS:
                    raise  # e.g. 400 bad request / 403 bad key: retrying won't help
                why = f"HTTP {status} (service busy)" if status else e.__class__.__name__
                if attempt < retries:
                    wait = 2 * (attempt + 1)
                    say(f"Gemini call failed ({why}); retrying in {wait}s…")
                    time.sleep(wait)
        if model != models[-1]:
            say(f"{model} unavailable; trying fallback model {models[models.index(model) + 1]}…")
    raise AIError(f"Gemini unavailable after {attempts} attempt(s): {last_err}")


def extract_invoice(*, text: str | None = None, images: list[bytes] | None = None,
                    log: Callable[[str], None] | None = None) -> tuple[dict, dict]:
    """Ask Gemini to read the invoice. Returns (fields_dict, meta).

    Pass `text` for text PDFs or `images` (PNG bytes per page) for scans.
    """
    parts: list[dict] = []
    if images:
        for img in images:
            parts.append({"inlineData": {"mimeType": "image/png", "data": base64.b64encode(img).decode()}})
        parts.append({"text": "Above: page image(s) of a scanned vendor invoice. Extract the fields."})
    else:
        parts.append({"text": "Invoice text (extracted from a PDF, layout preserved):\n\n<<<\n"
                              + (text or "") + "\n>>>\n\nExtract the fields."})
    body = {
        "systemInstruction": {"parts": [{"text": EXTRACTION_INSTRUCTIONS}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"responseMimeType": "application/json",
                             "responseJsonSchema": InvoiceExtraction.model_json_schema()},
    }
    # The answer must match the schema exactly. A malformed/cut-off answer gets one more try.
    for attempt in (1, 2):
        answer, meta = _call(body, log)
        try:
            data = InvoiceExtraction.model_validate_json(answer).model_dump()
            if attempt == 2:
                meta["attempts"] = meta.get("attempts", 1) + 1
            return data, meta
        except ValidationError:
            if attempt == 2:
                raise
            (log or (lambda _m: None))("Gemini's answer didn't match the required format; asking again…")


# --------------------------------------------------------- explanation --

class Explanation(BaseModel):
    decision_echo: str = Field(..., description="Repeat the decision you were given, exactly: APPROVE, HOLD or REJECT.")
    explanation: str = Field(..., description="2-4 plain-English sentences for an accounts-payable clerk.")


EXPLAIN_INSTRUCTIONS = """You write short, plain-English explanations of invoice decisions for an accounts-payable team.
The decision has ALREADY been made by fixed business rules. You must not change, question or soften it.
Explain in 2-4 sentences: what the decision is, the main reason(s), and (for HOLD/REJECT) what the reviewer should do.
Use the facts given (amounts in Indian rupees with Indian digit grouping, e.g. Rs 1,18,000). Do not invent facts.
No markdown, no bullet points."""


def write_explanation(facts: dict, log: Callable[[str], None] | None = None) -> str | None:
    """Ask Gemini to phrase the explanation. Returns None if its answer can't be trusted."""
    body = {
        "systemInstruction": {"parts": [{"text": EXPLAIN_INSTRUCTIONS}]},
        "contents": [{"role": "user", "parts": [{"text": "Decision facts (JSON):\n" + json.dumps(facts, indent=1, default=str)}]}],
        "generationConfig": {"responseMimeType": "application/json",
                             "responseJsonSchema": Explanation.model_json_schema()},
    }
    answer, _meta = _call(body, log)
    out = Explanation.model_validate_json(answer)
    # Safety check: the AI must echo the decision it was given.
    if out.decision_echo.strip().upper() != facts["decision"]:
        return None
    return out.explanation.strip()
