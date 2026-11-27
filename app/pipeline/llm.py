"""
The ONLY file that talks to the AI (Google Gemini).

Two jobs, both "reading/writing", never deciding:
  1. extract_invoice(...)  - read an invoice (text or page images) into fields
  2. write_explanation(...) - turn the rule results into a friendly paragraph

Switching AI provider later means changing just this file.
"""
from __future__ import annotations

import json
import os
import time
from typing import Optional

from pydantic import BaseModel, Field

from ..config import gemini_api_key, gemini_model, rules

_client = None


def available() -> bool:
    """True if an API key is set (and the AI hasn't been switched off with AI_DISABLED=1)."""
    if os.environ.get("AI_DISABLED") == "1":
        return False
    return bool(gemini_api_key())


def _get_client():
    global _client
    if _client is None:
        from google import genai
        from google.genai import types
        timeout_ms = int(rules()["ai"]["request_timeout_seconds"] * 1000)
        _client = genai.Client(api_key=gemini_api_key(),
                               http_options=types.HttpOptions(timeout=timeout_ms))
    return _client


# ------------------------------------------------------------ the schema --
# The AI must answer in exactly this shape (structured output). Every field
# carries a confidence and the text it was read from.

class TextField(BaseModel):
    value: Optional[str] = Field(None, description="Value exactly as printed, or null if not on the invoice.")
    confidence: float = Field(..., description="0-1: how sure you are this value is printed on the invoice and read correctly. 0 if missing.")
    source_text: Optional[str] = Field(None, description="The exact characters on the page this value came from.")


class NumberField(BaseModel):
    value: Optional[float] = Field(None, description="Plain number, no commas or currency symbols. null if not printed.")
    confidence: float
    source_text: Optional[str] = None


class BoolField(BaseModel):
    value: Optional[bool] = None
    confidence: float
    source_text: Optional[str] = None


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
    prices_include_tax: BoolField = Field(..., description="true if the invoice states prices/rates are inclusive of GST/tax.")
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
8. Indian dates are day-first: 05/11/2026 is 5 November 2026."""


def extract_invoice(*, text: str | None = None, images: list[bytes] | None = None) -> tuple[dict, dict]:
    """Ask Gemini to read the invoice. Returns (fields_dict, meta).

    Pass `text` for text PDFs or `images` (PNG bytes per page) for scans.
    """
    from google.genai import types

    client = _get_client()
    parts: list = []
    if images:
        for img in images:
            parts.append(types.Part.from_bytes(data=img, mime_type="image/png"))
        parts.append("Above: page image(s) of a scanned vendor invoice. Extract the fields.")
    else:
        parts.append("Invoice text (extracted from a PDF, layout preserved):\n\n<<<\n"
                     + (text or "") + "\n>>>\n\nExtract the fields.")

    model = gemini_model()
    t0 = time.perf_counter()
    resp = client.models.generate_content(
        model=model,
        contents=parts,
        config=types.GenerateContentConfig(
            system_instruction=EXTRACTION_INSTRUCTIONS,
            response_mime_type="application/json",
            response_schema=InvoiceExtraction,
        ),
    )
    elapsed = time.perf_counter() - t0
    parsed = resp.parsed
    if isinstance(parsed, BaseModel):
        data = parsed.model_dump()
    else:
        data = InvoiceExtraction.model_validate(json.loads(resp.text)).model_dump()
    usage = getattr(resp, "usage_metadata", None)
    meta = {
        "model": model,
        "seconds": round(elapsed, 2),
        "input_tokens": getattr(usage, "prompt_token_count", None),
        "output_tokens": getattr(usage, "candidates_token_count", None),
    }
    return data, meta


# --------------------------------------------------------- explanation --

class Explanation(BaseModel):
    decision_echo: str = Field(..., description="Repeat the decision you were given, exactly: APPROVE, HOLD or REJECT.")
    explanation: str = Field(..., description="2-4 plain-English sentences for an accounts-payable clerk.")


EXPLAIN_INSTRUCTIONS = """You write short, plain-English explanations of invoice decisions for an accounts-payable team.
The decision has ALREADY been made by fixed business rules. You must not change, question or soften it.
Explain in 2-4 sentences: what the decision is, the main reason(s), and (for HOLD/REJECT) what the reviewer should do.
Use the facts given (amounts in Indian rupees with Indian digit grouping, e.g. Rs 1,18,000). Do not invent facts.
No markdown, no bullet points."""


def write_explanation(facts: dict) -> str | None:
    """Ask Gemini to phrase the explanation. Returns None if its answer can't be trusted."""
    from google.genai import types

    client = _get_client()
    resp = client.models.generate_content(
        model=gemini_model(),
        contents=["Decision facts (JSON):\n" + json.dumps(facts, indent=1, default=str)],
        config=types.GenerateContentConfig(
            system_instruction=EXPLAIN_INSTRUCTIONS,
            response_mime_type="application/json",
            response_schema=Explanation,
        ),
    )
    parsed = resp.parsed
    out = parsed if isinstance(parsed, Explanation) else Explanation.model_validate(json.loads(resp.text))
    # Safety check: the AI must echo the decision it was given.
    if out.decision_echo.strip().upper() != facts["decision"]:
        return None
    return out.explanation.strip()
