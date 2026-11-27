"""
Stage 4 - VENDOR CHECK
Is the seller on our approved vendor list?

Names are cleaned first ("Pvt. Ltd." -> "private limited", "&" -> "and",
punctuation removed) and then compared with every approved vendor using
fuzzy matching (rapidfuzz), which scores similarity from 0 to 100.
The GSTIN (tax ID) is the strongest signal: an exact GSTIN match identifies
the vendor even if the name is written differently. A matching NAME with a
DIFFERENT GSTIN is suspicious (possible impersonation), so it is held.
"""
from __future__ import annotations

from rapidfuzz import fuzz

from .. import db
from ..config import rules
from ..normalize import clean_gstin, company_core, normalize_company
from .base import RunContext, StageOutput, rule

STAGE = "vendor"


def name_score(a: str | None, b: str | None) -> float:
    """0-100 similarity of two company names, after cleaning them up."""
    if not a or not b:
        return 0.0
    full = fuzz.token_sort_ratio(normalize_company(a), normalize_company(b))
    ca, cb = company_core(a), company_core(b)
    core = fuzz.token_sort_ratio(ca, cb) if ca and cb else 0.0
    return round(max(full, core), 1)


def run(ctx: RunContext) -> StageOutput:
    cfg = rules()["vendor_matching"]
    name = ctx.val("vendor_name")
    gstin = clean_gstin(ctx.val("vendor_gstin")) or None
    if not ctx.extraction.get("fields"):
        return StageOutput(summary="Skipped: no extracted data", status="skipped",
                           rules=[rule("vendor_approved", "Vendor is on the approved list", STAGE, None,
                                       "Skipped because nothing could be extracted.")])
    if not name and not gstin:
        return StageOutput(summary="No vendor name or GSTIN on the invoice",
                           rules=[rule("vendor_approved", "Vendor is on the approved list", STAGE, False,
                                       "No vendor name or GSTIN could be read from the invoice.",
                                       "Identify the vendor manually before doing anything else.")])

    with db.session() as conn:
        vendors = db.rows(conn, "SELECT * FROM vendors")
    ctx.log(f"Comparing '{name}' against {len(vendors)} vendors on file…")
    scored = sorted(({**v, "score": name_score(name, v["legal_name"])} for v in vendors),
                    key=lambda v: v["score"], reverse=True)
    by_gstin = next((v for v in scored if gstin and v["gstin"] == gstin), None)
    best = scored[0] if scored else None

    matched, method = None, None
    if by_gstin:
        matched, method = by_gstin, "gstin"
    elif best and best["score"] >= cfg["probable_match_score"]:
        matched, method = best, ("name" if best["score"] >= cfg["auto_match_score"] else "probable_name")

    out = []
    if matched:
        how = ("exact GSTIN match" if method == "gstin" else f"name similarity {matched['score']:.0f}/100")
        out.append(rule("vendor_approved", "Vendor is on the approved list", STAGE, True,
                        f"'{name}' matched approved vendor {matched['vendor_id']} "
                        f"'{matched['legal_name']}' ({how})."))
        if method == "probable_name":
            out.append(rule("vendor_match_certain", "Vendor match is certain", STAGE, False,
                            f"Name similarity is only {matched['score']:.0f}/100 (auto-match needs "
                            f"{cfg['auto_match_score']}), and the GSTIN didn't confirm it.",
                            f"Confirm the invoice is really from {matched['legal_name']}."))
        elif method == "gstin" and matched["score"] < cfg["auto_match_score"]:
            out.append(rule("vendor_match_certain", "Vendor match is certain", STAGE, True,
                            f"Identified by GSTIN; the name on the invoice ('{name}') is written quite "
                            f"differently from the master ('{matched['legal_name']}').", note=True))
        else:
            out.append(rule("vendor_match_certain", "Vendor match is certain", STAGE, True,
                            f"Confident match ({how})."))
        out.append(rule("vendor_active", "Vendor is active (not blocked)", STAGE, matched["status"] == "active",
                        f"Vendor status: {matched['status']}.",
                        "Do not pay a blocked vendor. Check with procurement why the vendor was blocked."))
        if not gstin:
            out.append(rule("gstin_matches_vendor_master", "GSTIN matches vendor master", STAGE, None,
                            "No GSTIN on the invoice to compare."))
        else:
            same = gstin == matched["gstin"]
            out.append(rule("gstin_matches_vendor_master", "GSTIN matches vendor master", STAGE, same,
                            f"Invoice GSTIN {gstin} matches the vendor master." if same else
                            f"Invoice GSTIN {gstin} is DIFFERENT from the GSTIN on file for this vendor "
                            f"({matched['gstin']}). This is a common sign of impersonation or "
                            "bank-detail fraud.",
                            f"Call {matched['legal_name']} on the number on file (not the one on the invoice) "
                            "to confirm the GSTIN and bank details before paying."))
        ctx.vendor = {k: matched[k] for k in ("vendor_id", "legal_name", "gstin", "city", "state",
                                              "category", "status", "payment_terms_days")}
        ctx.vendor.update(match_score=matched["score"], match_method=method)
        summary = f"Matched {matched['legal_name']} ({how})"
    else:
        closest = f"closest is '{best['legal_name']}' at {best['score']:.0f}/100" if best else "no vendors on file"
        out.append(rule("vendor_approved", "Vendor is on the approved list", STAGE, False,
                        f"'{name}' does not match any approved vendor ({closest}; "
                        f"a match needs at least {cfg['probable_match_score']}).",
                        "Do not pay. If this is a genuine new supplier, start vendor onboarding; "
                        "otherwise treat the invoice as suspicious."))
        summary = f"'{name}' is not an approved vendor"

    return StageOutput(summary=summary, details={
        "invoice_vendor_name": name, "invoice_gstin": gstin,
        "normalised_name": normalize_company(name),
        "matched_vendor": ctx.vendor, "match_method": method,
        "thresholds": {"auto_match": cfg["auto_match_score"], "probable_match": cfg["probable_match_score"]},
        "top_candidates": [{"vendor_id": v["vendor_id"], "legal_name": v["legal_name"], "gstin": v["gstin"],
                            "status": v["status"], "score": v["score"]} for v in scored[:4]],
    }, rules=out)
