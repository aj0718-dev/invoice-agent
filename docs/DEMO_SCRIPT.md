# Demo script

**Live link:** https://invoice-agent-ai.onrender.com

This is your script for the 5-minute video and the live interview. The **quoted lines** are what you say (put them in your own words). The rest is what to click and what you should see. Every number below comes from real runs on the live site.

---

## 1. Pre-flight checklist (10 minutes before)

1. **Wake the app.** Open the link 2–3 minutes early. Free hosting sleeps after 15 minutes idle, and the first load takes about a minute.
2. **Check the AI card** at the bottom of the left sidebar. It should say **gemini-3.5-flash-lite** with a **green dot**. Amber means the AI is off (text PDFs would still work through the offline reader; scans would be held).
3. **Start clean:** Dashboard → **Clear history** (top right) → OK. The dashboard is empty and PO balances are back to their starting values.
4. **For the upload demo** (interview only), save one sample PDF to your desktop beforehand. On *Process an invoice*, click the small ↗ icon on sample **08**, then save the PDF that opens.
5. **Browser:** zoom to 90%, close other tabs, hide bookmarks. Turn notifications off.
6. **Know the timing:** a text invoice takes **~6 s** from click to decision, a scan **~12–15 s**. The Extract stage shows a live seconds counter while Gemini reads. The friendlier AI wording of the explanation arrives a few seconds after the decision.

---

## 2. The cases at a glance

| # | Sample card | What it proves | Expected | Open this stage to show it |
|---|---|---|---|---|
| 01 | Happy path | Clean invoice, exact PO match, name written differently | **APPROVE** | Extract (fields + "Found in PDF?"), Vendor check |
| 02b | Split PO: exceeds balance | Split billing: PO already 58% billed, new invoice goes over what's left | **HOLD** | PO match → balance bar |
| 02a | Split PO: fits balance | Same PO, right amount, so PO becomes fully billed | **APPROVE** | PO match |
| 03a | Near-match 1.5% | Small overage within tolerance | **APPROVE** + note | Decision card note |
| 03b | Near-match 8% | Overage beyond tolerance | **HOLD** | PO match |
| 04 | Disguised duplicate | Re-sent invoice, reformatted number and date | **REJECT** | Duplicate check |
| 05a | Scanned, PO inferred | Image-only scan read by AI vision, PO inferred at 100% | **APPROVE** + note | Extract, PO match → inference table |
| 05b | Scanned, two POs fit | Ambiguous: it holds instead of guessing | **HOLD** | PO match → inference table |
| 06 | Unapproved vendor | Unknown supplier, fake PO number | **REJECT** | Vendor check |
| 07 | Missing fields | No invoice number or date | **HOLD** | Validate |
| 08 | GST included in prices | Tax-inclusive invoice | **APPROVE** | Validate |
| 09 | Different GSTIN | Impersonation / bank-change fraud pattern | **HOLD** | Vendor check |

**Order rules:** run **02b before 02a**. 02a uses up the PO, which would make 02b look even worse. Running **01 a second time** gives REJECT (duplicate), and that's a feature to show, not a bug. **Reset demo data** restores PO balances without deleting history.

---

## 3. The 5-minute video

Happy path + 3 edge cases + dashboard. Target times are in brackets. Speak while things run; the app is fast now, so keep your sentences short.

### [0:00–0:35] Intro (on *Process an invoice*)
> "Hi, Team Zamp! I'm Aditya Jaiswal, and I've chosen **problem statement 1: invoice processing, from PDF to decision**. The complete solution is deployed on Render, so everything you'll see is running live on that public link, with real AI calls and nothing pre-recorded.
>
> The job: an accounts-payable clerk opens each vendor invoice, finds the purchase order, checks the numbers and decides whether to pay. My process does that end to end and shows every step. One idea runs through it: **the AI reads, the rules decide.** Gemini reads the PDF and gives each field a confidence score; fixed rules in one config file decide approve, hold or reject. So every decision is consistent and explainable."

