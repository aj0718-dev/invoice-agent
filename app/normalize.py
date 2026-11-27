"""
Small "clean-up" helpers used by every stage.

Invoices write the same thing in many ways ("Rs. 1,18,000.00" vs "118000",
"Pvt. Ltd." vs "Private Limited", "INV/2026/042" vs "INV-2026-42").
These functions turn each variant into one standard form so the code can
compare like with like.
"""
from __future__ import annotations

import re
from datetime import date, datetime

# ---------------------------------------------------------------- money --

_MONEY_JUNK = re.compile(r"(₹|rs\.?|inr|/-)", re.IGNORECASE)


def parse_money(value) -> float | None:
    """'₹ 1,18,000.00' / 'Rs. 53,926/-' / 53926 -> 118000.0 / 53926.0 / 53926.0"""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = _MONEY_JUNK.sub("", str(value)).replace(",", "").replace(" ", "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def format_inr(amount: float | None, decimals: bool = True) -> str:
    """53926 -> '₹53,926.00' using Indian digit grouping (lakhs/crores)."""
    if amount is None:
        return "—"
    return "₹" + indian_grouping(amount, decimals)


def indian_grouping(amount: float, decimals: bool = True) -> str:
    """118000 -> '1,18,000.00' (Indian style: last 3 digits, then groups of 2)."""
    negative = amount < 0
    amount = abs(amount)
    whole, frac = f"{amount:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    out = whole + (("." + frac) if decimals else "")
    return ("-" if negative else "") + out


def money_renderings(amount: float) -> set[str]:
    """All the ways an amount is commonly printed, for the 'is this number
    really in the PDF?' grounding check."""
    forms = {
        indian_grouping(amount, True),
        indian_grouping(amount, False),
        f"{amount:,.2f}",
        f"{amount:,.0f}",
        f"{amount:.2f}",
        f"{amount:.0f}",
    }
    if amount == int(amount):
        forms.add(str(int(amount)))
    return {f.replace(" ", "") for f in forms}


# ----------------------------------------------------------------- dates --

# Indian invoices are day-first (12/11/2026 = 12 November 2026). See ASSUMPTIONS.
_DATE_FORMATS = [
    "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y",
    "%d-%b-%Y", "%d-%B-%Y", "%d %b %Y", "%d %B %Y", "%d %b, %Y", "%d %B, %Y",
    "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y", "%d-%b-%y", "%d %b %y",
    "%Y/%m/%d",
]


def parse_date(value) -> date | None:
    """Parse the many ways a date is written on Indian invoices."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()
    text = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", text)  # 12th Nov -> 12 Nov
    text = re.sub(r"\s+", " ", text).strip(" .,")
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


# --------------------------------------------------------- company names --

# Common short forms of legal suffixes and words.
_NAME_TOKEN_MAP = {
    "pvt": "private", "pvtltd": "private limited", "prv": "private",
    "ltd": "limited", "ltd.": "limited", "lmt": "limited",
    "co": "company", "corp": "corporation", "inc": "incorporated",
    "intl": "international", "mfg": "manufacturing", "svcs": "services",
    "svc": "services", "tech": "technologies", "&": "and", "n": "and",
}
# Words that describe the legal form, not the business. Ignored in a second
# comparison so "Prakash Printing Press" still matches "Prakash Printing Press Pvt Ltd".
_LEGAL_WORDS = {"private", "limited", "llp", "company", "corporation",
                "incorporated", "the", "india", "and", "m/s", "ms"}


def normalize_company(name: str | None) -> str:
    """'Acme Supplies Pvt. Ltd.' -> 'acme supplies private limited'"""
    if not name:
        return ""
    text = name.lower().replace("&", " and ")
    text = re.sub(r"\bm/s\.?", " ", text)          # "M/s." prefix
    text = re.sub(r"[^a-z0-9 ]+", " ", text)        # drop punctuation
    tokens = [_NAME_TOKEN_MAP.get(t, t) for t in text.split()]
    return " ".join(" ".join(tokens).split())


def company_core(name: str | None) -> str:
    """Normalised name without legal-form words: 'acme supplies'."""
    return " ".join(t for t in normalize_company(name).split() if t not in _LEGAL_WORDS)


# ------------------------------------------------------ document numbers --

def invoice_number_key(value: str | None) -> str:
    """Make invoice numbers comparable regardless of formatting.

    Split into letter/digit groups, drop leading zeros in each digit group,
    and join without separators:
        'INV/2026/042', 'INV-2026-42', 'inv 2026 0042'  ->  'INV202642'
        'INV-001', 'INV001'                              ->  'INV1'
    """
    if not value:
        return ""
    groups = re.findall(r"[A-Za-z]+|\d+", str(value))
    out = []
    for g in groups:
        out.append(g.upper() if g.isalpha() else (g.lstrip("0") or "0"))
    return "".join(out)


def po_number_key(value: str | None) -> str:
    """'po 2026/1001', 'PO-2026-1001', 'P.O. 20261001' -> '20261001'.

    The 'PO' prefix is dropped so a PO quoted without it still matches.
    """
    if not value:
        return ""
    text = re.sub(r"[^A-Za-z0-9]", "", str(value)).upper()
    text = re.sub(r"^(PO|PURCHASEORDER|ORDER)", "", text)
    return text


# ----------------------------------------------------------------- GSTIN --

GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_checksum(first14: str) -> str:
    """Check character of a GSTIN (Luhn mod-36 algorithm)."""
    factor, total = 2, 0
    for ch in reversed(first14.upper()):
        addend = factor * _GSTIN_CHARS.index(ch)
        factor = 1 if factor == 2 else 2
        total += addend // 36 + addend % 36
    return _GSTIN_CHARS[(36 - total % 36) % 36]


def clean_gstin(value: str | None) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", value or "").upper()


def gstin_problems(value: str | None) -> list[str]:
    """Empty list = valid GSTIN. Otherwise a list of what's wrong."""
    g = clean_gstin(value)
    if not g:
        return ["missing"]
    if len(g) != 15:
        return [f"has {len(g)} characters (should be 15)"]
    if not GSTIN_PATTERN.match(g):
        return ["does not follow the GSTIN pattern (state code + PAN + entity + Z + check)"]
    if gstin_checksum(g[:14]) != g[14]:
        return ["check digit is wrong (possible typo or misread)"]
    return []


GST_STATE_CODES = {
    "27": "Maharashtra", "29": "Karnataka", "33": "Tamil Nadu", "36": "Telangana",
    "07": "Delhi", "24": "Gujarat", "32": "Kerala", "19": "West Bengal",
}
