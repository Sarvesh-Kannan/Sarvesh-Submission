# tests/tools/test_escalation.py
import json
from app.tools.escalation import ClinicianEscalationAction
from app.schemas import Escalation


def test_escalation_records_and_returns_ticket(tmp_path):
    sink = ClinicianEscalationAction(log_path=tmp_path / "esc.jsonl")
    esc = Escalation(category="CONFLICT", severity="HIGH",
                     reason="Na disagreement", evidence="128 vs 114")
    ticket = sink.raise_escalation(esc)
    assert ticket["category"] == "CONFLICT"
    assert sink.count() == 1


def test_multiple_escalations_accumulate_on_disk(tmp_path):
    sink = ClinicianEscalationAction(log_path=tmp_path / "esc.jsonl")
    sink.raise_escalation(Escalation(category="INTERACTION", severity="HIGH",
                                     reason="r1", evidence="e1"))
    sink.raise_escalation(Escalation(category="MED_CHANGE", severity="MEDIUM",
                                     reason="r2", evidence="e2"))
    lines = (tmp_path / "esc.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[1])["category"] == "MED_CHANGE"
