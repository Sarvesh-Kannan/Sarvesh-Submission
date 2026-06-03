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

from app.schemas import MedicationEntry  # noqa: E402


def test_verifier_drops_medication_with_unsupported_quote():
    st = AgentState(patient_id="p2", source_segments={"S1": "TAB. LOPERAMIDE 2MG"})
    st.summary.discharge_medications = [
        MedicationEntry(name="Loperamide", source_quote="TAB. LOPERAMIDE 2MG", location="S1"),
        MedicationEntry(name="Ghostpill", source_quote="TAB. GHOSTPILL 5MG", location="S1"),
    ]
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    names = [m.name for m in out.summary.discharge_medications]
    assert "Loperamide" in names
    assert "Ghostpill" not in names  # unsupported quote -> dropped, not fabricated


def test_sodium_conflict_captures_value_after_long_phrase():
    st = AgentState(patient_id="p2", source_segments={
        "S1": "Serum sodium flagged critically low at 128.00 mmol/L",
        "S4": "Sodium: 127.00 mmol/L ... [Na+]: 114 mmol/L"})
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    conflict = next(c for c in out.summary.conflicts if c.field == "serum_sodium")
    values = {round(float(s.value)) for s in conflict.sources}
    assert {128, 127, 114}.issubset(values)


def test_uti_vs_negative_culture_conflict_detected():
    st = AgentState(patient_id="p2", source_segments={
        "S1": "Primary Diagnosis: URINARY TRACT INFECTION",
        "S4": "Final Confirmed Report: NO SIGNIFICANT BACTERIURIA"})
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    assert any(c.field == "uti_vs_urine_culture" for c in out.summary.conflicts)


def test_detects_competing_principal_diagnoses():
    st = AgentState(patient_id="p2", source_segments={
        "summary": "Diagnosis: ACUTE GASTROENTERITIS; URINARY TRACT INFECTION",
        "er": "Diagnosis: DKA",
        "ct": "Impression: acute pyelonephritis",
        "sero": "Widal: Salmonella typhi O positive"})
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    c = next(c for c in out.summary.conflicts if c.field == "principal_diagnosis_disagreement")
    labels = {s.value for s in c.sources}
    assert len(labels) >= 3        # gastroenteritis, DKA, pyelonephritis, enteric fever


def test_detects_history_thyroid_vs_diabetes_conflict():
    st = AgentState(patient_id="p2", source_segments={
        "summary": "Past History: Thyroid disorder on treatment.",
        "adm": "K/C/O Uncontrolled T2DM on medication."})
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    assert any(c.field == "history_disagreement" for c in out.summary.conflicts)


def test_no_diagnosis_conflict_when_single_diagnosis():
    st = AgentState(patient_id="p2", source_segments={"s": "Diagnosis: acute gastroenteritis"})
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    assert not any(c.field == "principal_diagnosis_disagreement" for c in out.summary.conflicts)


def test_no_diagnosis_conflict_when_terms_coexist_in_one_note():
    # A single note listing its own principal + secondary diagnoses is NOT a
    # cross-note disagreement and must not flag (requires >=2 distinct locations).
    st = AgentState(patient_id="p2", source_segments={
        "summary": "Diagnosis: ACUTE GASTROENTERITIS WITH DEHYDRATION; URINARY TRACT INFECTION"})
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    assert not any(c.field == "principal_diagnosis_disagreement" for c in out.summary.conflicts)
