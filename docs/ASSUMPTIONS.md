# Assumptions

Wherever the brief was unclear, a reasonable assumption was made and written down here, so each one can be explained (or changed) in the interview.

| # | Area | Assumption | Why it's reasonable |
|---|---|---|---|
| A1 | Context | The buyer is a mid-size Indian company. Invoices are in INR with GST (CGST + SGST within a state, IGST across states). | The prompt allows an Indian context, and GST adds realistic tax complexity. |
| A2 | Matching | **2-way match** (invoice ↔ PO), not 3-way (invoice ↔ PO ↔ goods receipt). | The brief only mentions POs. 3-way match is listed as a next step. |
| A3 | Amounts | PO values and the amount check use the **total including GST**. | Indian POs commonly state the total including tax, and comparing totals works the same for invoices that show GST separately and invoices with GST built into the price. |
| A4 | Tolerance | An invoice may exceed the PO's remaining balance by **2% or ₹5,000, whichever is lower**. | "% or flat amount, whichever is lower" is a common AP policy. It stops 2% of a huge PO from becoming a large unchecked overage. Configurable. |
| A5 | Split billing | A PO's remaining balance = PO value − invoices **approved** against it. Invoices on HOLD don't reduce the balance until approved. | Only approved invoices are a real commitment to pay. |
| A6 | Required fields | Vendor name, invoice number, invoice date and total are required. The PO number is *not* required, because it can be inferred. | Without these four, an invoice can't legally be booked or checked for duplicates. |
| A7 | Duplicates | "Close dates" means within **30 days**. Same vendor + same total + within 30 days + different number = *possible* duplicate (HOLD, not REJECT). | A recurring monthly service can legitimately have the same amount each month, so this needs a human eye rather than an automatic reject. |
| A8 | Unapproved vendor | An invoice from a vendor not on the approved list is **REJECTED** (not held). | Paying unapproved vendors is a control failure. The next step is vendor onboarding, which is a separate process. |
| A9 | Ledger | Every APPROVED invoice is posted to the invoice ledger, which updates PO balances and duplicate history. A "Reset demo data" button restores the seed state. | This makes split billing and duplicate detection work across live runs, which is realistic. The reset keeps demos repeatable. |
| A10 | Old invoices | Invoices dated more than 180 days ago are held. | Very old invoices are often stale or already settled. Configurable. |
| A11 | Scanned detection | A page with fewer than ~50 extractable characters is treated as scanned. | Real text PDFs have hundreds of characters per page. Scans have none, or only a few stray ones. |
| A12 | Inputs | Invoices arrive as PDF uploads (standing in for email attachments). Single invoice per PDF. | The brief says invoices arrive as email PDFs. Inbox ingestion is a next step. |
| A13 | Dates | Dates are read **day-first** (05/11/2026 = 5 November). | Indian convention. |
| A14 | GST type | The first 2 digits of the vendor's GSTIN give its state. A vendor in another state should charge IGST; one in our state (Karnataka, 29) should charge CGST + SGST. A mismatch is a **warning**, not a hold. | This is how GST place-of-supply works for goods. There are exceptions (some services), so it doesn't block payment. |
| A15 | Duplicates | Duplicate checks compare invoices **from the same vendor** only, and only against invoices in the ledger (approved or historical). Re-submitting an invoice that is currently on HOLD is not flagged. | Different vendors can legitimately use similar numbers. Held invoices aren't committed yet. |
| A16 | Missing PO | An invoice without a PO number can still be approved if the PO is inferred with ≥80% confidence. It gets a note saying so. | Vendors often omit the PO. Holding all of them would flood the review queue. |
| A17 | No GSTIN printed | A missing GSTIN on the invoice is a warning, not a hold (the vendor is still matched by name). | Some small/unregistered suppliers legitimately don't have one. |
| A18 | Buyer | The buyer is a fictional company, *Kaveri Consumer Goods Pvt. Ltd.* (Bengaluru, GSTIN 29AAGCK7781L1ZP). Whether the invoice is addressed to us is not checked. | Keeps scope focused. Listed as a limitation. |
| A19 | GST slabs | Standard rates: 0, 0.25, 3, 5, 12, 18, 28, 40%. A non-standard effective rate is a warning. | Covers the post-Sept-2025 slabs (5/18/40%) and the older ones still seen on invoices. |
