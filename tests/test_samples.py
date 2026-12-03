"""
End-to-end tests: every sample invoice must get its expected decision
(see test_cases.md / samples/manifest.json), for the expected reason.

Run:  python -m pytest -v
      AI_DISABLED=1 python -m pytest -v   (force the offline reader)

Scanned samples need the AI vision reader; they are skipped when no
GEMINI_API_KEY is configured.
"""
import json
from pathlib import Path

import pytest

from app import db
from app.pipeline import llm, runner

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = json.loads((ROOT / "samples" / "manifest.json").read_text(encoding="utf-8"))


def process(sample_file: str, sample_id: str | None = None) -> dict:
    data = (ROOT / "samples" / sample_file).read_bytes()
    return runner.start_run(data, sample_file, sample_id, wait=True)


def result_of(run_id: str) -> dict:
    with db.session() as c:
        r = db.row(c, "SELECT result_json FROM runs WHERE run_id=?", (run_id,))
    return json.loads(r["result_json"])


@pytest.fixture(autouse=True)
def fresh_data():
    db.init_db()
    db.reset_demo_data(clear_runs=True)


@pytest.mark.parametrize("sample", MANIFEST, ids=[s["id"] for s in MANIFEST])
def test_sample_gets_expected_decision(sample):
    if sample["input_type"] == "scanned" and not llm.available():
        pytest.skip("scanned invoice needs the AI vision reader (no GEMINI_API_KEY)")
    res = result_of(process(sample["file"], sample["id"]))
    d = res["decision"]
    assert d["decision"] == sample["expected_decision"], d["headline"]

    # ...and for the right reason
    flagged = {r["rule"] for r in d["blocking"]} | {r["rule"] for r in d["notes"]}
    for key_rule in sample["key_rules"]:
        assert key_rule in flagged, f"expected rule {key_rule} to be flagged; got {flagged}"
    # every stage reported back
    assert [s["key"] for s in res["stages"]] == [k for k, *_ in runner.STAGES]


def test_split_billing_across_runs():
    """02a closes the PO; re-sending it is a duplicate; 02b afterwards is over budget."""
    first = result_of(process("02a_split_po_within_balance.pdf"))["decision"]
    assert first["decision"] == "APPROVE"
    assert first["po_after"]["remaining_after"] == 0

    again = result_of(process("02a_split_po_within_balance.pdf"))["decision"]
    assert again["decision"] == "REJECT"
    assert {"not_exact_file_duplicate", "invoice_number_unique"} <= {r["rule"] for r in again["blocking"]}

    over = result_of(process("02b_split_po_over_balance.pdf"))["decision"]
    assert over["decision"] == "HOLD"
    assert "within_po_balance" in {r["rule"] for r in over["blocking"]}


def test_hold_and_reject_do_not_touch_ledger():
    with db.session() as c:
        before = c.execute("SELECT COUNT(*) FROM invoice_ledger").fetchone()[0]
    process("03b_near_match_8pct.pdf")    # HOLD
    process("06_unapproved_vendor.pdf")   # REJECT
    with db.session() as c:
        after = c.execute("SELECT COUNT(*) FROM invoice_ledger").fetchone()[0]
    assert before == after


def test_ai_rewording_never_changes_the_decision(monkeypatch):
    """The AI may re-word the explanation after the decision, but the decision stays exactly the same."""
    if not llm.available():
        pytest.skip("needs GEMINI_API_KEY")
    monkeypatch.setenv("AI_EXPLANATION", "1")
    rid = process("03b_near_match_8pct.pdf")
    d = result_of(rid)["decision"]
    assert d["decision"] == "HOLD" and d["explanation_pending"] is False
    assert d["explanation_source"] in ("ai", "template")  # template if the AI was unavailable
    with db.session() as c:
        types = [r["type"] for r in db.rows(c, "SELECT type FROM run_events WHERE run_id=? ORDER BY seq", (rid,))]
    assert types.index("run_completed") < types.index("explanation")  # decision first, wording second


def test_deleting_a_run_removes_its_files_and_undoes_its_approval():
    from app.config import UPLOAD_DIR
    with db.session() as c:
        before = db.po_invoiced_amount(c, "PO-2026-1001")
    rid = process("01_happy_path.pdf")
    assert result_of(rid)["decision"]["decision"] == "APPROVE"
    assert (UPLOAD_DIR / rid).exists()
    assert db.delete_run(rid)
    assert not (UPLOAD_DIR / rid).exists()                     # uploaded PDF + previews gone
    with db.session() as c:
        assert db.row(c, "SELECT 1 FROM runs WHERE run_id=?", (rid,)) is None
        assert db.po_invoiced_amount(c, "PO-2026-1001") == before  # PO balance restored


def test_clear_history_deletes_uploaded_files():
    from app.config import UPLOAD_DIR
    rid = process("06_unapproved_vendor.pdf")
    assert (UPLOAD_DIR / rid).exists()
    db.reset_demo_data(clear_runs=True)
    assert not any(p.is_dir() for p in UPLOAD_DIR.iterdir())


def test_not_a_pdf_is_held_not_crashed():
    rid = runner.start_run(b"hello, this is not a pdf", "notes.txt", wait=True)
    d = result_of(rid)["decision"]
    assert d["decision"] == "HOLD"
    assert d["blocking"][0]["rule"] == "file_readable"
