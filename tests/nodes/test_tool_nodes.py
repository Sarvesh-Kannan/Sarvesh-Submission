# tests/nodes/test_tool_nodes.py
from app.state import AgentState, Objective, ObjectiveKind
from app.nodes.tool_nodes import make_tools_node
from app.tools.drug_interactions import DrugInteractionLookupTool


def test_tools_node_skips_when_no_meds():
    node = make_tools_node(DrugInteractionLookupTool())
    st = AgentState(patient_id="p2")
    st.plan = [Objective(kind=ObjectiveKind.RUN_TOOL, target="drug_interaction_lookup")]
    out = node(st)
    assert "skip" in out.trace[-1].result.lower()


def test_tools_node_flags_loperamide_in_colitis():
    from app.schemas import MedicationEntry
    node = make_tools_node(DrugInteractionLookupTool())
    st = AgentState(patient_id="p2", source_segments={"S": "colitis; red blood cells"})
    st.summary.discharge_medications = [MedicationEntry(name="loperamide")]
    st.plan = [Objective(kind=ObjectiveKind.RUN_TOOL, target="drug_interaction_lookup")]
    out = node(st)
    assert any(e.category == "INTERACTION" for e in out.summary.escalations)
