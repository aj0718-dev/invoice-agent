# Work Log

A running diary of what was built, why, and how it was checked. Newest entries at the bottom.

---

## Session 1 · 2026-11-27 · Planning

**What I did**
- Read the full case-study guide (all 7 pages, focusing on PS-1 "Invoice processing"), the build prompt and the submission requirements (a live, runnable link and a 5-minute demo video).
- Checked the machine: Python 3.12, Node 24 and git are available, and most Python libraries are already installed (FastAPI, pdfplumber, PyMuPDF, rapidfuzz, the Anthropic SDK). Still missing: `reportlab` (to generate the sample PDFs) and `pytest` (for automated tests).
- Set up the git repository, `.gitignore` (keeps secrets **and** the private case-study brief out of the repo) and `.env.example`.
- Wrote the process map and started the decisions and assumptions logs.

**Why**
- The guide's #1 advice is "map the process on paper before you build anything", and the build prompt asks for sign-off on the map before any code.

**Files created**
- `docs/PROCESS_MAP.md`: the full flow, with a flowchart, every stage, every check and the test invoice list
- `docs/DECISIONS.md`: the first 8 design decisions
- `docs/ASSUMPTIONS.md`: the first 12 assumptions
- `.gitignore`, `.env.example`

**Tested**
- Nothing to test yet (no code).

**Problems hit**
- The case-study PDF couldn't be opened with the default reader (it needs a tool called Poppler that isn't installed), so it was read with PyMuPDF instead. That's also part of why decision D5 prefers PyMuPDF over `pdf2image`.

