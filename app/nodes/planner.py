# app/nodes/planner.py
"""Planner: the brain of the loop. On first entry it seeds a plan. On every entry
it records a trace step and (via route_after_planner) decides where to go next,
enforcing the hard step cap so the agent can never run forever."""
from __future__ import annotations

from app.schemas import StepRecord
from app.state import AgentState, Objective, ObjectiveKind

_SECTION_TARGETS = ["demographics", "diagnoses", "course", "allergies", "followup", "medications"]


def default_plan() -> list[Objective]:
    plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target=t)
            for t in _SECTION_TARGETS]            # 6 extracts incl. "medications"
    plan.append(Objective(kind=ObjectiveKind.VERIFY))
    plan.append(Objective(kind=ObjectiveKind.RECONCILE))
    plan.append(Objective(kind=ObjectiveKind.RUN_TOOL, target="drug_interaction_lookup"))
    plan.append(Objective(kind=ObjectiveKind.COMPOSE))
    return plan


def _needs_escalation(state: AgentState) -> bool:
    s = state.summary
    return bool(s.conflicts
                or any(i.flagged for i in s.medication_reconciliation.items)
                or s.escalations)


def _maybe_insert_escalation(state: AgentState) -> bool:
    """Genuine re-plan: add an ESCALATE step because of what we read. Returns True
    if it inserted one this turn (for tracing)."""
    if any(o.kind == ObjectiveKind.ESCALATE for o in state.plan):
        return False
    compose_idx = next((i for i, o in enumerate(state.plan)
                        if o.kind == ObjectiveKind.COMPOSE and not o.done), None)
    if compose_idx is None or not _needs_escalation(state):
        return False
    state.plan.insert(compose_idx, Objective(kind=ObjectiveKind.ESCALATE))
    return True


def _compose_pending(state: AgentState) -> bool:
    """True if no COMPOSE step has been marked done yet (i.e., no draft written)."""
    return not state.composed


def planner_node(state: AgentState) -> AgentState:
    if not state.plan:
        state.plan = default_plan()
        reasoning = "no plan yet; seed full extraction+verify+compose plan"
    else:
        nxt = state.next_objective()
        reasoning = (f"continue plan; next objective = {nxt.kind.value}"
                     f"{(':' + nxt.target) if nxt and nxt.target else ''}"
                     if nxt else "plan complete")

    inserted = _maybe_insert_escalation(state)
    if inserted:
        reasoning = "re-planning: inserting ESCALATE (found conflicts/flags/interactions)"

    # B2: set terminal status in the NODE (persisted by LangGraph), not in the edge.
    if state.cap_reached() and state.status == "RUNNING":
        state.status = "STOPPED_STEP_CAP"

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
    """Conditional edge target."""
    if state.cap_reached():
        # Do not start new work; write a partial, flagged draft and stop.
        return "composer" if _compose_pending(state) else "finish"
    obj = state.next_objective()
    if obj is None:
        return "composer" if _compose_pending(state) else "finish"
    return {
        ObjectiveKind.EXTRACT_SECTION: "extractor",
        ObjectiveKind.RECONCILE: "reconciler",
        ObjectiveKind.RUN_TOOL: "tools",
        ObjectiveKind.VERIFY: "verifier",
        ObjectiveKind.ESCALATE: "escalate",
        ObjectiveKind.COMPOSE: "composer",
        ObjectiveKind.FINISH: "finish",
    }[obj.kind]
