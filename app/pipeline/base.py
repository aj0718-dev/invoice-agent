"""
Shared building blocks for the pipeline stages.

RuleResult   - the outcome of one business rule (e.g. "vendor_approved")
StageOutput  - what a stage hands back: status, a one-line summary,
               details for the UI, and the rule results it produced
RunContext   - the "folder" that travels through all 7 stages, collecting
               what each stage found (file info, extracted fields, matched
               vendor, matched PO...)
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from ..config import rules

# outcome values
PASS, WARN_NOTE, FAIL, SKIPPED = "pass", "warn", "fail", "skipped"


@dataclass
class RuleResult:
    rule: str                 # id, matches a key in config 'severity'
    title: str                # short human label: "Vendor is on the approved list"
    stage: str                # which stage produced it
    outcome: str              # pass | warn (passed, with a note) | fail | skipped
    detail: str               # plain-English explanation of what was found
    severity: str = ""        # REJECT | HOLD | WARN - filled from config when it fails
    next_action: str | None = None  # what a person should do, if it failed

    @property
    def effect(self) -> str:
        """What this result does to the decision: REJECT, HOLD, WARN or '' (nothing)."""
        if self.outcome == FAIL:
            return self.severity
        if self.outcome == WARN_NOTE:
            return "WARN"
        return ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["effect"] = self.effect
        return d


def rule(rule_id: str, title: str, stage: str, passed: bool | None, detail: str,
         next_action: str | None = None, note: bool = False) -> RuleResult:
    """Helper to build a RuleResult.

    passed=True  -> pass (or 'warn' if note=True: passed but worth noting)
    passed=False -> fail, with severity looked up from config/rules.yaml
    passed=None  -> skipped (couldn't be checked)
    """
    if passed is None:
        outcome = SKIPPED
    elif passed:
        outcome = WARN_NOTE if note else PASS
    else:
        outcome = FAIL
    sev = rules()["severity"].get(rule_id, "HOLD") if outcome == FAIL else ""
    return RuleResult(rule=rule_id, title=title, stage=stage, outcome=outcome,
                      detail=detail, severity=sev,
                      next_action=next_action if outcome == FAIL else None)


@dataclass
class StageOutput:
    summary: str
    details: dict = field(default_factory=dict)
    rules: list[RuleResult] = field(default_factory=list)
    status: str | None = None   # computed from rules if not set: passed | warning | failed | skipped

    def final_status(self) -> str:
        if self.status:
            return self.status
        effects = [r.effect for r in self.rules]
        if any(e in ("REJECT", "HOLD") for e in effects):
            return "failed"
        if any(e == "WARN" for e in effects):
            return "warning"
        if self.rules and all(r.outcome == SKIPPED for r in self.rules):
            return "skipped"
        return "passed"


@dataclass
class RunContext:
    run_id: str
    file_path: str
    file_name: str
    file_bytes: bytes = b""
    file_hash: str = ""
    # filled in by stages
    ingest: dict = field(default_factory=dict)
    extraction: dict = field(default_factory=dict)   # see extract.py for the shape
    vendor: dict | None = None                       # matched vendor row (+ score)
    po: dict | None = None                           # matched PO row (+ balance info)
    all_rules: list[RuleResult] = field(default_factory=list)
    decision: dict = field(default_factory=dict)
    explanation_facts: dict | None = None            # set by decision.py when the AI should reword the explanation
    emit: Any = None                                 # callback for progress messages

    # convenience accessors for extracted values
    def val(self, name: str) -> Any:
        f = self.extraction.get("fields", {}).get(name)
        return f.get("value") if f else None

    def log(self, message: str) -> None:
        """Send a progress line to the Live Run view while a stage is running."""
        if self.emit:
            self.emit(message)
