# tests/nodes/test_planner.py
from app.state import AgentState, Objective, ObjectiveKind
from app.nodes.planner import planner_node, route_after_planner, default_plan


def test_default_plan_covers_all_sections_then_verify_compose():
    plan = default_plan()
    kinds = [o.kind for o in plan]
    assert ObjectiveKind.VERIFY in kinds
    assert ObjectiveKind.COMPOSE in kinds
    assert kinds[-1] == ObjectiveKind.COMPOSE
    assert len(plan) == 11


def test_planner_seeds_plan_when_empty():
    st = AgentState(patient_id="p2", source_segments={"S": "text"})
    out = planner_node(st)
    assert out.plan, "planner should seed a plan"


def test_route_to_extractor_for_extract_objective():
    st = AgentState(patient_id="p2")
    st.plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="diagnoses")]
    assert route_after_planner(st) == "extractor"


def test_route_finish_when_plan_complete():
    st = AgentState(patient_id="p2")
    st.plan = [Objective(kind=ObjectiveKind.VERIFY, done=True)]
    assert route_after_planner(st) == "finish"


def test_route_finish_when_cap_reached():
    st = AgentState(patient_id="p2", max_steps=1)
    st.step_count = 1
    st.plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="diagnoses")]
    assert route_after_planner(st) == "finish"
    assert st.status == "STOPPED_STEP_CAP"


def test_planner_does_not_consume_step_budget():
    st = AgentState(patient_id="p2", source_segments={"S": "text"})
    planner_node(st)
    planner_node(st)
    assert st.step_count == 0  # planner routes; only workers count as steps
