# tests/nodes/test_planner.py
from app.state import AgentState, Objective, ObjectiveKind
from app.nodes.planner import planner_node, route_after_planner, default_plan
from app.schemas import Conflict


def test_default_plan_covers_all_sections_then_verify_compose():
    plan = default_plan()
    kinds = [o.kind for o in plan]
    # 10 seeded objectives: 6 extracts + VERIFY + RECONCILE + RUN_TOOL + COMPOSE
    assert ObjectiveKind.VERIFY in kinds
    assert ObjectiveKind.COMPOSE in kinds
    assert kinds[-1] == ObjectiveKind.COMPOSE
    assert len(plan) == 10
    # No ESCALATE seeded
    assert ObjectiveKind.ESCALATE not in kinds


def test_default_plan_verify_before_reconcile_and_tool():
    plan = default_plan()
    kinds = [o.kind for o in plan]
    verify_idx = kinds.index(ObjectiveKind.VERIFY)
    reconcile_idx = kinds.index(ObjectiveKind.RECONCILE)
    tool_idx = kinds.index(ObjectiveKind.RUN_TOOL)
    assert verify_idx < reconcile_idx
    assert verify_idx < tool_idx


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
    st.composed = True  # Already composed; go to finish
    assert route_after_planner(st) == "finish"


def test_route_finish_when_cap_reached():
    # B2: cap-hit routes to "composer" if not yet composed, to "finish" if already composed
    st = AgentState(patient_id="p2", max_steps=1)
    st.step_count = 1
    st.plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="diagnoses")]
    st.composed = True  # already composed
    assert route_after_planner(st) == "finish"


def test_planner_node_sets_stopped_status_on_cap():
    st = AgentState(patient_id="p2", max_steps=1)
    st.step_count = 1
    st.plan = default_plan()
    planner_node(st)
    assert st.status == "STOPPED_STEP_CAP"


def test_planner_does_not_consume_step_budget():
    st = AgentState(patient_id="p2", source_segments={"S": "text"})
    planner_node(st)
    planner_node(st)
    assert st.step_count == 0  # planner routes; only workers count as steps


def test_planner_inserts_escalation_when_conflicts_present():
    st = AgentState(patient_id="p2")
    st.plan = default_plan()
    st.summary.conflicts.append(Conflict(field="serum_sodium", sources=[]))
    planner_node(st)
    kinds = [o.kind for o in st.plan]
    assert ObjectiveKind.ESCALATE in kinds
    assert kinds.index(ObjectiveKind.ESCALATE) < kinds.index(ObjectiveKind.COMPOSE)


def test_planner_skips_escalation_when_nothing_to_escalate():
    st = AgentState(patient_id="p2")
    st.plan = default_plan()
    planner_node(st)
    assert all(o.kind != ObjectiveKind.ESCALATE for o in st.plan)
