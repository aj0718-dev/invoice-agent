"""
Stage 1 - INGEST
Receive the PDF, fingerprint it, and work out whether it's a text PDF
(has real, selectable text) or a scanned image (just a picture of a page).
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import fitz  # PyMuPDF
import pdfplumber

from ..config import UPLOAD_DIR, rules
from .base import RunContext, StageOutput, rule

STAGE = "ingest"
PREVIEW_DPI = 110


def preview_dir(run_id: str) -> Path:
    return UPLOAD_DIR / run_id


def run(ctx: RunContext) -> StageOutput:
    cfg = rules()["ingest"]
    data = ctx.file_bytes
    ctx.file_hash = hashlib.sha256(data).hexdigest()
    size_mb = len(data) / 1_048_576
    ctx.log(f"Received {ctx.file_name} ({size_mb:.2f} MB)")

    def unreadable(reason: str) -> StageOutput:
        ctx.ingest = {"readable": False, "reason": reason}
        return StageOutput(
            summary=f"Could not read the file: {reason}",
            details={"file_name": ctx.file_name, "size_mb": round(size_mb, 2), "problem": reason},
            rules=[rule("file_readable", "File is a readable PDF", STAGE, False, reason,
                        "Ask the vendor to resend the invoice as a normal, unlocked PDF.")])

    if size_mb > cfg["max_file_size_mb"]:
        return unreadable(f"file is {size_mb:.1f} MB, limit is {cfg['max_file_size_mb']} MB")
    if not data.startswith(b"%PDF"):
        return unreadable("this is not a PDF file")

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as e:  # corrupt file
        return unreadable(f"the PDF is damaged ({e.__class__.__name__})")
    if doc.needs_pass:
        return unreadable("the PDF is password-protected")
    if doc.page_count == 0:
        return unreadable("the PDF has no pages")

    # --- text per page (pdfplumber) ---
    page_texts: list[str] = []
    with pdfplumber.open(ctx.file_path) as pdf:
        for p in pdf.pages:
            page_texts.append(p.extract_text(layout=True) or "")
    chars = [len("".join(t.split())) for t in page_texts]
    threshold = cfg["min_text_chars_per_page"]
    scanned_pages = [i + 1 for i, c in enumerate(chars) if c < threshold]
    is_scanned = len(scanned_pages) == len(page_texts)
    input_type = "scanned" if is_scanned else "text"
    ctx.log(f"{doc.page_count} page(s); readable characters per page: {chars}")
    ctx.log("No real text layer: treating as a SCANNED image" if is_scanned
            else "Text layer found: treating as a TEXT PDF")

    # --- preview images for the UI ---
    out = preview_dir(ctx.run_id)
    out.mkdir(parents=True, exist_ok=True)
    previews = []
    for i, page in enumerate(doc):
        pix = page.get_pixmap(dpi=PREVIEW_DPI)
        name = f"page-{i + 1}.png"
        pix.save(out / name)
        previews.append(name)
    doc.close()

    ctx.ingest = {
        "readable": True, "input_type": input_type, "page_count": len(page_texts),
        "page_texts": page_texts, "chars_per_page": chars, "previews": previews,
        "mixed": bool(scanned_pages) and not is_scanned,
    }
    detail = (f"{len(page_texts)} page(s), {'scanned image' if is_scanned else 'machine-readable text'}"
              f" ({sum(chars)} readable characters).")
    return StageOutput(
        summary=f"{'Scanned image PDF' if is_scanned else 'Text PDF'}, {len(page_texts)} page(s)",
        details={
            "file_name": ctx.file_name, "size_kb": round(len(data) / 1024, 1),
            "fingerprint_sha256": ctx.file_hash, "page_count": len(page_texts),
            "input_type": input_type, "readable_chars_per_page": chars,
            "scan_threshold_chars": threshold,
        },
        rules=[rule("file_readable", "File is a readable PDF", STAGE, True, detail)])