Make sure the browser's address bar (showing **invoice-agent-ai.onrender.com**) is visible in the recording while you say the first part. Then point at the **How it works** card (7 stages), then the two boxes **AI reads / Rules decide**.

### [0:35–1:40] Happy path: sample 01
Click **Run** on card **01**. The page switches to the live run; watch the progress bar fill.
> "This is a clean invoice from an approved stationery vendor. First it checks whether the PDF has real text or is a scan: it's text."

When **Extract** finishes (it opens by itself), scroll to the fields table:
> "Gemini pulled out every field: vendor, GSTIN, invoice number, amounts, line items. Each has a confidence score. And this column, *Found in PDF*, is the code double-checking that every number the AI gave really appears in the document. That's the guard against the AI making a number up."

Click **4 · Vendor check**:
> "The invoice says *Acme Supplies Pvt. Ltd.*, our vendor master says *ACME Supplies Private Limited*. A fuzzy match plus an exact tax-ID match says it's the same company."

Scroll up to the green decision card:
> "PO-2026-1001 matches exactly, it's not a duplicate, so it's **approved**, posted to the ledger, and the PO is now fully billed. Every one of the 24 checks is listed, and the explanation text is reworded by AI, but the rules engine made the decision."

### [1:40–2:20] Edge case: split PO over balance (02b)
Click **New run** (top of sidebar) → **Run** on card **02b**.
> "This vendor already billed part of this PO. The new invoice adds wiring work that was never ordered."

Click **5 · PO match** and point at the bar:
> "PO value 4.13 lakh, 2.4 lakh already invoiced, so 1.73 lakh is left. This invoice is 47,200 rupees over, 27%, way beyond our 2% tolerance. So it's **held**, and the next step tells the reviewer exactly who to ask: the Facilities team for a PO amendment, or the vendor for a credit note."

### [2:20–3:00] Edge case: disguised duplicate (04)
Run card **04**.
> "This one is sneaky. It's an invoice we already booked last month, re-sent with the number written differently, a different date format and a new template. Notice the PO check actually *passes*: the amount fits what's left on the PO. Only the duplicate check catches it."

Click **6 · Duplicate check**:
> "Both numbers clean up to the same key, DPI202642. **Rejected**, so we don't pay twice."

### [3:00–3:55] Edge case: scanned invoice, no PO number (05b)
Run card **05b**. It takes ~12 s; the counter runs on Extract.
> "This is a scanned image: no text at all, slightly tilted and noisy. So the page goes to Gemini's vision model. And there's no PO number on it."

Click **5 · PO match**, point at the inference table:
> "So the system scores the vendor's open POs on amount, items and date, and finds two identical monthly housekeeping POs, October and November. They score the same, so confidence is only 47%. Instead of guessing, it **holds** the invoice and shows the reviewer both candidates."

*(If you have spare seconds: run **05a**. It's the same situation but only one PO fits, so it's inferred at 100% and **approved** with a note.)*

### [3:55–4:45] Dashboard and rules
Click **Dashboard** in the sidebar.
> "Every run lands here: approval rate, value on hold, a chart of decisions over time, and the full history. I can filter by decision, and any row reopens the full run with every step."

Click the **On hold** tab, then a row; come back. Then sidebar → **Rules (config)**:
> "And this is the whole rulebook: tolerance, fuzzy-match thresholds, duplicate window, and whether each rule rejects, holds or just warns. A finance manager can read it, and changing policy doesn't need a developer."

### [4:45–5:00] Close
> "So: real PDFs in, including scans, a decision out with the reason and the next step for a human, and every step visible. AI where reading is hard, rules where decisions need to be consistent."

---

## 4. The live interview (15–20 minutes)

Open with the same introduction as the video:
> "Hi, Team Zamp! I'm Aditya Jaiswal, and I've chosen problem statement 1: invoice processing, from PDF to decision."

