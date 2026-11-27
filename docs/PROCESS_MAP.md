# Process Map: Invoice → Decision

> **Status:** draft for review. No code has been written yet. Once this map is approved, the build follows it stage by stage.

## The one-paragraph version

A vendor invoice (PDF) goes in. The system **reads** it, **checks** it against the company's records (approved vendors, purchase orders, past invoices), and gives one of three answers: **APPROVE**, **HOLD FOR REVIEW** or **REJECT**. It also says exactly why, and what a person should do next. Every step shows up live on screen as it runs, and every run is saved to a dashboard.

**The key design rule:** the AI only **reads** the invoice. It never decides. The decision comes from fixed, written-down rules in code, so the same invoice always gets the same answer and every answer can be explained line by line.

---

## Flowchart

```mermaid
flowchart TD
    IN([Invoice PDF<br/>uploaded or picked from samples]) --> S1

    S1["1 · INGEST<br/>Save file, fingerprint it,<br/>text PDF or scanned image?"]
    S1 -->|text PDF| S2T["2 · EXTRACT (text)<br/>pdfplumber pulls the text →<br/>Gemini maps it to fields"]
    S1 -->|scanned image| S2V["2 · EXTRACT (vision)<br/>Pages → images →<br/>Gemini vision reads fields"]
    S1 -->|unreadable / not a PDF| HOLD

    S2T --> G["Grounding check<br/>every number & ID must appear<br/>in the source text, or it is flagged"]
    G --> S3
    S2V --> S3

    S3["3 · VALIDATE<br/>Required fields present?<br/>Lines add up? Subtotal + GST = total?<br/>Date sensible? GSTIN format OK?"]
    S3 --> S4

    S4["4 · VENDOR CHECK<br/>Fuzzy-match name + GSTIN<br/>against approved vendor list"]
    S4 --> S5

    S5{"5 · PO MATCH<br/>PO number on invoice?"}
    S5 -->|yes| S5A["Look up PO by number"]
    S5 -->|no| S5B["Infer PO from vendor +<br/>amount + line items<br/>→ confidence score"]
    S5A --> S5C
    S5B --> S5C["Compare invoice amount with PO's<br/>REMAINING balance<br/>(PO value − already invoiced)<br/>and tolerance"]
    S5C --> S6

    S6["6 · DUPLICATE CHECK<br/>Same file? Same vendor + invoice no.<br/>(after normalising INV-001 = INV001)?<br/>Same vendor + amount + close dates?"]
    S6 --> S7

    S7{"7 · DECISION<br/>rule engine, no AI"}
    S7 -->|any REJECT-level rule failed| REJ([REJECT])
    S7 -->|else any HOLD-level rule failed| HOLD([HOLD FOR REVIEW])
    S7 -->|all passed, warnings allowed| APP([APPROVE])

    APP --> POST["Post to invoice ledger<br/>(PO balance goes down)"]
    APP --> OUT
    HOLD --> OUT
    REJ --> OUT
    POST --> OUT
    OUT["Decision card + plain-English reason +<br/>rules passed/failed + next action<br/>→ saved to Dashboard"]
```

---

## Stage by stage, in plain English

Each stage ends as **Passed** (green), **Warning** (amber: worth noting, does not block) or **Failed** (red: affects the decision). A stage that can't run because an earlier one failed is shown as **Skipped**, with the reason.

**The pipeline does not stop at the first problem.** It runs every stage it can, so the reviewer sees *all* the issues in one go instead of fixing one, re-running, and finding the next.

### 1 · Ingest
- **Input:** the PDF file.
- **What happens:** save the file and take a fingerprint of it (a SHA-256 hash, which is a unique code for the exact file). Count the pages. Try to read text from each page. If a page has almost no readable text (under ~50 characters), treat the PDF as a **scanned image**.
- **Output:** file type (text / scanned), page count, fingerprint, page preview images for the UI.
- **Can fail if:** the file isn't a valid PDF, is password-protected or is empty → **HOLD** ("ask the vendor to resend a readable copy").

### 2 · Extract
- **Input:** the PDF's text (text PDFs) or page images (scanned PDFs).
- **What happens:**
  - *Text PDF:* `pdfplumber` pulls out the raw text. Gemini turns that text into a fixed set of fields (listed below). The output must follow a strict JSON shape, so it can't ramble or add extra fields.
  - *Scanned PDF:* each page becomes an image, and Gemini's vision reads the same fields from the picture.
  - Every field comes back with a **confidence score (0–1)** and the **snippet of text it came from**.
  - **Missing means missing.** If a field isn't on the invoice, it comes back empty and flagged. Gemini is told explicitly never to guess or fill gaps.
