"""Unit tests for the small building blocks and the rules config."""
import copy

import pytest

from app import config
from app.normalize import (company_core, gstin_problems, invoice_number_key, normalize_company,
                           parse_date, parse_money, po_number_key)
from app.pipeline.vendor import name_score


@pytest.mark.parametrize("a,b", [
    ("INV-001", "INV001"),
    ("DPI/2026/0042", "DPI-2026-42"),
    ("INV/2026/042", "inv 2026 0042"),
])
def test_invoice_numbers_that_differ_only_by_format_match(a, b):
    assert invoice_number_key(a) == invoice_number_key(b)


def test_genuinely_different_invoice_numbers_do_not_match():
    assert invoice_number_key("SE/26-27/0231") != invoice_number_key("SE/26-27/0232")


def test_po_number_cleanup():
    assert po_number_key("po 2026/1001") == po_number_key("PO-2026-1001") == po_number_key("2026-1001")


def test_vendor_names_fuzzy_match():
    assert normalize_company("Acme Supplies Pvt. Ltd.") == "acme supplies private limited"
    assert name_score("Acme Supplies Pvt Ltd", "ACME Supplies Private Limited") >= 95
    assert name_score("Prakash Printing Press", "Prakash Printing Press Pvt Ltd") >= 95
    assert company_core("M/s. Sharma Electricals & Lighting Pvt Ltd") == "sharma electricals lighting"
    assert name_score("Quickfix Facility Solutions", "Greenleaf Facility Services Private Limited") < 75


def test_money_and_dates():
    assert parse_money("₹ 1,18,000.00") == 118000.0
    assert parse_money("Rs. 53,926/-") == 53926.0
    assert parse_date("14.10.2026").isoformat() == "2026-10-14"
    assert parse_date("25 Nov, 2026").isoformat() == "2026-11-25"
    assert parse_date("05/11/2026").isoformat() == "2026-11-05"  # day-first (Indian convention)


def test_gstin_validation():
    assert gstin_problems("29AABCA4521M1ZM") == []
    assert "check digit" in gstin_problems("29AABCA4521M1ZN")[0]
    assert gstin_problems(None) == ["missing"]


def test_currency_symbols_become_inr():
    from app.pipeline.extract import _currency_code
    assert _currency_code("₹") == _currency_code("Rs.") == _currency_code("Rupees") == _currency_code("inr") == "INR"
    assert _currency_code("usd") == "USD"


def test_ai_style_output_is_cleaned_up():
    """Things Gemini actually returned in testing: '₹' as currency, a calculated total tax,
    double spaces in names, and 'prices include tax: false (0%)'."""
    from app.pipeline.extract import _ground, _normalise
    raw = {"vendor_name": {"value": "Acme  Supplies Pvt. Ltd.", "confidence": 1.0},
           "currency": {"value": "₹", "confidence": 1.0},
           "subtotal": {"value": 45700, "confidence": 1.0},
           "cgst": {"value": 4113, "confidence": 1.0}, "sgst": {"value": 4113, "confidence": 1.0},
           "tax_total": {"value": 8226, "confidence": 1.0},
           "total": {"value": 53926, "confidence": 1.0},
           "prices_include_tax": {"value": False, "confidence": 0.0}}
    fields = _normalise(raw)
    text = "Acme  Supplies Pvt. Ltd.  Sub Total 45,700.00 CGST 4,113.00 SGST 4,113.00 Grand Total 53,926.00"
    missing = _ground(fields, [], text, cap=0.3)
    assert fields["vendor_name"]["value"] == "Acme Supplies Pvt. Ltd."
    assert fields["currency"]["value"] == "INR"
    assert fields["prices_include_tax"]["value"] is None
    assert fields["tax_total"].get("derived") and missing == []   # calculated, not "invented"


def test_cut_off_ai_answer_is_retried(monkeypatch):
    """Seen live once: Gemini's answer arrived cut off mid-JSON. The reader must ask again, not give up."""
    from app.pipeline import llm
    good = llm.InvoiceExtraction(
        **{k: {"value": None, "confidence": 0} for k in ("vendor_name", "vendor_gstin", "buyer_name", "invoice_number",
                                                        "invoice_date", "po_number", "currency", "subtotal", "cgst",
                                                        "sgst", "igst", "tax_total", "total", "prices_include_tax")},
        line_items=[]).model_dump_json()
    answers = iter(['{"vendor_name": {"value": "Acme', good])
    monkeypatch.setattr(llm, "_call", lambda body, log=None: (next(answers), {"model": "fake", "attempts": 1}))
    data, meta = llm.extract_invoice(text="anything")
    assert data["line_items"] == [] and meta["attempts"] == 2


def test_config_rejects_bad_severity():
    cfg = copy.deepcopy(config.rules())
    cfg["severity"]["vendor_approved"] = "MAYBE"
    with pytest.raises(config.ConfigError):
        config._validate(cfg)


def test_config_requires_every_rule():
    cfg = copy.deepcopy(config.rules())
    del cfg["severity"]["within_po_balance"]
    with pytest.raises(config.ConfigError):
        config._validate(cfg)
