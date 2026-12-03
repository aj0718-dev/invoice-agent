# Demo script

## Before you start (every time)

1. Open the app link **2 minutes early**. Free hosting sleeps when idle, and the first load wakes it up.
2. **Dashboard → Reset demo data → "Clear history"**, so the dashboard starts empty and PO balances are back to their starting values.
3. Check the top-right pill says **"AI reader: gemini-…"** (green). If it says "AI off", the scanned samples will be held.
4. Have a second browser tab on **Reference data → Purchase orders**, to show balances changing.
5. Zoom the browser to ~90% so the stepper and document preview both fit.
6. **Know the timing:** the **Extract** stage calls Gemini and takes **~20–35 s** (a seconds counter shows on the stage). Every other stage takes milliseconds. Use that wait to talk; the narration below is written for it.

---

## The 5-minute video

Say it in your own words; the lines below are a guide. Target timings are in brackets.

### 0:00–0:30 · The problem and the idea
> "An AP clerk opens every invoice PDF, finds the PO in a spreadsheet, checks the numbers and decides. It's slow and error-prone. I built a process that does this end to end and shows every step. One principle runs through it: **the AI reads, the rules decide.** Gemini extracts the fields from the PDF, with a confidence score for each. Fixed rules in one config file make the approve/hold/reject decision, so it's consistent and explainable."

Show: the **New run** page (the 7 stage chips and the "AI reads / Rules decide" boxes).

### 0:30–2:00 · Happy path (01)
Click **Run** on *01 Happy path*.
- **Ingest:** "It found real text in the PDF, so it's a text PDF, not a scan."
- **Extract (while the counter runs, ~20–30 s):** "Now Gemini is reading the invoice. It has to return a fixed set of fields, each with a confidence score, and it's told never to fill in something that isn't printed. If Gemini is busy, it retries and then falls back to a second model. If AI is down entirely, a simple offline reader takes over for text PDFs."
- **Extract result** (opens automatically): "Every field, its confidence, and this column: *found in PDF*. The code checks that every number the AI returned really appears in the document. That's the guard against the AI inventing a value."
- **Validate:** "Line items add up, subtotal plus GST equals total, the GSTIN check digit is valid, and CGST+SGST is correct because the vendor is in Karnataka like us."
- **Vendor check:** expand it. "The invoice says 'Acme Supplies Pvt. Ltd.'; our master says 'ACME Supplies Private Limited'. After clean-up they match, and the GSTIN confirms it."
- **PO match:** "PO-2026-1001, nothing billed yet, and the invoice is exactly the PO amount."
- **Duplicate check:** "Not seen before."
- **Decision card:** "APPROVE, with the reason, and it's posted to the ledger, so the PO is now fully billed."

Switch to the **Reference data** tab and refresh: PO-2026-1001 shows **100% billed**.

### 2:00–3:00 · Edge case: disguised duplicate (04)
Run *04 Disguised duplicate*.
> "This is an invoice we already booked last month as DPI/2026/0042. The vendor re-sent it as DPI-2026-42, with the date written differently and a new template. Notice the PO check **passes**: the amount fits the remaining balance. So only the duplicate check saves us."

Expand **Duplicate check**: both numbers normalise to `DPI202642`. → **REJECT**.

### 3:00–4:15 · Edge case: scanned invoice, no PO number (05b, then 05a if time)
Run *05b*.
> "This one is a scan, just an image, with no text at all, so Gemini's vision reads it. It also has no PO number. The system scores the vendor's open POs on amount, items and date… and finds two identical monthly housekeeping POs. It can't tell which one this is, so instead of guessing it holds the invoice and shows both candidates."

