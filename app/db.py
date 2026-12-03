"""
SQLite database: one file, created automatically.

Tables
  vendors          approved vendor master            (seeded from data/seed/vendors.csv)
  purchase_orders  PO headers                        (seeded from purchase_orders.csv)
  po_lines         PO line items                     (seeded from po_lines.csv)
  invoice_ledger   invoices already booked/approved  (seeded from invoice_history.csv,
                   plus every invoice this system APPROVES)
  runs             one row per processed invoice (shown on the Dashboard)
  run_events       the step-by-step event log of each run (drives the Live Run view)
"""
from __future__ import annotations

import csv
import json
import shutil
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import DB_FILE, RUNTIME_DIR, SEED_DIR, UPLOAD_DIR
from .normalize import invoice_number_key

SCHEMA = """
CREATE TABLE IF NOT EXISTS vendors (
    vendor_id TEXT PRIMARY KEY, legal_name TEXT NOT NULL, gstin TEXT,
    city TEXT, state TEXT, category TEXT, status TEXT NOT NULL,
    payment_terms_days INTEGER, contact_email TEXT
);
CREATE TABLE IF NOT EXISTS purchase_orders (
    po_number TEXT PRIMARY KEY, vendor_id TEXT NOT NULL, po_date TEXT,
    description TEXT, department TEXT, status TEXT NOT NULL,
    subtotal REAL, tax_rate_pct REAL, total REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS po_lines (
    po_number TEXT NOT NULL, line_no INTEGER NOT NULL, description TEXT,
    quantity REAL, unit TEXT, unit_price REAL, amount REAL,
    PRIMARY KEY (po_number, line_no)
);
CREATE TABLE IF NOT EXISTS invoice_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vendor_id TEXT NOT NULL, invoice_number TEXT, invoice_number_key TEXT,
    invoice_date TEXT, po_number TEXT, subtotal REAL, tax REAL, total REAL,
    status TEXT, source TEXT NOT NULL DEFAULT 'seed', run_id TEXT, file_hash TEXT,
    posted_at TEXT
);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, finished_at TEXT,
    status TEXT NOT NULL, file_name TEXT, file_path TEXT, file_hash TEXT,
    sample_id TEXT, input_type TEXT, page_count INTEGER,
    vendor_name TEXT, vendor_id TEXT, invoice_number TEXT, invoice_date TEXT,
    po_number TEXT, total REAL, currency TEXT,
    decision TEXT, headline TEXT, duration_ms INTEGER, result_json TEXT
);
CREATE TABLE IF NOT EXISTS run_events (
    run_id TEXT NOT NULL, seq INTEGER NOT NULL, ts TEXT NOT NULL,
    type TEXT NOT NULL, stage TEXT, payload_json TEXT,
    PRIMARY KEY (run_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_ledger_vendor ON invoice_ledger(vendor_id);
CREATE INDEX IF NOT EXISTS idx_runs_created ON runs(created_at);
"""

_write_lock = threading.Lock()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_FILE, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def session():
    """`with session() as db:` - commits on success, always closes."""
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


@contextmanager
def write_session():
    """Like session(), but only one writer at a time (SQLite allows one)."""
    with _write_lock:
        with session() as conn:
            yield conn


def _read_csv(name: str) -> list[dict]:
    with open(SEED_DIR / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def init_db(reset_reference: bool = False) -> None:
    """Create tables. Seed reference data if empty, or if reset_reference=True."""
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with write_session() as db:
        db.executescript(SCHEMA)
        empty = db.execute("SELECT COUNT(*) FROM vendors").fetchone()[0] == 0
        if empty or reset_reference:
            _seed(db)


def _seed(db: sqlite3.Connection) -> None:
    db.execute("DELETE FROM vendors")
    db.execute("DELETE FROM purchase_orders")
    db.execute("DELETE FROM po_lines")
    db.execute("DELETE FROM invoice_ledger")
    for v in _read_csv("vendors.csv"):
        db.execute("INSERT INTO vendors VALUES (?,?,?,?,?,?,?,?,?)", (
            v["vendor_id"], v["legal_name"], v["gstin"], v["city"], v["state"],
            v["category"], v["status"], int(v["payment_terms_days"]), v["contact_email"]))
    for p in _read_csv("purchase_orders.csv"):
        db.execute("INSERT INTO purchase_orders VALUES (?,?,?,?,?,?,?,?,?)", (
            p["po_number"], p["vendor_id"], p["po_date"], p["description"], p["department"],
            p["status"], float(p["subtotal"]), float(p["tax_rate_pct"]), float(p["total"])))
    for l in _read_csv("po_lines.csv"):
        db.execute("INSERT INTO po_lines VALUES (?,?,?,?,?,?,?)", (
            l["po_number"], int(l["line_no"]), l["description"], float(l["quantity"]),
            l["unit"], float(l["unit_price"]), float(l["amount"])))
    for h in _read_csv("invoice_history.csv"):
        db.execute(
            "INSERT INTO invoice_ledger (vendor_id, invoice_number, invoice_number_key, invoice_date,"
            " po_number, subtotal, tax, total, status, source, posted_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (h["vendor_id"], h["invoice_number"], invoice_number_key(h["invoice_number"]),
             h["invoice_date"], h["po_number"], float(h["subtotal"]), float(h["tax"]),
             float(h["total"]), h["status"], "seed", now_iso()))


def reset_demo_data(clear_runs: bool = False) -> None:
    """Restore vendors / POs / ledger to the seed files. Optionally wipe run history,
    including the uploaded PDFs and page previews stored on disk."""
    init_db(reset_reference=True)
    if clear_runs:
        with write_session() as db:
            db.execute("DELETE FROM run_events")
            db.execute("DELETE FROM runs")
        for folder in UPLOAD_DIR.iterdir():
            if folder.is_dir():
                shutil.rmtree(folder, ignore_errors=True)


def delete_run(run_id: str) -> bool:
    """Remove one run: its history, its uploaded file and previews, and (if it was approved)
    its ledger posting, so the PO balance goes back to what it was. Returns False if unknown."""
    with write_session() as db:
        if not db.execute("SELECT 1 FROM runs WHERE run_id=?", (run_id,)).fetchone():
            return False
        db.execute("DELETE FROM run_events WHERE run_id=?", (run_id,))
        db.execute("DELETE FROM invoice_ledger WHERE run_id=?", (run_id,))
        db.execute("DELETE FROM runs WHERE run_id=?", (run_id,))
    shutil.rmtree(UPLOAD_DIR / run_id, ignore_errors=True)
    return True


# ----------------------------------------------------------- read helpers --

def rows(db, sql: str, params=()) -> list[dict]:
    return [dict(r) for r in db.execute(sql, params).fetchall()]


def row(db, sql: str, params=()) -> dict | None:
    r = db.execute(sql, params).fetchone()
    return dict(r) if r else None


def po_invoiced_amount(db, po_number: str) -> float:
    """How much has already been invoiced (and approved) against this PO."""
    r = db.execute("SELECT COALESCE(SUM(total),0) FROM invoice_ledger WHERE po_number=?",
                   (po_number,)).fetchone()
    return float(r[0])


def add_event(run_id: str, type_: str, stage: str | None, payload: dict) -> int:
    with write_session() as db:
        seq = db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM run_events WHERE run_id=?",
                         (run_id,)).fetchone()[0]
        db.execute("INSERT INTO run_events VALUES (?,?,?,?,?,?)",
                   (run_id, seq, now_iso(), type_, stage, json.dumps(payload, default=str)))
        return seq
