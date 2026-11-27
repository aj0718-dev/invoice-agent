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
