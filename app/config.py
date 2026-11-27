"""
Loads settings:
  * paths (where data, samples and config live)
  * secrets from the environment / .env file (the Gemini API key)
  * business rules from config/rules.yaml, checked for mistakes on load
"""
from __future__ import annotations

import os
import threading
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config" / "rules.yaml"
SEED_DIR = ROOT / "data" / "seed"
RUNTIME_DIR = Path(os.environ.get("RUNTIME_DIR", ROOT / "data" / "runtime"))
UPLOAD_DIR = RUNTIME_DIR / "uploads"
DB_FILE = RUNTIME_DIR / "app.db"
SAMPLES_DIR = ROOT / "samples"
FRONTEND_DIST = ROOT / "frontend" / "dist"

load_dotenv(ROOT / ".env")

SEVERITIES = {"REJECT", "HOLD", "WARN"}

# Every rule the pipeline can produce. The config must give each a severity.
KNOWN_RULES = {
    "file_readable", "extraction_succeeded", "required_fields_confident",
    "all_fields_confident", "values_found_in_document", "required_fields_present",
    "line_math", "lines_sum_to_subtotal", "totals_add_up", "gst_rate_standard",
    "invoice_date_valid", "gstin_format_valid", "currency_allowed",
    "vendor_approved", "vendor_match_certain", "vendor_active",
    "gstin_matches_vendor_master", "po_identified", "po_belongs_to_vendor",
    "po_open", "within_po_balance", "not_exact_file_duplicate",
    "invoice_number_unique", "no_lookalike_invoice",
}


class ConfigError(ValueError):
    pass


def _check(cond: bool, msg: str):
    if not cond:
        raise ConfigError(f"config/rules.yaml: {msg}")


def _validate(cfg: dict) -> dict:
    for section in ("ai", "ingest", "extraction", "validation", "vendor_matching",
                    "po_matching", "duplicates", "severity"):
        _check(isinstance(cfg.get(section), dict), f"missing section '{section}'")

    ex = cfg["extraction"]
    _check(0 <= ex["low_confidence_threshold"] <= 1, "low_confidence_threshold must be 0-1")
    _check(0 <= ex["required_field_min_confidence"] <= 1, "required_field_min_confidence must be 0-1")
    _check(isinstance(ex["required_fields"], list), "required_fields must be a list")

    vm = cfg["vendor_matching"]
    _check(0 < vm["probable_match_score"] <= vm["auto_match_score"] <= 100,
           "need 0 < probable_match_score <= auto_match_score <= 100")

    po = cfg["po_matching"]
    _check(po["tolerance_pct"] >= 0, "tolerance_pct must be >= 0")
    _check(po["tolerance_max_inr"] >= 0, "tolerance_max_inr must be >= 0")
    _check(0 <= po["inference_min_confidence"] <= 1, "inference_min_confidence must be 0-1")
    w = po["inference_weights"]
    _check(abs(sum(w.values()) - 1.0) < 1e-6, "inference_weights must add up to 1.0")

    sev = cfg["severity"]
    missing = KNOWN_RULES - set(sev)
    _check(not missing, f"severity missing for rules: {sorted(missing)}")
    unknown = set(sev) - KNOWN_RULES
    _check(not unknown, f"unknown rules in severity: {sorted(unknown)}")
    bad = {k: v for k, v in sev.items() if str(v).upper() not in SEVERITIES}
    _check(not bad, f"severity must be REJECT/HOLD/WARN, got {bad}")
    cfg["severity"] = {k: str(v).upper() for k, v in sev.items()}
    return cfg


_lock = threading.Lock()
_rules: dict | None = None


def load_rules() -> dict:
    """(Re)load config/rules.yaml. Raises ConfigError if something is invalid."""
    global _rules
    with open(CONFIG_FILE, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg = _validate(cfg)
    with _lock:
        _rules = cfg
    return cfg


def rules() -> dict:
    if _rules is None:
        return load_rules()
    return _rules


def today():
    """Today's date. APP_TODAY=YYYY-MM-DD pins it (used by tests so results don't drift)."""
    from datetime import date
    pinned = os.environ.get("APP_TODAY")
    return date.fromisoformat(pinned) if pinned else date.today()


def gemini_api_key() -> str | None:
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or None


def gemini_model() -> str:
    return os.environ.get("GEMINI_MODEL") or rules()["ai"]["model"]
