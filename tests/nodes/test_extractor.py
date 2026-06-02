# tests/nodes/test_extractor.py
from app.state import AgentState, Objective, ObjectiveKind
from app.llm import LLMClient
from app.nodes.extractor import make_extractor_node


def _client_returning(records):
    client = LLMClient(backend="mock")
    client.register_mock("extract", lambda prompt: {"fields": records})
    return client


def test_extractor_writes_sourced_fields_for_diagnoses():
    client = _client_returning([
        {"field": "principal_diagnosis", "value": "Acute gastroenteritis with dehydration",
         "source_quote": "ACUTE GASTROENTERITIS WITH DEHYDRATION", "location": "SECTION 1"},
    ])
    node = make_extractor_node(client)
    st = AgentState(patient_id="p2",
                    source_segments={"SECTION 1": "Primary Diagnosis: ACUTE GASTROENTERITIS WITH DEHYDRATION"})
    st.plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="diagnoses")]
    out = node(st)
    assert out.summary.principal_diagnosis.value.startswith("Acute gastroenteritis")
    assert out.summary.principal_diagnosis.source_quote == "ACUTE GASTROENTERITIS WITH DEHYDRATION"
    assert out.plan[0].done
    assert out.step_count == 1


def test_extractor_handles_llm_returning_none_without_crash():
    client = LLMClient(backend="mock")
    client.register_mock("extract", lambda prompt: None)
    node = make_extractor_node(client)
    st = AgentState(patient_id="p2", source_segments={"S": "text"})
    st.plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="diagnoses")]
    out = node(st)
    assert out.plan[0].done           # objective consumed
    assert "no fields" in out.trace[-1].result.lower()

from app.schemas import MedicationEntry  # noqa: E402 (adding import at bottom)


def test_extractor_populates_medication_lists():
    client = LLMClient(backend="mock")
    client.register_mock("extract", lambda prompt: {
        "admission_medications": [
            {"name": "Meropenem", "dose": "1g", "frequency": "q8h", "duration": None,
             "source_quote": "INJ. MEROMAC (Meropenem) 1g IV", "location": "SECTION 5"}],
        "discharge_medications": [
            {"name": "Loperamide", "dose": "2mg", "frequency": "1-0-1", "duration": "5 Days",
             "source_quote": "TAB. LOPERAMIDE 2MG", "location": "SECTION 1"}],
    })
    node = make_extractor_node(client)
    st = AgentState(patient_id="p2", source_segments={
        "SECTION 5": "INJ. MEROMAC (Meropenem) 1g IV",
        "SECTION 1": "TAB. LOPERAMIDE 2MG"})
    st.plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="medications")]
    out = node(st)
    assert any(m.name == "Meropenem" for m in out.admission_medications)
    assert any(m.name == "Loperamide" for m in out.summary.discharge_medications)
    assert out.plan[0].done and out.step_count == 1