Then the one-line idea ("the AI reads, the rules decide") and straight into **01**. After that, let them pick, or follow this order. Each block says what to run, what to open, and the line that lands it.

1. **01 Happy path → APPROVE.** Walk all 7 stages as in the video. Then sidebar → **Purchase orders**: PO-2026-1001 now shows **100% billed**.
   > "The ledger is live: approvals reduce the PO balance, and that's what makes split billing and duplicate detection work across invoices."
2. **01 again → REJECT.** Run the same card a second time.
   > "Same file, same invoice number: caught as a duplicate."
3. **02b → HOLD, then 02a → APPROVE.** The split-billing pair. After 02a: "PO-2026-1002 is now fully billed."
4. **03a → APPROVE with a note, 03b → HOLD.**
   > "1.5% over is within the lower of 2% or ₹5,000, so it's approved, with a note saying so. 8% over is held. Both thresholds are one line in the config."
5. **04 → REJECT.** The disguised duplicate.
6. **05a → APPROVE, 05b → HOLD.** Scans plus PO inference. Open the inference table on both and compare 100% vs 47%.
7. **09 → HOLD.** Click **Vendor check**:
   > "Name and amount look perfect, but the GSTIN doesn't match our vendor master, and the invoice says 'our bank account has changed'. That's the classic payment-fraud pattern, so the next step says to call the vendor on the number we have on file."
8. **06 → REJECT** and **07 → HOLD**, if they ask about unknown vendors or missing data.
   > "Missing values are never invented. It asks for a corrected invoice instead."
9. **Upload a real PDF.** Drag the PDF you saved (or any invoice) onto **Upload an invoice**.
   > "Same pipeline for any PDF, not just my samples."

   If it contained personal data, click **Delete run** afterwards: it removes the file from the server.
10. **Dashboard** to finish: the KPI cards and chart now reflect everything you just ran. Hover a bar for the breakdown.

**If they ask "what if you change a rule?"** (only on a local copy, since the live site's config can't be edited in place): set `tolerance_pct: 10` and `tolerance_max_inr: 20000` in `config/rules.yaml`, then **Rules (config) → Reload rules**. Re-run **03b**: it now APPROVES with a note. Change it back afterwards. On the live site, just show the **Rules (config)** page and explain.

---

## 5. If something goes wrong

| What you see | What it means | What to do / say |
|---|---|---|
| Page takes ~1 minute to load | Free hosting was asleep | Wait; it's normal. Open the link earlier next time. |
| AI card is amber / "offline reader" chip on a run | Gemini didn't answer | Text invoices still get the right decision (offline reader). *"This is the fallback I built for exactly this case."* Avoid scans until it's back. |
| A run shows "Gemini … retrying" in the log | Gemini was busy and the app retried | Nothing; it recovers on its own. |
| Dashboard is empty in the interview | App restarted (free hosting resets data) | Run 3–4 samples first, then show the dashboard. |
| A sample gives a different result than this table | State from earlier runs (e.g. 02a before 02b, or 01 run twice) | **Dashboard → Reset demo data**, then run it again. |
| Live site is down entirely | Hosting problem | Run locally: `python -m uvicorn app.main:app --port 8000` in the project folder, then open http://localhost:8000. |

---

## 6. Likely questions, with short answers

**Why doesn't the AI make the decision?**
Finance decisions must be consistent (same invoice → same answer), explainable (point at the rule) and auditable. An LLM's yes/no can vary and can't be fully explained. Reading messy documents is what AI is good at; applying policy is what rules are good at. So the AI only reads, and you can see on screen that the decision appears *before* the AI rewords the explanation.

**What if the AI extracts a wrong number?**
Three layers. (1) Every field has a confidence score, and low confidence on a key field means HOLD. (2) The grounding check: every number and ID must literally appear in the PDF text, or its confidence is cut and it's flagged. (3) Arithmetic: lines must add up to the subtotal and subtotal + GST to the total, and the total is matched against the PO. A misread almost always breaks one of these, and the invoice is held rather than wrongly approved. Also, the AI's answer must match a strict format; once it came back cut off, the app rejected it and asked again.

