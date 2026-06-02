# tests/test_graph.py
from app.graph import build_graph, AgentDeps
from app.llm import LLMClient
from app.state import AgentState


def _mock_client():
    client = LLMClient(backend="mock")
    # Extended handler per A-note: return medication lists when the med prompt is used,
    # return a sourced diagnosis for the diagnosis extraction, empty for everything else.
    def handler(prompt):
        if "discharge_medications" in prompt:          # the _MED_PROMPT
            return {"admission_medications": [
                        {"name": "Meropenem", "source_quote": "Meropenem", "location": "S"}],
                    "discharge_medications": [
                        {"name": "Loperamide", "source_quote": "Loperamide", "location": "S"}]}
        if "principal_diagnosis" in prompt:
            return {"fields": [{"field": "principal_diagnosis",
                    "value": "Acute gastroenteritis with dehydration",
                    "source_quote": "ACUTE GASTROENTERITIS WITH DEHYDRATION",
                    "location": "SECTION 1"}]}
        return {"fields": []}
    client.register_mock("extract", handler)
    return client


def test_graph_runs_end_to_end_without_exceeding_cap(tmp_path):
    deps = AgentDeps(client=_mock_client(), drafts_dir=tmp_path / "drafts",
                     escalations_dir=tmp_path / "esc")
    graph = build_graph(deps)
    # Source segment text includes the med quotes + colitis/blood context per A-note
    st = AgentState(patient_id="p2", max_steps=15, source_segments={
        "SECTION 1": ("Primary Diagnosis: ACUTE GASTROENTERITIS WITH DEHYDRATION. "
                      "Meropenem ... Loperamide ... colitis ... red blood cells")})
    final = graph.invoke(st, config={"recursion_limit": 50})
    final = AgentState.model_validate(final)
    assert final.step_count <= final.max_steps
    assert final.status == "COMPLETED"
    assert (tmp_path / "drafts" / "p2_draft.md").exists()


def test_graph_produces_sourced_principal_diagnosis(tmp_path):
    deps = AgentDeps(client=_mock_client(), drafts_dir=tmp_path / "drafts",
                     escalations_dir=tmp_path / "esc")
    graph = build_graph(deps)
    st = AgentState(patient_id="p2", source_segments={
        "SECTION 1": ("Primary Diagnosis: ACUTE GASTROENTERITIS WITH DEHYDRATION. "
                      "Meropenem ... Loperamide ... colitis ... red blood cells")})
    final = AgentState.model_validate(graph.invoke(st, config={"recursion_limit": 50}))
    assert final.summary.principal_diagnosis.value.startswith("Acute gastroenteritis")


def test_graph_cap_hit_still_writes_partial_draft(tmp_path):
    deps = AgentDeps(client=_mock_client(), drafts_dir=tmp_path / "d",
                     escalations_dir=tmp_path / "e")
    graph = build_graph(deps)
    st = AgentState(patient_id="p2", max_steps=3, source_segments={"S1": "x"})
    final = AgentState.model_validate(graph.invoke(st, config={"recursion_limit": 50}))
    assert final.status == "STOPPED_STEP_CAP"
    assert (tmp_path / "d" / "p2_draft.md").exists()   # partial draft STILL written
