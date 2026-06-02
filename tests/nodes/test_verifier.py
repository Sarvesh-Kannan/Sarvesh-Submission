# tests/nodes/test_verifier.py
from app.state import AgentState, Objective, ObjectiveKind
from app.schemas import FieldStatus, SourcedField
from app.nodes.verifier import verifier_node, quote_supported


def test_quote_supported_normalizes_whitespace_and_case():
    src = "Serum sodium flagged critically low at 128.00 mmol/L"
    assert quote_supported("sodium ... ", src) is False
    assert quote_supported("serum SODIUM flagged", src) is True


def _state_with_field(value, quote, location, segments):
    st = AgentState(patient_id="p2", source_segments=segments)
    st.summary.principal_diagnosis = SourcedField(
        value=value, source_quote=quote, location=location, status=FieldStatus.SOURCED)
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    return st


def test_unsupported_quote_is_forced_missing():
    st = _state_with_field("Sepsis", "patient has sepsis", "SECTION 1",
                           {"SECTION 1": "Primary Diagnosis: ACUTE GASTROENTERITIS"})
    out = verifier_node(st)
    assert out.summary.principal_diagnosis.status == FieldStatus.MISSING


def test_supported_quote_is_kept():
    st = _state_with_field("Acute gastroenteritis", "ACUTE GASTROENTERITIS", "SECTION 1",
                           {"SECTION 1": "Primary Diagnosis: ACUTE GASTROENTERITIS"})
    out = verifier_node(st)
    assert out.summary.principal_diagnosis.status == FieldStatus.SOURCED


def test_conflicting_sodium_values_recorded_as_conflict():
    st = AgentState(patient_id="p2", source_segments={
        "SECTION 1": "Serum sodium flagged critically low at 128.00 mmol/L",
        "SECTION 4": "Serum Electrolytes: Sodium: 127.00 mmol/L ... [Na+]: 114 mmol/L",
    })
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    assert any(c.field == "serum_sodium" for c in out.summary.conflicts)
    conflict = next(c for c in out.summary.conflicts if c.field == "serum_sodium")
    assert len(conflict.sources) >= 2
