# How it works: a beginner-friendly tour

This guide assumes you know basic Python but not FastAPI or React.

## The big picture

There are three parts:

1. **The pipeline (Python)** does the actual work: it reads the PDF, runs the checks and decides.
2. **The web server (Python, FastAPI)** lets the browser start runs and receive live progress.
3. **The web UI (JavaScript, React)** is the screens you click on.

```
 Browser (React UI)  ──"process this PDF"──▶  FastAPI server  ──▶  Pipeline (7 stages)
        ▲                                         │                    │
        └──────── live progress events ◀──────────┴──── run_events table (SQLite) ◀┘
```

## One invoice's journey, step by step

Say you click **Run** on the happy-path sample.

1. **The browser asks the server to start.** The React page calls `POST /api/runs/sample/01_happy_path`, handled in `app/main.py`.
2. **The server creates a run.** `runner.start_run()` in `app/pipeline/runner.py` saves the PDF in `data/runtime/uploads/<run-id>/`, adds a row to the `runs` table, and starts processing in a background thread. It immediately returns the new run's ID.
3. **The browser opens a live stream.** It goes to `/runs/<run-id>` and opens `GET /api/runs/<run-id>/events`, a **Server-Sent Events** stream (a long-lived connection where the server keeps pushing small messages).
4. **The runner works through the 7 stages** (`runner.execute()`). For each stage it:
   - writes a `stage_started` event,
   - calls the stage's `run(ctx)` function,
   - writes `log` events as the stage reports progress ("Comparing 'Acme…' against 9 vendors"),
   - writes a `stage_completed` event with the stage's status, a summary, details for the UI and its **rule results**.

   Every event goes into the `run_events` table. The stream endpoint reads new events from that table and pushes them to the browser, which updates the stepper live.
5. **The stages pass information along** in a `RunContext` object (`app/pipeline/base.py`), like a folder that travels through the stages, collecting what each one found.
6. **The decision stage** collects every rule result from the earlier stages and applies the decision rule (see below). On APPROVE it **posts the invoice to the ledger**, so the PO's remaining balance goes down.
7. **The run is saved** with its final result in the `runs` table, which is what the Dashboard lists. Opening an old run replays its stored events through the same screen.

## The 7 stages (folder `app/pipeline/`)

| File | Stage | What it does |
|---|---|---|
| `ingest.py` | 1 Ingest | Fingerprints the file (SHA-256). Counts readable characters per page with `pdfplumber`: fewer than 50 means a scanned image. Renders page previews with PyMuPDF. |
| `extract.py` (+ `llm.py`, `extract_offline.py`) | 2 Extract | Text PDF: sends the text to Gemini, which must answer in a fixed JSON shape with a confidence for every field. Scanned PDF: sends page images to Gemini vision. No AI key: text PDFs use the offline pattern reader. Then the **grounding check** confirms each number/ID appears in the PDF text. |
| `validate.py` | 3 Validate | Required fields present? qty × price = amount? Lines add up to the subtotal? Subtotal + GST = total (or the tax-inclusive version)? Standard GST rate? IGST vs CGST+SGST fits the vendor's state? Date not in the future or too old? GSTIN valid (format + check digit)? |
| `vendor.py` | 4 Vendor check | Cleans the name ("Pvt. Ltd." → "private limited"), fuzzy-matches it against the vendor master, and cross-checks the GSTIN. |
| `po_match.py` | 5 PO match | Finds the PO by number, or infers it from amount + items + date with a confidence score. Then checks the invoice against the PO's **remaining** balance, allowing the configured tolerance. |
| `duplicates.py` | 6 Duplicate check | Same file? Same vendor + same invoice number once formatting is ignored? Same vendor + same amount within 30 days? |
| `decision.py` | 7 Decision | **REJECT** if any REJECT-level rule failed, else **HOLD** if any HOLD-level rule failed, else **APPROVE**. Builds the explanation and next steps; posts approvals to the ledger. |

### How a "rule" works
Every check produces a `RuleResult` with an id like `within_po_balance`, a title, an outcome (`pass` / `warn` = passed with a note / `fail` / `skipped`), a plain-English detail and, if it failed, a next action. **What a failure means** (REJECT, HOLD or just a warning) is looked up in `config/rules.yaml` under `severity`. So changing "an 8% overage should only warn" is a one-word config change, not a code change.

### Where the AI is (and isn't) used
- `llm.extract_invoice()` **reads** the invoice into fields.
- `llm.write_explanation()` **rephrases** the decision into friendlier text. It's given the decision and must echo it back; if it doesn't, the template text is used.
- The AI is **never** asked "should we pay this?". The `decision.py` logic is about ten lines of plain `if` statements.

## The data (folder `data/seed/`)

These CSV files are the "spreadsheets" the AP team would use. They're loaded into SQLite on first start, and again whenever you click **Reset demo data**.

- `vendors.csv`: 9 vendors (8 active, 1 blocked) with GSTINs
- `purchase_orders.csv` + `po_lines.csv`: 16 POs and their line items
- `invoice_history.csv`: 5 invoices already booked (two of them partly bill open POs)

The database file is `data/runtime/app.db` (created automatically and git-ignored).

## The web server (`app/main.py`)

FastAPI turns Python functions into web addresses. For example, `@app.get("/api/runs")` means "when the browser asks for `/api/runs`, run this function and send back its result as JSON". Key endpoints:

| Endpoint | Purpose |
|---|---|
| `POST /api/runs` | upload a PDF, start a run |
| `POST /api/runs/sample/{id}` | start a run on a sample |
| `GET /api/runs/{id}/events` | the live event stream (SSE) |
| `GET /api/runs`, `GET /api/stats` | dashboard table and tiles |
| `GET /api/reference` | vendors, POs with balances, ledger, rules |
| `POST /api/admin/reset` | restore the seed data |
| `POST /api/admin/reload-rules` | re-read `config/rules.yaml` |

Any other address returns the React app.

## The web UI (folder `frontend/src/`)

React builds the page out of **components** (functions that return HTML-like markup). Tailwind provides the styling through class names like `text-sm font-semibold`.

The look follows the shadcn/ui "dashboard-01" template (see DECISIONS D24).

| File | Screen |
|---|---|
| `App.jsx` | the app shell: left sidebar (navigation, recent runs, AI status), header with breadcrumbs |
| `components/ui.jsx` | shared building blocks: cards, badges, buttons, tabs, tables, KPI cards |
| `components/DecisionChart.jsx` | the dashboard's "Invoices processed" chart |
| `pages/NewRun.jsx` | upload box + sample cards |
| `pages/RunView.jsx` | Live Run: listens to the event stream, updates the stepper, shows the decision card and PDF preview |
| `components/StageDetails.jsx` | the expandable detail panel of each stage (fields table, PO balance bar...) |
| `pages/Dashboard.jsx` | tiles, filters and the history table |
| `pages/Reference.jsx` | POs, vendors, ledger, rules |

`npm run build` turns these into plain HTML/JS files in `frontend/dist/`, which the Python server serves.

## Tests (folder `tests/`)

`tests/test_samples.py` runs every sample through the real pipeline on a fresh database and checks it gets the decision from `samples/manifest.json`, for the expected reason. `tests/test_rules.py` checks the small building blocks: number/date parsing, name and invoice-number normalisation, GSTIN check digit, and config validation.
