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