**Waiting on**
- Approval of the process map before writing code.
- An Anthropic API key (needed for AI extraction; nothing is spent until it's provided).

---

## Session 1 (continued) · 2026-11-27 · Building everything that doesn't need the AI key

**Process map approved.** Change of plan: use **Google Gemini** instead of Claude (the project owner's choice). Updated the process map, decision D6 and `.env.example`.

### Chunk 1: Reference data and rules config
- **What:** wrote the "spreadsheets" as CSV files (9 vendors, 16 POs with line items, 5 past invoices) and `config/rules.yaml` with every threshold and rule severity.
- **Why:** the checks need something realistic to compare against, and the brief asks for rules in one place.
- **Tested:** a script checked that every PO's lines add up to its subtotal and total (all 16 OK). GSTINs were generated with correct check digits.
- **Files:** `data/seed/*.csv`, `config/rules.yaml`, `app/config.py` (loads and validates the config), `app/db.py`, `app/normalize.py`.

### Chunk 2: Sample invoices
- **What:** `scripts/generate_samples.py` creates 12 invoices in 4 different layouts. Two are turned into realistic scans (tilted, grainy, image-only). `samples/manifest.json` holds each one's expected decision.
- **Tested:** rendered them and looked at them. They look like real Indian tax invoices. `pdfplumber` reads the text ones correctly; the scans have no text at all (as intended).
- **Problem fixed:** a "Proprietor" signature line had been used on company invoices. Corrected and regenerated.

### Chunk 3: The 7-stage pipeline
- **What:** one file per stage in `app/pipeline/`, plus `runner.py` (runs them in order and records every event) and `llm.py` (the only file that calls Gemini). Also an offline pattern-matching reader as a fallback when there's no AI key.
- **Tested:** ran all 12 samples. The 10 text samples got the expected decision with the offline reader. The 2 scanned ones correctly went to HOLD ("needs the AI reader").
- **Problems fixed:**
  - The offline reader cut names like "SHARMA   ELECTRICALS" (the PDF letter-spaces big headings). Changed it to read the whole first line.
  - The grounding check then failed to find that name in the text for the same reason. It now ignores extra spaces when comparing names.
  - "Prices include GST?" showed a confusing low-confidence "No" when the invoice simply didn't say. It's now "not stated".

### Chunk 4: Automated tests
- **What:** `tests/test_samples.py` (every sample → expected decision and reason, a split-billing sequence, ledger untouched by HOLD/REJECT, non-PDF upload) and `tests/test_rules.py` (normalisation, fuzzy names, money/date parsing, GSTIN, config validation).
- **Result:** **23 passed, 2 skipped** (the scanned samples, until the AI key is added).

### Chunk 5: Web server and UI
- **What:** FastAPI API with a live Server-Sent-Events stream (`app/main.py`), and a React UI with New Run, Live Run, Dashboard and Reference Data pages.
- **Tested:** API smoke test (start run, stream events, stats, upload, reference data, path-traversal attempt blocked). Then drove the real UI in a headless browser (Playwright + Edge): ran the happy path and 02b and looked at screenshots of every page.
- **Problems fixed:** the progress banner said "Starting…" in the gaps between stages; the decision text repeated the detail shown right below it; "calculated" tax was styled like a warning; the Decision stage panel opened empty. All fixed.

### Chunk 6: Deployment files and docs
- `requirements.txt`, `Dockerfile` (builds the UI, serves everything from one container), `.gitattributes`.
- Docs: `README.md`, `test_cases.md`, `docs/HOW_IT_WORKS.md`, `docs/DEMO_SCRIPT.md`, `docs/LIMITATIONS_AND_NEXT_STEPS.md`, and new entries in DECISIONS (D9–D19) and ASSUMPTIONS (A13–A19).

**Waiting on:** the Gemini API key, to (1) confirm the exact model name, (2) verify AI extraction on all text samples and vision on the two scans, and (3) check the AI-written explanations. Then deployment (needs an account, so I'll ask first).

---

## Session 2 · 2026-12-03 · Connecting Gemini, testing with the real AI, deployment prep

**What I did**
1. Saved the Gemini key in `.env` (git-ignored) and set the model to **`gemini-3.5-flash-lite`** as requested. Confirmed with Google's API that the key works and the model exists.
2. **Found and fixed an SDK problem.** Google's Python SDK took ~23 s just to import and calls hung for minutes, while the same request sent directly to Gemini's REST API answered in under a second. I rewrote `app/pipeline/llm.py` to call the REST API with `httpx`. It streams the answer, retries a dropped or "busy" call once, then falls back to `gemini-3.1-flash-lite` (DECISIONS D20).
3. **Measured speed.** Every model took ~30 s per extraction that day (Google reported "high demand" for `gemini-3.5-flash`). I tested whether thinking, the JSON schema or JSON mode were the cause; none were. It's the service's response time. Mitigations:
   - a leaner answer format (no "source text" for amounts),
   - a live seconds counter in the UI,
   - showing the decision **before** the AI re-words the explanation, which roughly halves the wait (D21).
4. **Ran the whole test suite with the real AI.** 23 of 25 passed. Both failures were the same real issue: on invoices that only show the "₹" sign, Gemini returned the currency as "₹" instead of "INR", so the currency rule held them. Also found:
   - Gemini sometimes *calculated* a total-tax figure that isn't printed. The grounding check caught it, as designed. It's now labelled "calculated" when it exactly equals the printed CGST + SGST.
   - "Prices include GST? = No (0%)" was creating a needless low-confidence note.

   All fixed, with regression tests (`tests/test_rules.py`).
5. **Re-ran in the real UI with Gemini:** the happy path is approved with 0 notes in ~37 s of processing. Both scanned invoices were read correctly by Gemini vision (05a: PO inferred and approved; 05b: held, two candidate POs).
6. **Deployment prep for Hugging Face Spaces** (the project owner's choice): the Dockerfile runs as user 1000 on port 7860, README has the Spaces header, and `scripts/deploy_hf.py` uploads only committed files and stores the Gemini key as a Space secret.

**Files changed:** `app/pipeline/llm.py`, `extract.py`, `decision.py`, `runner.py`, `base.py`, `app/main.py`, `config/rules.yaml`, `frontend/src/pages/RunView.jsx`, `StageDetails.jsx`, `Dockerfile`, `README.md`, `requirements.txt` (removed `google-genai`), `scripts/deploy_hf.py`, tests, docs.

**Tests:** offline 25 passed / 3 skipped (AI-only); with Gemini all 12 samples correct after the currency fix.

**Waiting on:** a Hugging Face access token (write) and the Space name, to deploy.

### Deployment, attempt 1 (Render)
- **Problem:** the first Render build failed at `pip install` with *ResolutionImpossible*. `reportlab` 5.1.2 needs Pillow ≥ 13, but `requirements.txt` pinned Pillow 11.2.1, the version on this laptop, where pip had installed both without checking.
- **Fix:** split the dependencies. `requirements.txt` now holds only what the running app needs (the sample generator, numpy, Pillow-pin and pytest aren't needed on the server). `requirements-dev.txt` adds those for local work.
- **Tested:** both files resolve in a clean `pip --dry-run`. A brand-new virtual environment with only `requirements.txt` starts the app and processes a sample correctly (04 → REJECT).

### First live test (real Amazon invoice) · 2026-12-03
- **Result:** correct decision, REJECT, because the seller isn't an approved vendor. But Gemini refused the calls from the server with *"User location is not supported"*, so the offline reader was used, and it read the page title as the vendor name.
- **Fixes:**
  - The offline reader now uses "Sold By / Seller / Supplier" labels, skips document titles, and takes the first amount after IGST/CGST/SGST. On the Amazon invoice it now reads seller, GSTIN, invoice no., date, IGST ₹39.51 and total ₹259 correctly.
  - Added **Delete run** (removes the PDF, previews and history, and undoes an approval's ledger posting), and "Clear history" now also deletes uploaded files. Preview URLs only accept well-formed run IDs.
  - Server needs to move to a US Render region (DECISIONS D23).
- **Tests:** 27 passed, 3 skipped (AI-only). New tests cover deletion and clear-history file removal.

### Live verification on the US server · 2026-12-03
- New Render service in a US region: https://invoice-agent-ai.onrender.com. Gemini works from there: ~2 s per text invoice, ~4 s per scan (vs ~30 s from the laptop earlier in the day).
- Ran all 12 samples against the live site with a data reset between each: **12/12 correct**.
- One run (09) got a **cut-off answer** from Gemini (incomplete JSON). The schema check rejected it, the offline reader took over and the decision was still correct (HOLD, GSTIN mismatch). **Fix:** a stream that ends without Google's "finished" marker is treated as incomplete and retried, and an answer that doesn't match the schema gets one more try before falling back. A unit test simulates a cut-off answer.
- `/api/health` now reports the deployed git commit, to confirm which version is live.

### UI redesign following a published template · 2026-12-03
- **What:** restyled the whole UI after the **shadcn/ui "dashboard-01"** block (MIT), the official dashboard template of the most widely used React + Tailwind component collection.
  - Inset sidebar with recent runs and AI status, a breadcrumb header, KPI cards, a chart card, and a data table with tabs, search and pagination.
  - Geist font and a neutral palette. Decision colours come from the dataviz guide's fixed status palette, always shown with an icon and label.
  - New: an "Invoices processed" stacked-bar chart with hover tooltips, a 7-segment stage progress bar on the run page, and sidebar links that open each reference table directly.
- **Why:** the brief grades the UI ("intuitive, well-designed"), and a familiar, modern dashboard pattern reads as a real internal finance tool.
- **Tested:** built the UI, ran 3 samples (APPROVE, REJECT, scanned HOLD) through the real app with Gemini, and checked screenshots of every page plus the chart tooltip. Backend tests unchanged (28 passed).
