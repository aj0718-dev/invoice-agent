# Design Decisions

Format: **Decision → Options considered → What we chose → Why → Trade-off**

---

### D1. Who makes the approve/hold/reject decision: AI or rules?
- **Options:** (a) ask the LLM "should we approve this?"; (b) the LLM only extracts data, and fixed rules in code decide.
- **Chose:** (b). The AI reads; rules decide.
- **Why:** Finance decisions must be **consistent** (same invoice → same answer every time), **explainable** (point at the exact rule that failed) and **auditable** (an auditor can read the rules). An LLM's yes/no can vary between runs and can't be fully explained. Reading messy documents, on the other hand, is exactly what LLMs are good at and rules are bad at.
- **Trade-off:** rules only catch what we thought of in advance. A genuinely novel problem won't be spotted unless a rule covers it, and that's why unclear cases go to HOLD rather than being forced into approve/reject.

### D2. How do we stop the AI from inventing numbers?
- **Options:** (a) trust the AI output; (b) ask the AI for confidence scores only; (c) confidence scores **plus** a code-level "grounding check" that every extracted number/ID actually appears in the source text, **plus** arithmetic validation.
- **Chose:** (c), three independent layers.
- **Why:** the AI's own confidence is a useful hint but not proof. Checking that "₹1,18,000" literally appears in the PDF text is proof. Checking that lines add up to the total catches misreads even on scanned PDFs, where there's no text to compare against.
- **Trade-off:** a few extra checks. Scanned PDFs only get the arithmetic layer, not the grounding layer.

### D3. Where do the rules and thresholds live?
- **Chose:** one file, `config/rules.yaml`, which holds every threshold (tolerance %, fuzzy-match cut-offs, duplicate window, required fields) **and** each rule's severity (REJECT / HOLD / WARN).
- **Why:** a finance manager can read it, and in the demo it can be changed live ("make 8% over tolerance an approval instead") without touching code.
- **Trade-off:** YAML has no validation by itself, so the app checks the file when it loads and refuses to start if a value is invalid.

### D4. Database
- **Options:** SQLite, PostgreSQL, plain JSON files.
- **Chose:** SQLite, seeded from readable CSV files (`vendors.csv`, `purchase_orders.csv`, `invoice_history.csv`), which mimic the "spreadsheet" the AP team uses.
- **Why:** zero setup, a single file, ships inside the app and is plenty for hundreds of invoices.
- **Trade-off:** not built for many simultaneous users. On free hosting the file resets on redeploy (it re-seeds automatically). At real scale you'd move to Postgres. Only the connection setup changes.

### D5. PDF tools
- **Chose:** `pdfplumber` for text extraction, and **PyMuPDF** (instead of `pdf2image`) to turn pages into images.
- **Why:** `pdf2image` needs a separate system program (Poppler) installed, which is a common source of "works on my machine" deployment failures. PyMuPDF is a single pip install.
- **Trade-off:** none that matters here.

### D6. Which AI model
- **Chose:** Claude Opus 5.5 (`claude-opus-5-5`) for extraction (text and vision) and for the explanation text, using strict structured output (a JSON schema the response must follow). The model name lives in config.
- **Why:** best available accuracy on reading messy, scanned documents. Cost is roughly a few US cents per invoice, which is small next to the cost of a person's time or a wrong payment.
- **Trade-off:** slower and pricier than a small model. At high volume, a cheaper model (e.g. Haiku 5.5) could handle clean text PDFs, with Opus reserved for scans or low-confidence cases. That's a config change.

### D7. Live updates to the browser
- **Options:** polling, WebSockets, Server-Sent Events (SSE).
- **Chose:** SSE.
- **Why:** updates only flow one way (server → browser), and SSE is plain HTTP. It's simpler than WebSockets and works on free hosting.
- **Trade-off:** one-way only. That's fine, because the browser never needs to send anything mid-run.

### D8. Don't stop at the first failure
- **Chose:** run every stage that can run, and collect all rule results before deciding.
- **Why:** a reviewer wants to see *every* problem with an invoice at once, not discover them one re-run at a time.
- **Trade-off:** slightly more work per invoice, which is negligible.

*(More decisions will be added as the build proceeds: fuzzy-matching details, PO-inference scoring, duplicate normalisation, hosting.)*
