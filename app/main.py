"""
The web server (FastAPI). Two jobs:
  1. a JSON API under /api/...   (start runs, stream progress, list history)
  2. serve the built React UI    (frontend/dist) for every other URL

Start locally:  uvicorn app.main:app --reload
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sse_starlette.sse import EventSourceResponse

from . import config, db
from .config import CONFIG_FILE, FRONTEND_DIST, SAMPLES_DIR, gemini_model
from .pipeline import ingest, llm, runner

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    config.load_rules()
    db.init_db()
    yield


app = FastAPI(title="AP Invoice Agent", lifespan=lifespan)


def _manifest() -> list[dict]:
    return json.loads((SAMPLES_DIR / "manifest.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ status --

@app.api_route("/api/health", methods=["GET", "HEAD"])  # HEAD: uptime checkers
def health():
    return {"ok": True, "version": (os.environ.get("RENDER_GIT_COMMIT") or "local")[:7],
            "ai": {"available": llm.available(), "provider": "Google Gemini",
                               "model": gemini_model() if llm.available() else None},
            "stages": runner.STAGE_META}


# ----------------------------------------------------------------- samples --

@app.get("/api/samples")
def samples():
    return _manifest()


@app.get("/api/samples/{sample_id}/file")
def sample_file(sample_id: str):
    s = next((s for s in _manifest() if s["id"] == sample_id), None)
    if not s:
        raise HTTPException(404, "Unknown sample")
    return FileResponse(SAMPLES_DIR / s["file"], media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="{s["file"]}"'})


# -------------------------------------------------------------------- runs --

@app.post("/api/runs")
async def create_run(file: UploadFile = File(...)):
    data = await file.read()
    limit = config.rules()["ingest"]["max_file_size_mb"] * 1_048_576
    if len(data) > limit:
        raise HTTPException(413, "File too large")
    if not data:
        raise HTTPException(400, "Empty file")
    run_id = runner.start_run(data, file.filename or "upload.pdf")
    return {"run_id": run_id}


@app.post("/api/runs/sample/{sample_id}")
def create_sample_run(sample_id: str):
    s = next((s for s in _manifest() if s["id"] == sample_id), None)
    if not s:
        raise HTTPException(404, "Unknown sample")
    run_id = runner.start_run((SAMPLES_DIR / s["file"]).read_bytes(), s["file"], sample_id=sample_id)
    return {"run_id": run_id}


@app.get("/api/runs")
def list_runs(decision: str | None = None, q: str | None = None, limit: int = Query(200, le=1000)):
    sql = ("SELECT run_id, created_at, finished_at, status, file_name, sample_id, input_type, vendor_name,"
           " invoice_number, invoice_date, po_number, total, currency, decision, headline, duration_ms FROM runs")
    where, params = [], []
    if decision:
        where.append("decision = ?")
        params.append(decision.upper())
    if q:
        where.append("(vendor_name LIKE ? OR invoice_number LIKE ? OR file_name LIKE ? OR po_number LIKE ?)")
        params += [f"%{q}%"] * 4
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    with db.session() as c:
        return db.rows(c, sql, params)


@app.get("/api/stats")
def stats():
    with db.session() as c:
        rows = db.rows(c, "SELECT decision, total, duration_ms, status FROM runs WHERE status != 'running'")
    n = len(rows)
    count = {k: sum(1 for r in rows if r["decision"] == k) for k in ("APPROVE", "HOLD", "REJECT")}
    pct = {k: (round(v / n * 100, 1) if n else 0.0) for k, v in count.items()}
    times = [r["duration_ms"] for r in rows if r["duration_ms"] is not None]
    return {"total_runs": n, "counts": count, "percent": pct,
            "avg_processing_ms": round(sum(times) / len(times)) if times else None,
            "value_approved": round(sum(r["total"] or 0 for r in rows if r["decision"] == "APPROVE"), 2),
            "value_on_hold": round(sum(r["total"] or 0 for r in rows if r["decision"] == "HOLD"), 2)}


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    with db.session() as c:
        r = db.row(c, "SELECT * FROM runs WHERE run_id=?", (run_id,))
        if not r:
            raise HTTPException(404, "Run not found")
        events = db.rows(c, "SELECT seq, ts, type, stage, payload_json FROM run_events WHERE run_id=? ORDER BY seq",
                         (run_id,))
    r["result"] = json.loads(r.pop("result_json")) if r.get("result_json") else None
    r.pop("file_path", None)
    r["events"] = [{**e, "payload": json.loads(e.pop("payload_json") or "{}")} for e in events]
    previews = sorted(p.name for p in ingest.preview_dir(run_id).glob("page-*.png"))
    r["previews"] = [f"/api/runs/{run_id}/pages/{p}" for p in previews]
    return r


@app.delete("/api/runs/{run_id}")
def delete_run(run_id: str):
    """Delete a run (history + uploaded file + previews; an approval's ledger posting is undone)."""
    with db.session() as c:
        r = db.row(c, "SELECT status FROM runs WHERE run_id=?", (run_id,))
    if not r:
        raise HTTPException(404, "Run not found")
    if r["status"] == "running":
        raise HTTPException(409, "This run is still processing; delete it once it finishes.")
    db.delete_run(run_id)
    return {"ok": True}


@app.get("/api/runs/{run_id}/events")
async def run_events(run_id: str, request: Request):
    """Server-Sent Events: replays everything so far, then streams new events live."""
    with db.session() as c:
        if not db.row(c, "SELECT run_id FROM runs WHERE run_id=?", (run_id,)):
            raise HTTPException(404, "Run not found")
    last = int(request.headers.get("last-event-id") or 0)

    async def stream():
        nonlocal last
        started = time.monotonic()
        while time.monotonic() - started < 600:
            if await request.is_disconnected():
                return
            with db.session() as c:
                events = db.rows(c, "SELECT seq, ts, type, stage, payload_json FROM run_events "
                                    "WHERE run_id=? AND seq>? ORDER BY seq", (run_id, last))
            for e in events:
                last = e["seq"]
                payload = json.loads(e["payload_json"] or "{}")
                yield {"id": str(e["seq"]), "event": "message",
                       "data": json.dumps({"seq": e["seq"], "ts": e["ts"], "type": e["type"], "stage": e["stage"],
                                           "payload": payload})}
                # Stop after the run ends, unless the AI's reworded explanation is still on its way.
                waiting_for_wording = (e["type"] == "run_completed"
                                       and payload.get("decision", {}).get("explanation_pending"))
                if e["type"] in ("run_failed", "explanation") or (e["type"] == "run_completed" and not waiting_for_wording):
                    yield {"event": "end", "data": "{}"}
                    return
            await asyncio.sleep(0.2)

    return EventSourceResponse(stream(), ping=15)


@app.get("/api/runs/{run_id}/file")
def run_file(run_id: str):
    with db.session() as c:
        r = db.row(c, "SELECT file_path, file_name FROM runs WHERE run_id=?", (run_id,))
    if not r:
        raise HTTPException(404, "Run not found")
    return FileResponse(r["file_path"], media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="{r["file_name"]}"'})


@app.get("/api/runs/{run_id}/pages/{name}")
def run_page(run_id: str, name: str):
    if not re.fullmatch(r"[0-9a-z-]{6,40}", run_id) or not re.fullmatch(r"page-\d{1,3}\.png", name):
        raise HTTPException(400, "Bad page name")
    path = ingest.preview_dir(run_id) / name
    if not path.exists():
        raise HTTPException(404, "No preview")
    return FileResponse(path, media_type="image/png")


# ---------------------------------------------------------- reference data --

@app.get("/api/reference")
def reference():
    with db.session() as c:
        vendors = db.rows(c, "SELECT * FROM vendors ORDER BY vendor_id")
        pos = db.rows(c, "SELECT * FROM purchase_orders ORDER BY po_number")
        lines = db.rows(c, "SELECT * FROM po_lines ORDER BY po_number, line_no")
        ledger = db.rows(c, "SELECT l.*, v.legal_name AS vendor_name FROM invoice_ledger l "
                            "LEFT JOIN vendors v ON v.vendor_id = l.vendor_id ORDER BY l.invoice_date DESC, l.id DESC")
    names = {v["vendor_id"]: v["legal_name"] for v in vendors}
    for p in pos:
        p["vendor_name"] = names.get(p["vendor_id"])
        p["invoiced"] = round(sum(l["total"] for l in ledger if l["po_number"] == p["po_number"]), 2)
        p["remaining"] = round(p["total"] - p["invoiced"], 2)
        p["lines"] = [l for l in lines if l["po_number"] == p["po_number"]]
    return {"vendors": vendors, "purchase_orders": pos, "ledger": ledger,
            "rules_yaml": CONFIG_FILE.read_text(encoding="utf-8"), "rules": config.rules()}


@app.post("/api/admin/reset")
def reset(clear_runs: bool = False):
    db.reset_demo_data(clear_runs=clear_runs)
    return {"ok": True, "cleared_runs": clear_runs}


@app.post("/api/admin/reload-rules")
def reload_rules():
    try:
        config.load_rules()
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    return {"ok": True}


# ------------------------------------------------------------- the web UI --

if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
def spa(path: str):
    """Any non-API URL returns the React app (it does its own routing)."""
    if path.startswith("api/"):
        raise HTTPException(404)
    root = FRONTEND_DIST.resolve()
    f = (root / path).resolve()
    if path and f.is_file() and root in f.parents:  # never serve files outside the UI folder
        return FileResponse(f)
    index = FRONTEND_DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse({"message": "API is running. Build the UI with: cd frontend && npm install && npm run build"})
