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

### D6. Which AI provider and model
- **Options:** Anthropic Claude (the prompt's suggestion), Google Gemini, OpenAI.
- **Chose:** **Google Gemini**, specifically **`gemini-3.5-flash-lite`** (the project owner's choice), with `gemini-3.1-flash-lite` as an automatic fallback. It handles extraction (text and vision) and the explanation text, using structured output (a JSON schema the response must follow). The model names live in `config/rules.yaml` (or the `GEMINI_MODEL` environment variable), so they can be switched without code changes. It's called over Gemini's REST API (see D20).
- **Why:** Gemini has strong document and image understanding, structured JSON output and a generous free tier, which suits a demo. Flash models are fast, which matters for a live run view, and cheap enough for high invoice volumes.
- **Trade-off:** a provider dependency. All AI calls go through one small module (`app/pipeline/llm.py`), so changing provider means changing one file. The decision logic never touches the AI, so switching provider can't change how rules are applied.

### D7. Live updates to the browser
- **Options:** polling, WebSockets, Server-Sent Events (SSE).
- **Chose:** SSE.
- **Why:** updates only flow one way (server → browser), and SSE is plain HTTP. It's simpler than WebSockets and works on free hosting.
- **Trade-off:** one-way only. That's fine, because the browser never needs to send anything mid-run.

### D8. Don't stop at the first failure
- **Chose:** run every stage that can run, and collect all rule results before deciding.
- **Why:** a reviewer wants to see *every* problem with an invoice at once, not discover them one re-run at a time.
- **Trade-off:** slightly more work per invoice, which is negligible.

### D9. How vendor fuzzy matching works
- **Options:** exact name match; fuzzy match on raw names; clean names first and then fuzzy match, with the GSTIN as a tie-breaker.
- **Chose:** clean, then fuzzy, then GSTIN. Names are lower-cased, punctuation is removed, short forms are expanded (`pvt` → `private`, `ltd` → `limited`, `&` → `and`), and they're compared with `rapidfuzz`'s *token sort ratio* (word order doesn't matter), scored 0–100. A second comparison ignores legal-form words, so "Prakash Printing Press" still matches "Prakash Printing Press Pvt Ltd". Thresholds: ≥90 match, 75–89 "probable" (warning), <75 unknown (reject).
- **GSTIN rules:** an exact GSTIN match identifies the vendor even if the name differs. A matching name with a *different* GSTIN → HOLD (possible impersonation).
- **Why:** real invoices write the same company many ways. The GSTIN is unique and much harder to get accidentally wrong.
- **Trade-off:** two genuinely different vendors with very similar names could score high. The GSTIN check and the "probable" warning band reduce that risk.

### D10. How the PO is inferred when the invoice has no PO number
- **Options:** always HOLD; pick the vendor's only/latest PO; score every open PO.
- **Chose:** score every open PO of the vendor (that still has a balance): **50% amount fit** (how close the invoice total is to the PO's remaining balance or full value; 0 at a 10% difference), **40% item fit** (fuzzy match of invoice line descriptions with PO lines), **10% date fit** (PO raised before the invoice). If the runner-up scores within 0.15 of the best, confidence is reduced, because two POs fitting equally means we don't know. Confidence ≥ 80% → use it (with a note); below → HOLD with the candidates listed.
- **Why:** amount is the strongest signal, items confirm it, and the date is a sanity check. The ambiguity penalty is what makes the system say "I don't know" instead of guessing (sample 05b).
- **Trade-off:** the weights are judgement calls, not learned from data. They're in the config, and a review queue would let us tune them from real outcomes.

### D11. How "disguised" duplicate invoice numbers are caught
- **Chose:** normalise invoice numbers by splitting them into letter and number groups, dropping leading zeros from the number groups, upper-casing, and joining without separators: `DPI/2026/0042` and `DPI-2026-42` both become `DPI202642`. Compared **only within the same vendor**.
- **Why:** vendors re-send invoices with different separators and zero-padding. Comparing only within one vendor avoids false alarms between companies that happen to use similar numbering.
- **Trade-off:** `INV-1-0` and `INV-10` would also collide. That's very rare within one vendor, and the cost is a human look, not a lost payment.

### D12. Which failures REJECT vs HOLD
- **REJECT** only when we're *sure* it must not be paid: vendor not approved or blocked, exact duplicate file, same invoice number already booked.
- **HOLD** when a person can likely fix it: over the PO balance, PO not found or ambiguous, missing fields, arithmetic errors, GSTIN mismatch, look-alike duplicates.
- **Why:** a REJECT goes back to the vendor; a HOLD goes to our own team. When in doubt, hold. The costliest mistake is approving something wrong, and the second costliest is rejecting a valid invoice from a real supplier.

### D13. An offline (no-AI) fallback reader
- **Chose:** a pattern-matching reader for text PDFs, used when no AI key is set or the AI call fails. It's clearly labelled in the UI and gives lower confidence scores.
- **Why:** a live demo (and a real AP team) shouldn't stop because an external service is down. It also lets the automated tests run without an API key.
- **Trade-off:** it only understands common label wording. Scanned PDFs still need the AI, so they're held when it's unavailable.

### D14. Approved invoices update the ledger, and a reset button restores it
- **Chose:** on APPROVE the invoice is written to the invoice ledger, which lowers the PO's remaining balance and makes later duplicate checks see it. "Reset demo data" reloads the seed CSVs.
- **Why:** this is what makes split billing and duplicate detection work across live runs. Running the happy path twice gives a duplicate on the second run, which is realistic.
- **Trade-off:** demo order matters (02b before 02a), so it's documented in the demo script.

### D15. A short pause between stages in the live view
- **Chose:** a configurable 400 ms pause between stages (`demo.stage_pacing_ms`). It's **excluded** from the "processing time" shown.
- **Why:** the non-AI stages finish in milliseconds, too fast for a person to follow on screen. The pause makes the live view watchable without misrepresenting speed.
- **Trade-off:** none for correctness. Set it to 0 for full speed.

### D16. One event log drives both the live view and history
- **Chose:** every stage writes events to a `run_events` table. The live stream (SSE) reads from that table, and opening a past run replays the same events through the same screen.
- **Why:** one code path for live and history. Nothing is lost if the browser disconnects mid-run, because it reconnects and catches up from the last event.
- **Trade-off:** the browser gets updates by the server checking the table every 0.2 s, which is fine at this scale.

### D17. One container, one URL
- **Chose:** the Python server also serves the built React files. One Dockerfile, one deployment, one public link.
- **Why:** the simplest thing to deploy and demo. No cross-site setup between a separate frontend and backend.
- **Trade-off:** you can't scale the UI and the API separately. That doesn't matter here.

### D18. Frontend stack
- **Chose:** React + Vite + Tailwind CSS, in plain JavaScript (not TypeScript).
- **Why:** the live, stage-by-stage view with expandable panels is easier to build well in React than in a server-rendered page. Plain JS keeps the code readable for a non-engineer.
- **Trade-off:** no type-checking in the UI code.

### D19. Test data generation
- **Chose:** a script (`scripts/generate_samples.py`) generates every sample with `reportlab` in four different layouts (different label wording, date formats and tax presentation). Scans are made by rendering to an image, rotating 1–2°, adding noise, specks, uneven lighting and blur, then saving as an image-only PDF. GSTINs have valid check digits.
- **Why:** realistic variety is what tests extraction. Generating the samples by script makes them reproducible and keeps their numbers consistent with the PO data.
- **Trade-off:** generated invoices are cleaner than the worst real-world scans (handwriting, stamps, folded paper).

### D20. Calling Gemini over its REST API (not the Python SDK), streamed, with retries and a fallback model
- **What happened:** with the official `google-genai` SDK (v2.14), simply *importing* it took **~23 seconds** on this machine, and test calls hung for minutes. The same request sent directly to Gemini's REST API answered in under a second. Separately, on the test day the Gemini service was under heavy load: a full extraction took ~28–35 s on every model tried, and `gemini-3.5-flash` returned "503, high demand". One plain request was also dropped mid-wait ("server disconnected").
- **Options:** keep debugging the SDK; pin an older SDK; call the REST API directly with `httpx`.
- **Chose:** the REST API via `httpx` (already a dependency), in the single file `app/pipeline/llm.py`. It's the same API and the same structured-output feature (`responseJsonSchema`). On top of that:
  - **streaming** (`streamGenerateContent`), so long calls keep the connection alive,
  - **retry** once on a dropped connection or a "busy" status (429/5xx),
  - then **fall back** to `gemini-3.1-flash-lite`,
  - `thinkingLevel: minimal`, because reading an invoice doesn't need deep reasoning,
  - a **leaner schema**: amounts carry no "source text", since the grounding check verifies them against the PDF anyway, which means fewer output tokens and a faster answer,
  - a live **seconds counter** in the UI while a stage runs, so a slow AI call looks like progress, not a freeze.
- **Why:** reliability and speed in a live demo matter more than using the SDK. If the AI still fails, text PDFs fall back to the offline reader and scanned PDFs are held. The run never crashes.
- **Trade-off:** we maintain ~60 lines of HTTP code that the SDK would otherwise hide. The request format is documented and stable.

### D21. Show the decision first, let the AI re-word the explanation afterwards
- **What happened:** with Gemini slow on the test day, even an 80-word explanation took 30–60 s. Waiting for it would have doubled every run.
- **Options:** drop the AI explanation; wait for it; publish the decision with the template explanation and swap in the AI wording when it arrives.
- **Chose:** the swap. The run completes and the decision card appears as soon as the rules have decided. Then the runner asks Gemini for friendlier wording and sends it as a follow-up `explanation` event, and the card updates ("Wording by AI from the rule results"). If the AI fails, or its answer doesn't repeat the decision, the template text simply stays.
- **Why:** it roughly halves the time to a decision, and it *shows* the design principle on screen: the decision is final before the AI says a word.
- **Trade-off:** the explanation text can change a few seconds after the decision appears. The UI labels this clearly while it's happening.

### D22. Hosting: Render (free) instead of Hugging Face Spaces
- **What happened:** the first choice was Hugging Face Spaces (free, no GitHub needed). When creating the Space, Hugging Face answered "402 Payment Required: hosting Docker Spaces on free CPU requires a PRO subscription". Nothing was created or charged.
- **Options:** pay for HF PRO (~$9/month); Railway (trial credit, then paid); Render's free tier.
- **Chose:** **Render free**, deployed from a GitHub repo using a `render.yaml` blueprint. Render asks for `GEMINI_API_KEY` and stores it as a secret.
- **Why:** $0, the same Dockerfile, and automatic redeploys on every `git push`.
- **Trade-off:** the free instance sleeps after ~15 minutes idle (about a minute to wake) and has 512 MB RAM, which is plenty for this app. Open the link a few minutes before a demo. The HF deploy script is kept in case PRO is used later.

### D23. Server region matters for the AI, and uploads must be deletable
- **What happened:** the first live test (a real Amazon invoice) showed Gemini rejecting every call from the server with *"User location is not supported for the API use"*. Gemini checks where the **server** is, and it worked fine from a laptop in India. The app behaved as designed: it fell back to the offline reader, kept the template explanation and still reached the correct decision (REJECT: the vendor isn't approved). The offline reader did take the document title as the vendor name, though.
- **Chose:**
  1. Host the service in a **US Render region**, Gemini API's primary supported region.
  2. Teach the offline reader to use a "Sold By / Seller / Supplier" label and to skip document titles, and to read the first amount after "IGST/CGST/SGST".
  3. Add **Delete run**, and make "Clear history" also delete uploaded PDFs and previews from the server.
- **Why:** the live link is public, so anyone with it can see the dashboard. Real invoices can contain names and addresses, so the person demoing must be able to remove them completely.
- **Trade-off:** there's still no login. That's acceptable for a demo with fake data, and listed in the limitations.

### D24. UI follows a published dashboard template (shadcn/ui "dashboard-01")
- **Options:** keep the hand-made design; adopt a free admin template (TailAdmin React, shadcn/ui blocks, Ant Design Pro).
- **Chose:** the design language of **shadcn/ui's official "dashboard-01" block** (MIT-licensed). That means an inset collapsible sidebar on a neutral background, a slim header with breadcrumbs, content in a raised white panel, KPI "section cards" with a badge and a two-line footer, a chart card, a data table with filter tabs, search and pagination, the Geist typeface (bundled locally) and a neutral palette with black primary buttons. It's rebuilt in our own React + Tailwind components (`frontend/src/components/ui.jsx`, `App.jsx`) rather than installing shadcn's CLI, which would have meant converting the project to TypeScript and path aliases a day before submission.
- **Chart:** the dashboard has an "Invoices processed" stacked-bar chart (approve / hold / reject per time slot). It follows the dataviz guide used for this project: fixed status colours that always come with icon + label, 4px rounded bar tops, 2px gaps between stacked segments, hairline grid, one y-axis and a hover tooltip. The time-slot size adapts to the data, so a 10-minute demo still shows several bars.
- **Why:** it looks like a real, current internal tool, the pattern is familiar to anyone who has used modern SaaS dashboards, and the sidebar adds useful navigation (recent runs, direct links to each reference table, AI status).
- **Trade-off:** no dark mode yet (the template supports one; not needed for the demo).
