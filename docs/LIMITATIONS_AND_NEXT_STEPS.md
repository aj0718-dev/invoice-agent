# Limitations and next steps

An honest list of what this does **not** do yet, and what I'd build next.

## Known limitations

**Matching and money**
- **2-way match only** (invoice ↔ PO). There's no goods-received check (3-way match), so we can't confirm the goods actually arrived.
- **Totals, not line prices.** The amount check compares the invoice total with the PO's remaining balance. A price increase on one line offset by a lower quantity on another would pass unnoticed. Line-level price variance is the next check to add.
- **INR only.** Other currencies are held, not converted.

**Reading invoices**
- **One invoice per PDF.** A PDF containing several invoices isn't split.
- **The offline reader is a fallback.** It's tuned to common label wording ("Invoice No.", "Bill No.", "Grand Total"...). Unusual layouts need the AI.
- **Scanned invoices have no grounding check.** With no text layer, we rely on the AI's confidence plus the arithmetic checks (lines → subtotal → total), which catch most misreads but not, for example, a misread invoice number.
- **Dates are read day-first** (Indian convention). A US-style `11/05/2026` would be read as 11 May.

**Duplicates and state**
- Duplicates are checked against **approved** invoices in the ledger. Two copies of the same invoice processed at the same moment could both pass before either is posted. A real system would lock per vendor and invoice number.
- A HOLD that a person later resolves isn't fed back into the system: there's no review queue yet.

**Platform**
- No login or user roles. It's a single-tenant demo, and **the live link is public: anyone with it can see the dashboard and uploaded invoices.** Use the sample invoices for demos. If you upload a real one, remove it with **Delete run** or **Dashboard → Clear history** (both delete the PDF from the server).
- SQLite on free hosting: the database resets on redeploy (it re-seeds automatically), and the app sleeps when idle (~30–60 s cold start).
- The "buyer" isn't checked: an invoice addressed to a different company would still be processed.

## What I'd build next (in priority order)

1. **Human review queue with feedback.** HOLD invoices land in a queue. The reviewer approves, rejects or corrects a field, and gives a reason. Corrections become training data: vendor aliases, per-vendor layout hints and rule tuning (e.g. "this vendor always adds freight").
2. **Email inbox ingestion.** Connect the AP mailbox (Gmail/Outlook API), pull PDF attachments automatically and reply to vendors with the "next step" text for missing fields.
3. **3-way match.** Pull goods-received notes from the warehouse system and compare received quantity vs invoiced quantity per line.
4. **ERP integration.** Read POs and vendors live from the ERP (Tally / SAP / Zoho Books) and post approved invoices back, instead of using CSV files.
5. **Bank-detail verification.** The GSTIN-mismatch case usually comes with "please pay our new account". Add a check of bank details against the vendor master, plus a penny-drop verification.
6. **Line-level price variance** against PO unit prices, with its own tolerance.
7. **Measure accuracy.** Build a labelled set of real invoices, track field-level extraction accuracy and the false-approve rate (the metric that matters most), and route cheap/clean invoices to a smaller model and hard scans to a stronger one.
8. **Production hardening:** Postgres, a job queue (so 1,000s of invoices process in parallel), login/roles, an audit-log export and notifications to PO owners when their PO is over-billed.
