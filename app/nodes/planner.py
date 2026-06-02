# app/nodes/planner.py
"""Planner: the brain of the loop. On first entry it seeds a plan. On every entry
it records a trace step and (via route_after_planner) decides where to go next,
enforcing the hard step cap so the agent can never run forever."""
from __future__ import annotations

from app.schemas import StepRecord
from app.state import AgentState, Objective, ObjectiveKind

_SECTION_TARGETS = ["demographics", "diagnoses", "course", "allergies", "followup"]


def default_plan() -> list[Objective]:
    plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target=t)
            for t in _SECTION_TARGETS]
    plan.append(Objective(kind=ObjectiveKind.RECONCILE))
    plan.append(Objective(kind=ObjectiveKind.RUN_TOOL, target="drug_interaction_lookup"))
    plan.append(Objective(kind=ObjectiveKind.VERIFY))
    plan.append(Objective(kind=ObjectiveKind.ESCALATE))
    plan.append(Objective(kind=ObjectiveKind.COMPOSE))
    return plan


def planner_node(state: AgentState) -> AgentState:
    state.step_count += 1
    if not state.plan:
        state.plan = default_plan()
        reasoning = "no plan yet; seed full extraction+verify+compose plan"
    else:
        nxt = state.next_objective()
        reasoning = (f"continue plan; next objective = {nxt.kind.value}"
                     f"{(':' + nxt.target) if nxt and nxt.target else ''}"
                     if nxt else "plan complete")
    nxt = state.next_objective()
    state.trace.append(StepRecord(
        step=state.step_count, node="planner",
        reasoning=reasoning, action="PLAN",
        inputs=f"step={state.step_count}/{state.max_steps}, remaining={sum(1 for o in state.plan if not o.done)}",
        result=f"chose {nxt.kind.value if nxt else 'FINISH'}",
        next_plan=(nxt.kind.value if nxt else "FINISH"),
    ))
    return state


def route_after_planner(state: AgentState) -> str:
    """Conditional edge target. Enforces the step cap."""
    if state.cap_reached():
        state.status = "STOPPED_STEP_CAP"
        return "finish"
    obj = state.next_objective()
    if obj is None:
        return "finish"
    return {
        ObjectiveKind.EXTRACT_SECTION: "extractor",
        ObjectiveKind.RECONCILE: "reconciler",
        ObjectiveKind.RUN_TOOL: "tools",
        ObjectiveKind.VERIFY: "verifier",
        ObjectiveKind.ESCALATE: "escalate",
        ObjectiveKind.COMPOSE: "composer",
        ObjectiveKind.FINISH: "finish",
    }[obj.kind]
