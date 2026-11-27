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