- **Grounding check (text PDFs only):** for every number and ID Gemini returns (invoice no., PO no., GSTIN, amounts), the code checks that it really appears in the PDF's text. If it doesn't, confidence is cut and the field is flagged. This is the safety net against the AI misreading or inventing a value.
- **Fields extracted:** vendor name, vendor GSTIN (tax ID), invoice number, invoice date, PO number, currency, line items (description, qty, unit price, amount), subtotal, tax (CGST / SGST / IGST, or a single GST line), whether prices are tax-inclusive, and total.
- **Fallback:** if the AI service is down or no API key is set, text PDFs go through a simpler rule-based reader (pattern matching), clearly marked "offline mode, lower confidence". Scanned PDFs can't be read without the AI, so they go to **HOLD**.

### 3 · Validate (does the invoice make sense on its own?)
| Check | Pass condition | If it fails |
|---|---|---|
| Required fields | vendor name, invoice no., invoice date and total are all present | HOLD: "request a corrected invoice" |
| Low-confidence fields | every key field has confidence ≥ 0.70 | Warning, or HOLD if it's a required field below 0.50 |
| Line maths | qty × unit price = line amount (to within ₹1) | Warning |
| Lines → subtotal | sum of lines = subtotal (to within ₹1) | HOLD |
| Subtotal + tax = total | to within ₹1. For tax-inclusive invoices, sum of lines = total | HOLD |
| GST rate sanity | the tax rate works out to a standard GST slab (0/5/12/18/28%) | Warning |
| Date | parseable, not in the future, not older than 180 days | HOLD |
| GSTIN format | 15 characters in the official pattern (if present) | Warning |
| Currency | INR (configurable list) | HOLD |

### 4 · Vendor check (do we know this supplier?)
- Clean up the name first: lowercase it, strip punctuation, and expand common short forms (`Pvt` → `private`, `Ltd` → `limited`, `&` → `and`). Then compare it with every approved vendor using fuzzy matching (the `rapidfuzz` library, which scores how similar two strings are from 0 to 100).
  - "Acme Supplies Pvt. Ltd." → "acme supplies private limited" → matches "ACME Supplies Private Limited" at about 100.
- **GSTIN is the strongest signal.** If the invoice's GSTIN exactly matches a vendor on file, that's a match even if the name is written differently.
- Outcomes:
  - Score ≥ 90 (or exact GSTIN match) → **Passed**
  - 75–89 → **Warning**: "probable match: please confirm"
  - < 75 → **Failed**: vendor not approved → **REJECT**
  - Name matches but GSTIN is *different* from the one on file → **HOLD**: "possible fraud or changed registration, so verify with the vendor before paying"
  - Vendor is on the list but marked *blocked* → **REJECT**

### 5 · PO match (what did we agree to buy, and how much is left?)
- **PO number on the invoice:** clean it up (`po 4500-0012` → `PO45000012`) and look it up.
  - Not found → HOLD. Belongs to a different vendor → HOLD. PO is closed or cancelled → HOLD.
