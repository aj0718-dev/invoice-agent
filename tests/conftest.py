"""
Test setup: use a throw-away database, no pauses between stages, and a
fixed 'today' so date checks give the same answer whenever tests run.
These must be set BEFORE the app is imported.
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["RUNTIME_DIR"] = tempfile.mkdtemp(prefix="invoice-tests-")
os.environ["STAGE_PACING_MS"] = "0"
os.environ["APP_TODAY"] = "2026-11-27"
# The AI's re-worded explanation doesn't affect decisions and costs ~30 s per run,
# so it's off for the decision tests (one dedicated test turns it back on).
os.environ["AI_EXPLANATION"] = "0"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
