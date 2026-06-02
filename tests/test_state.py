# tests/test_state.py
from app.state import AgentState, Objective, ObjectiveKind


def test_state_initializes_with_plan_and_cap():
    st = AgentState(patient_id="p2", source_segments={"labs": "Na 128"})
    assert st.step_count == 0
    assert st.max_steps == 15
    assert st.summary.patient_id == "p2"
    assert st.status == "RUNNING"


def test_next_objective_returns_first_pending():
    st = AgentState(patient_id="p2")
    st.plan = [
        Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="diagnoses", done=True),
        Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="medications"),
    ]
    obj = st.next_objective()
    assert obj is not None and obj.target == "medications"


def test_next_objective_none_when_all_done():
    st = AgentState(patient_id="p2")
    st.plan = [Objective(kind=ObjectiveKind.VERIFY, done=True)]
    assert st.next_objective() is None


def test_cap_reached():
    st = AgentState(patient_id="p2", max_steps=2)
    st.step_count = 2
    assert st.cap_reached()


def test_state_has_admission_medications_list():
    st = AgentState(patient_id="p2")
    assert st.admission_medications == []
