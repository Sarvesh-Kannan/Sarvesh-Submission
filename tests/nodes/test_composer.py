# tests/nodes/test_composer.py
from app.state import AgentState
from app.schemas import (FieldStatus, SourcedField, Conflict, ConflictSource,
                         MISSING_FLAG, CONFLICT_FLAG)
from app.nodes.composer import render_markdown


REQUIRED_HEADINGS = [
    "Patient Demographics", "Admission", "Discharge", "Principal Diagnosis",
    "Secondary Diagnoses", "Hospital Course", "Procedures",
    "Discharge Medications", "Medication Reconciliation", "Allergies",
    "Follow-up", "Pending Results", "Discharge Condition",
]


def _state():
    st = AgentState(patient_id="p2", source_segments={"S": "x"})
    st.summary.principal_diagnosis = SourcedField(
        value="Acute gastroenteritis", source_quote="x", location="S",
        status=FieldStatus.SOURCED)
    return st


def test_all_required_sections_present():
    md = render_markdown(_state().summary)
    for h in REQUIRED_HEADINGS:
        assert h in md, f"missing section: {h}"


def test_missing_field_renders_flag():
    md = render_markdown(_state().summary)  # allergies never set
    assert MISSING_FLAG in md


def test_conflict_renders_all_sources_and_flag():
    st = _state()
    st.summary.conflicts.append(Conflict(field="serum_sodium", sources=[
        ConflictSource(value="128", source_quote="sodium 128", location="S1"),
        ConflictSource(value="114", source_quote="Na 114", location="S4"),
    ]))
    md = render_markdown(st.summary)
    assert CONFLICT_FLAG in md
    assert "128" in md and "114" in md


def test_draft_always_marked_as_draft_for_review():
    md = render_markdown(_state().summary)
    assert "DRAFT" in md.upper()
    assert "clinician review" in md.lower()
