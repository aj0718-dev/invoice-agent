"""
The conductor: runs the 7 stages in order for one invoice.

Each stage's start, progress messages and result are written to the
run_events table as they happen. The browser's Live Run view streams those
events (Server-Sent Events), and the Dashboard re-reads them to replay any
past run.
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from .. import db
from ..config import UPLOAD_DIR, rules
from . import decision, duplicates, extract, ingest, llm, po_match, validate, vendor
from .base import FAIL, RunContext, RuleResult, StageOutput

log = logging.getLogger("pipeline")

STAGES = [
    ("ingest", "Ingest", "Receive the PDF; text or scanned?", ingest.run),
    ("extract", "Extract", "Read the fields, with confidence scores", extract.run),
    ("validate", "Validate", "Does the invoice add up on its own?", validate.run),
    ("vendor", "Vendor check", "Is the seller an approved vendor?", vendor.run),
    ("po_match", "PO match", "Which PO, and how much is left on it?", po_match.run),
    ("duplicates", "Duplicate check", "Have we booked this already?", duplicates.run),
    ("decision", "Decision", "Rules decide: approve, hold or reject", decision.run),
]
STAGE_META = [{"key": k, "label": l, "description": d} for k, l, d, _ in STAGES]

_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="run")


def new_run_id() -> str:
    return datetime.now().strftime("%y%m%d-%H%M%S-") + secrets.token_hex(2)


def start_run(file_bytes: bytes, file_name: str, sample_id: str | None = None, wait: bool = False) -> str:
    """Save the file, register the run, and process it in the background (or inline if wait=True)."""
    run_id = new_run_id()
    folder = UPLOAD_DIR / run_id
    folder.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file_name).name or "invoice.pdf"
    path = folder / safe_name
    path.write_bytes(file_bytes)
    with db.write_session() as conn:
        conn.execute("INSERT INTO runs (run_id, created_at, status, file_name, file_path, sample_id) "
                     "VALUES (?,?,?,?,?,?)", (run_id, db.now_iso(), "running", safe_name, str(path), sample_id))
    db.add_event(run_id, "run_started", None, {"file_name": safe_name, "sample_id": sample_id, "stages": STAGE_META})
    if wait:
        execute(run_id, path, safe_name, file_bytes)
    else:
        _pool.submit(execute, run_id, path, safe_name, file_bytes)
    return run_id


def _reword_explanation(run_id: str, ctx: RunContext, result: dict) -> dict:
    """AFTER the decision is published: ask the AI for friendlier wording of the explanation.
    The decision itself is already final and saved; this only replaces the explanation text."""
    text, err = None, None
    try:
        text = llm.write_explanation(ctx.explanation_facts)
        if not text:
            err = "the AI's answer didn't repeat the decision, so it was discarded"
    except Exception as e:  # service busy, timeout... the template explanation stays
        err = f"{e.__class__.__name__}"
    d = result["decision"]
    d["explanation_pending"] = False
    if text:
        d["explanation"], d["explanation_source"] = text, "ai"
    with db.write_session() as conn:
        conn.execute("UPDATE runs SET result_json=? WHERE run_id=?", (json.dumps(result, default=str), run_id))
    db.add_event(run_id, "explanation", "decision",
                 {"explanation": d["explanation"], "source": d["explanation_source"], "error": err})
    return result


def execute(run_id: str, path: Path, file_name: str, file_bytes: bytes) -> dict:
    ctx = RunContext(run_id=run_id, file_path=str(path), file_name=file_name, file_bytes=file_bytes)
    pacing_ms = os.environ.get("STAGE_PACING_MS") or rules().get("demo", {}).get("stage_pacing_ms", 0)
    pacing = float(pacing_ms) / 1000
    stages_out = []
    total_ms = 0
    try:
        for key, label, _desc, fn in STAGES:
            db.add_event(run_id, "stage_started", key, {"label": label})
            ctx.emit = lambda msg, _k=key: db.add_event(run_id, "log", _k, {"message": msg})
            t0 = time.perf_counter()
            try:
                out = fn(ctx)
            except Exception as e:  # a bug in one stage must not kill the run
                log.exception("stage %s failed", key)
                out = StageOutput(
                    summary=f"Unexpected error in this stage: {e.__class__.__name__}: {e}", status="failed",
                    details={"traceback": traceback.format_exc(limit=4)},
                    rules=[RuleResult(rule=f"{key}_internal_error", title="Stage ran without errors", stage=key,
                                      outcome=FAIL, severity="HOLD", detail=f"Internal error: {e}",
                                      next_action="Process this invoice manually and report the error.")])
            ms = int((time.perf_counter() - t0) * 1000)
            total_ms += ms
            ctx.all_rules.extend(out.rules)
            payload = {"label": label, "status": out.final_status(), "summary": out.summary,
                       "details": out.details, "rules": [r.to_dict() for r in out.rules], "duration_ms": ms}
            stages_out.append({"key": key, **payload})
            db.add_event(run_id, "stage_completed", key, payload)
            if pacing and key != "decision":
                time.sleep(pacing)

        d = ctx.decision
        result = {"run_id": run_id, "stages": stages_out, "decision": d, "processing_ms": total_ms,
                  "input_type": ctx.ingest.get("input_type"), "extraction_method": ctx.extraction.get("method")}
        with db.write_session() as conn:
            conn.execute(
                "UPDATE runs SET status='completed', finished_at=?, file_hash=?, input_type=?, page_count=?,"
                " vendor_name=?, vendor_id=?, invoice_number=?, invoice_date=?, po_number=?, total=?, currency=?,"
                " decision=?, headline=?, duration_ms=?, result_json=? WHERE run_id=?",
                (db.now_iso(), ctx.file_hash, ctx.ingest.get("input_type"), ctx.ingest.get("page_count"),
                 ctx.vendor["legal_name"] if ctx.vendor else ctx.val("vendor_name"),
                 ctx.vendor["vendor_id"] if ctx.vendor else None,
                 ctx.val("invoice_number"), ctx.val("invoice_date"),
                 ctx.po["po_number"] if ctx.po else ctx.val("po_number"),
                 ctx.val("total"), ctx.val("currency") or "INR",
                 d.get("decision"), d.get("headline"), total_ms, json.dumps(result, default=str), run_id))
        db.add_event(run_id, "run_completed", None, {"decision": d, "processing_ms": total_ms})
        if d.get("explanation_pending"):
            result = _reword_explanation(run_id, ctx, result)
        return result
    except Exception as e:  # something outside a stage went wrong
        log.exception("run %s crashed", run_id)
        with db.write_session() as conn:
            conn.execute("UPDATE runs SET status='error', finished_at=?, decision='HOLD', headline=? WHERE run_id=?",
                         (db.now_iso(), f"Processing error: {e}", run_id))
        db.add_event(run_id, "run_failed", None, {"error": str(e)})
        return {"run_id": run_id, "error": str(e)}