Expand **PO match** to show the candidate table and the confidence below 80%. → **HOLD**.
(If time: run *05a*. Same situation but only one PO fits, so it's inferred with high confidence → **APPROVE** with a note.)

### 4:15–5:00 · Dashboard and rules
Open **Dashboard**: tiles (% approved / held / rejected), filters, and click a row to reopen a run.
Open **Reference data → Rules**:
> "Every threshold and every rule's severity lives in this one file: tolerance, fuzzy-match cut-offs, duplicate window. A finance manager can read it, and changing a rule doesn't need a developer."

---

## Live interview: run order (happy path + 4 edge cases)

| Step | Run | Expect | Point to make |
|---|---|---|---|
| 1 | **01** Happy path | APPROVE | Show the extraction table (confidence + found-in-PDF), the fuzzy vendor match, then Reference → PO now 100% billed |
| 2 | **02b** Split PO, over balance | HOLD | Expand PO match: **balance bar**. ₹2,39,540 already billed, ₹1,73,460 left, this invoice ₹47,200 (27%) over. Next step names the PO owner. |
| 3 | **02a** Split PO, fits | APPROVE | Same PO, right amount: PO now fully billed. *(Order matters: 02b first, because 02b isn't posted, it's on hold.)* |
| 4 | **04** Disguised duplicate | REJECT | PO check passes, the duplicate check catches it (normalised number) |
| 5 | **05a / 05b** Scanned, no PO | APPROVE / HOLD | Vision reading + PO inference with confidence; ambiguity → hold rather than guess |
| bonus | **09** GSTIN mismatch | HOLD | Name and amount look perfect, but the tax ID differs from the master. Classic impersonation / "new bank account" fraud. |
| bonus | **01** again | REJECT | Run the happy path a second time: exact-file duplicate + same invoice number |

**Live config change (impressive, ~60 s):**
1. Run **03b** → HOLD (8% over).
2. In `config/rules.yaml` set `tolerance_pct: 10` and `tolerance_max_inr: 20000`, save.
3. Reference data → Rules → **Reload rules**.
4. Run **03b** again → APPROVE with a note.
5. Put the values back and reload. *(Only works when running locally, where you can edit the file.)*

---

## Likely questions, with short answers

**Why doesn't the AI make the decision?**
Finance decisions must be consistent (same invoice → same answer), explainable (point at the rule) and auditable. An LLM's yes/no can vary and can't be fully explained. Reading messy documents is what AI is good at; applying policy is what rules are good at. So the AI only reads.

**What if the AI extracts a wrong number?**
Three layers. (1) Every field has a confidence score, and low confidence on a key field means HOLD. (2) The grounding check: every number and ID must literally appear in the PDF text, or its confidence is cut and it's flagged. (3) Arithmetic: lines must add up to the subtotal and subtotal + GST to the total, and the total is matched against the PO. A misread almost always breaks one of these, and the invoice is held rather than wrongly approved.

**And for scanned invoices, where there's no text to check against?**
Then layers 1 and 3 apply: the confidence score, the arithmetic and the PO match. It's the one place I'd add more, e.g. reading the image twice and comparing, or OCR as a second opinion.

**How does the vendor fuzzy matching work? Couldn't it match the wrong vendor?**
Names are cleaned (lower-case, "Pvt" → "private", "&" → "and", punctuation removed), then compared with a similarity score from 0–100. 90+ is a match; 75–89 is "probable", which adds a warning; under 75 is unknown → reject. The GSTIN is the tie-breaker: it's unique, so an exact GSTIN match wins, and a matching name with a *different* GSTIN is held as possible fraud.

**How is the PO inferred when the number is missing?**
Each of the vendor's open POs is scored: 50% how close the amount is to the remaining balance, 40% how well the line descriptions match, 10% whether the PO was raised before the invoice. If a second PO scores almost as well, confidence is cut, because we genuinely can't tell. Below 80% confidence → HOLD, with the candidates shown.

**Why 2% tolerance? Why "or ₹5,000, whichever is lower"?**
2% absorbs rounding, freight and small price changes without bothering anyone. The ₹5,000 cap stops 2% of a very large PO from becoming a large unchecked overage. Both are in the config file, so finance can set their own policy.

**Why is a look-alike invoice HOLD but a same-number invoice REJECT?**
The same number from the same vendor is certainly a duplicate. The same amount within 30 days might be a legitimate recurring charge (monthly housekeeping is the same every month), so a person should compare.

**How would this scale to 1,000 invoices a month?**
That's about 50 per working day, which is light. Each invoice takes a few seconds, mostly the AI call, and costs well under a rupee to a few rupees in AI usage (token counts are shown in the Extract stage). For real volume I'd add a job queue with parallel workers, move from SQLite to Postgres and ingest straight from the mailbox. The rules engine itself is instant.

**What's the most important metric?**
The **false-approve rate**: invoices approved that shouldn't have been. That has to be near zero. After that comes the touchless rate (share auto-approved) and the time a reviewer spends per HOLD. The design deliberately leans towards HOLD when unsure.

**What happens if the AI service is down?**
Text PDFs fall back to an offline pattern-matching reader (clearly labelled, lower confidence). Scanned PDFs can't be read without the AI, so they're held with a clear reason. The process never crashes and never guesses.

**What would you build next?**
A review queue where HOLD decisions are resolved and the corrections feed back in, email inbox ingestion, 3-way match with goods receipts, and ERP integration. See `docs/LIMITATIONS_AND_NEXT_STEPS.md`.

**Isn't sending invoices to an AI provider a privacy risk?**
Invoices are business documents, but they do contain bank details. This demo runs on the **Gemini free tier**, where Google may use inputs to improve its products. That's fine for fake demo invoices, but it's not acceptable for real ones. In production you'd use the paid tier or Vertex AI (no training on your data) or a model hosted in your own cloud, and you could mask bank details before sending. The design makes swapping providers a one-file change (`llm.py`).

**How did you test it?**
12 sample invoices with expected decisions (`test_cases.md`), across four layouts, including two noisy rotated scans. An automated test runs all of them on a fresh database, plus a multi-step split-billing test and unit tests for the matching logic.