**And for scanned invoices, where there's no text to check against?**
Then layers 1 and 3 apply: the confidence score, the arithmetic and the PO match. It's the one place I'd add more, e.g. reading the image twice and comparing, or OCR as a second opinion.

**How does the vendor fuzzy matching work? Couldn't it match the wrong vendor?**
Names are cleaned (lower-case, "Pvt" → "private", "&" → "and", punctuation removed), then compared with a similarity score from 0–100. 90+ is a match; 75–89 is "probable", which adds a warning; under 75 is unknown → reject. The GSTIN is the tie-breaker: it's unique, so an exact GSTIN match wins, and a matching name with a *different* GSTIN is held as possible fraud (sample 09).

**How is the PO inferred when the number is missing?**
Each of the vendor's open POs is scored: 50% how close the amount is to the remaining balance, 40% how well the line descriptions match, 10% whether the PO was raised before the invoice. If a second PO scores almost as well, confidence is cut, because we genuinely can't tell. Below 80% → HOLD, with the candidates shown.

**Why 2% tolerance? Why "or ₹5,000, whichever is lower"?**
2% absorbs rounding, freight and small price changes without bothering anyone. The ₹5,000 cap stops 2% of a very large PO from becoming a large unchecked overage. Both are in the config file, so finance can set their own policy.

**Why is a look-alike invoice HOLD but a same-number invoice REJECT?**
The same number from the same vendor is certainly a duplicate. The same amount within 30 days might be a legitimate recurring charge (monthly housekeeping is the same every month), so a person should compare.

**How fast is it, and what does it cost?**
About 2 s for Gemini to read a text invoice and 4 s for a scan; the rule checks take milliseconds. Token counts are shown in the Extract stage. On Flash-Lite that's a tiny fraction of a rupee per invoice, and on this demo it's the free tier.

**How would this scale to 1,000 invoices a month?**
That's about 50 per working day, which is light. For real volume I'd add a job queue with parallel workers, move from SQLite to Postgres and ingest straight from the mailbox. The rules engine itself is instant.

**What's the most important metric?**
The **false-approve rate**: invoices approved that shouldn't have been. That has to be near zero. After that comes the touchless rate (share auto-approved) and the time a reviewer spends per HOLD. The design deliberately leans towards HOLD when unsure.

**What happens if the AI service is down?**
It retries, then tries a second Gemini model. If both fail, text PDFs fall back to an offline pattern-matching reader (clearly labelled), and scanned PDFs are held with a clear reason. The process never crashes and never guesses.

**Why is it hosted in the US?**
Gemini's API refused requests from the first server region ("user location not supported"). The app fell back to the offline reader exactly as designed, and I moved the server to a US region.

**What would you build next?**
A review queue where HOLD decisions are resolved and the corrections feed back in, email inbox ingestion, 3-way match with goods receipts, and ERP integration. See `docs/LIMITATIONS_AND_NEXT_STEPS.md`.

**Isn't sending invoices to an AI provider a privacy risk?**
Invoices are business documents, but they do contain bank details. This demo runs on the **Gemini free tier**, where Google may use inputs to improve its products. That's fine for fake demo invoices, but it's not acceptable for real ones. In production you'd use the paid tier or Vertex AI (no training on your data) or a model hosted in your own cloud, and you could mask bank details before sending. Swapping providers is a one-file change (`llm.py`).

**Why does the UI look like this?**
It follows shadcn/ui's official dashboard template, a familiar pattern for internal tools. The decision colours are a fixed status palette, and colour is never the only signal: every decision also has an icon and a label.

**How did you test it?**
12 sample invoices with expected decisions (`test_cases.md`), across four layouts, including two noisy rotated scans. An automated test runs all of them on a fresh database, plus a split-billing sequence, deletion, and unit tests for the matching logic. I also ran all 12 against the live site with Gemini: 12/12 correct.
