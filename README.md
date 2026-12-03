---
title: AP Invoice Agent
emoji: 🧾
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
short_description: Invoice PDF to approve/hold/reject, with every step shown
---

# AP Invoice Agent: invoice PDF → reasoned decision

A working accounts-payable process for the Zamp AI Solutions Analyst case study (PS-1). Upload a vendor invoice PDF (text or scanned) and watch it go through seven stages, live:

**Ingest → Extract → Validate → Vendor check → PO match → Duplicate check → Decision**

The output is **APPROVE**, **HOLD FOR REVIEW** or **REJECT**, with a plain-English reason, every rule that passed or failed, and the next step for a person.

> **Design principle: the AI reads, the rules decide.** Google Gemini extracts the invoice fields, with a confidence score for each. The approve/hold/reject decision comes from deterministic rules in [`config/rules.yaml`](config/rules.yaml), so it's consistent, explainable and auditable.

**Live link:** *not deployed yet*

---

## Run it locally

You need Python 3.12+ and Node 20+.

```bash
# 1. Python dependencies
pip install -r requirements.txt

# 2. Your Gemini API key (optional: without it, text PDFs use the offline reader)
cp .env.example .env        # then edit .env and paste your key

# 3. Build the web UI (one time, or after UI changes)
cd frontend && npm install && npm run build && cd ..

# 4. Start the app
python -m uvicorn app.main:app --port 8000
```

Open http://localhost:8000. Pick a sample invoice or upload your own.

**Developing the UI?** Run `npm run dev` inside `frontend/` (hot reload on http://localhost:5173, with API calls forwarded to port 8000).

## Tests

```bash
python -m pytest -v                    # uses the AI if a key is set
AI_DISABLED=1 python -m pytest -v      # force the offline reader
```

Every sample in [`test_cases.md`](test_cases.md) must get its expected decision, for the expected reason.

## Regenerate the sample invoices

```bash
python scripts/generate_samples.py
```

## Deploy (one container, one public URL)

The `Dockerfile` builds the React UI and serves it together with the API from a single container.

**Hugging Face Spaces (what this project uses):**
1. In `.env` add `HF_TOKEN=hf_...` (a token with *write* access, from huggingface.co → Settings → Access Tokens) and `HF_SPACE=yourname/invoice-agent`.
2. Commit your changes, then run `pip install huggingface_hub` (once) and `python scripts/deploy_hf.py`.

The script creates the Space (Docker) if needed, uploads exactly the committed files, and stores `GEMINI_API_KEY` as a Space **secret**. Hugging Face then builds the container (3–5 min). Re-run the script to redeploy.

**Render / Railway** also work with the same Dockerfile: create a Docker web service from the repo and set `GEMINI_API_KEY`. They set `PORT` automatically.

Notes for free hosting: the app sleeps when idle and takes a minute or two to wake (open the link a few minutes before a demo), and the SQLite database resets on each restart (it re-seeds itself automatically).

## Where things are

| Path | What it is |
|---|---|
| `app/pipeline/` | The 7 stages, one file each, plus `runner.py` that runs them in order |
| `app/pipeline/llm.py` | The only file that talks to the AI |
| `config/rules.yaml` | Every business rule and threshold |
| `data/seed/*.csv` | Approved vendors, purchase orders and invoice history (fake data) |
| `samples/` | 12 sample invoices + `manifest.json` (expected results) |
| `frontend/src/` | The web UI (React) |
| `tests/` | Automated tests |
| `docs/` | Process map, decisions, assumptions, how it works, demo script, limitations, work log |

Start with [`docs/HOW_IT_WORKS.md`](docs/HOW_IT_WORKS.md) for a guided tour.