- **No PO number:** look at all of this vendor's open POs and score each one:
  - **Amount fit:** how close the invoice total is to the PO's remaining balance (or its full value)
  - **Item fit:** how closely the invoice's line descriptions match the PO's line items (fuzzy match)
  - **Date fit:** the PO was raised before the invoice date
  - **Confidence** = how well the best PO fits, reduced if a second PO fits almost as well (because then we can't really tell which one it is).
  - Confidence ≥ 0.80 → use the inferred PO, continue, and show "PO inferred at 92% confidence"
  - Below 0.80 → **HOLD**, showing the top candidates so the reviewer can pick one.
- **Amount check (split billing):**
  `Remaining balance = PO value − sum of invoices already approved against this PO`
  - Invoice total ≤ remaining → **Passed**
  - Over by no more than **2% of remaining or ₹5,000, whichever is lower** → **Passed with a note** ("1.5% over: within tolerance")
  - Over by more → **HOLD**, showing the exact overage in ₹ and %.

### 6 · Duplicate check (have we already paid this?)
Compared against the invoice ledger (seeded history + every invoice this system has approved).
| Check | Rule | Result |
|---|---|---|
| Exact same file | same fingerprint as a previously processed file | REJECT |
| Same invoice number | same vendor + same invoice number *after normalising* (`INV/2026/042`, `INV-2026-42` and `inv 2026 0042` all become `INV202642`: split into letter and number groups, drop leading zeros, join) | REJECT |
| Look-alike | same vendor + same total (±₹1) + invoice dates within 30 days, but a different number | HOLD: "possible duplicate of INV-…, compare before paying" |

### 7 · Decision (rules, not AI)
- Every check above produces a rule result: `{rule, passed/failed, severity, detail, next action}`.
- Each rule's **severity** (does failing it mean REJECT, HOLD or just a warning?) is set in **one config file** (`config/rules.yaml`), along with all thresholds.
- Logic, in priority order:
  1. Any failed rule with severity **REJECT** → **REJECT**
  2. Otherwise, any failed rule with severity **HOLD** → **HOLD FOR REVIEW**
  3. Otherwise → **APPROVE** (warnings are listed as notes)
- **Output:** the decision, a plain-English explanation, the full list of rules passed and failed, and for HOLD/REJECT a checklist of what the reviewer needs to do.
- **Explanation text:** a template always produces a correct, factual explanation. If the AI is available it rewrites that into friendlier prose. It is given the decision as fixed and cannot change it. If its text contradicts the decision, the template version is used instead.
- **After APPROVE:** the invoice is posted to the ledger, so the PO's remaining balance goes down and later duplicate checks can see it. (A "Reset demo data" button restores the original seed data.)

---

## What the screen shows

| Screen | What's on it |
|---|---|
| **New Run** | Drag-and-drop upload, plus cards for the prepared sample invoices (each says what it tests) |
| **Live Run** | A vertical list of the 7 stages, each going pending → running → passed/warning/failed and expanding for detail. The invoice preview sits alongside. Updates are pushed live from the server (Server-Sent Events). The decision card appears at the end. |
| **Dashboard** | Summary tiles (total runs, % approved / on hold / rejected), a filterable table of every run (time, vendor, invoice no., amount, decision, processing time). Clicking a row reopens that run's full detail. |
| **Reference data** *(small extra)* | The approved vendors, POs with live remaining balances, the invoice ledger and the current rule settings, so you can show "the balance went down after that approval" in the demo |

---

## Test invoices to build (fake but realistic Indian data, INR + GST)

| # | Sample | What it tests | Expected |
|---|---|---|---|
| 1 | Happy path | Clean text PDF, PO present, exact match | **APPROVE** |
| 2a | Split PO: fits | 2nd invoice on a PO that's already partly billed, within remaining balance | **APPROVE** |
| 2b | Split PO: over | Same PO, but exceeds the remaining balance | **HOLD** (overage shown) |
| 3a | Near-match 1.5% | Total 1.5% over PO, within tolerance | **APPROVE** with note |
| 3b | Near-match 8% | Total 8% over PO | **HOLD** |
| 4 | Disguised duplicate | Copy of a ledger invoice with a reformatted number and date format | **REJECT** |
| 5a | Scanned, no PO: clear | Image-only PDF (rotated, noisy), no PO no., vendor has one PO that fits | **APPROVE** (PO inferred, high confidence) |
| 5b | Scanned, no PO: ambiguous | Image-only PDF, vendor has two similar monthly POs | **HOLD** (low confidence, candidates shown) |
| 6 | Unapproved vendor | Vendor not on the list | **REJECT** |
| *7* | *Missing fields (proposed extra)* | *No invoice number, no date* | ***HOLD*** |
| *8* | *Tax-inclusive (proposed extra)* | *GST embedded in prices instead of shown separately* | ***APPROVE*** |
| *9* | *GSTIN mismatch (proposed extra)* | *Approved vendor's name, but a different GSTIN* | ***HOLD*** (possible fraud) |

Items 7–9 come straight from the messy cases in the brief ("tax embedded or separated", "no invoice number, no date"). They reuse the same pipeline, so they cost little extra. They'll be added only after 1–6 are solid.

---

## What is deliberately *not* in scope (see LIMITATIONS later)
- **3-way match** (invoice vs PO vs goods-received note). This is a 2-way match only.
- Reading invoices straight from an email inbox (upload stands in for that).
- Multi-currency conversion, and posting to a real ERP.
- A full human-review workflow (assign, comment, override). The HOLD output tells a human what to do, but there's no review queue yet.
