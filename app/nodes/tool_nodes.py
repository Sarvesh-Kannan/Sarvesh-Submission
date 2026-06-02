# app/nodes/tool_nodes.py
"""Graph nodes that drive the mock tools. `tools_node` runs the drug-interaction
check (resiliently) and stores findings; `escalate_node` pushes conflicts,
interactions, and flagged med changes into the escalation sink + summary."""
from __future__ import annotations

from typing import Callable

from app.schemas import Escalation, StepRecord
from app.state import AgentState
from app.tools.base import call_with_resilience
from app.tools.drug_interactions import DrugInteractionLookupTool
from app.tools.escalation import ClinicianEscalationAction


def make_tools_node(tool: DrugInteractionLookupTool) -> Callable[[AgentState], AgentState]:
    def tools_node(state: AgentState) -> AgentState:
        state.step_count += 1
        meds = [m.name for m in state.summary.discharge_medications]

        # DECIDE whether to call the tool — skip if there are no discharge medications.
        if not meds:
            action = "DECIDE:skip drug_interaction_lookup"
            result = "decided to skip: no discharge medications to check"
            obj = state.next_objective()
            if obj:
                obj.done = True
            state.trace.append(StepRecord(
                step=state.step_count, node="tools",
                reasoning="no discharge medications present; skipping interaction lookup",
                action=action,
                inputs="meds=[] context={}",
                result=result, next_plan="escalate if needed"))
            return state

        context = _derive_context(state)
        res = call_with_resilience(
            lambda: tool.check(meds, context), retries=3, timeout_s=5.0,
            fault_injection=state.fault_injection)
        if res.ok and res.value:
            for finding in res.value:
                state.summary.escalations.append(Escalation(
                    category="INTERACTION", severity=finding.severity,
                    reason=finding.reason, evidence=", ".join(finding.drugs)))
            result = f"{len(res.value)} interaction finding(s)"
        elif res.ok:
            result = "no interactions found"
        else:
            result = f"tool failed after {res.attempts} attempt(s): {res.error} (reported, not fabricated)"
        obj = state.next_objective()
        if obj:
            obj.done = True
        state.trace.append(StepRecord(
            step=state.step_count, node="tools",
            reasoning="check discharge meds for interactions/contraindications",
            action="RUN_TOOL:drug_interaction_lookup",
            inputs=f"meds={meds} context={context}",
            result=result, next_plan="verify + escalate"))
        return state
    return tools_node


def _derive_context(state: AgentState) -> dict:
    """Infer interaction context from the source text (e.g. bloody stool/colitis)."""
    blob = " ".join(state.source_segments.values()).lower()
    return {
        "infectious_colitis": "colitis" in blob,
        "bloody_stool": "red blood cells" in blob or "blood in stool" in blob,
        "renal_concern": "creatinine" in blob and ("1.65" in blob or "elevated" in blob),
    }


def make_escalate_node(sink: ClinicianEscalationAction) -> Callable[[AgentState], AgentState]:
    def escalate_node(state: AgentState) -> AgentState:
        state.step_count += 1
        # Snapshot pre-existing escalations (INTERACTION items from tools_node)
        # BEFORE we append new ones, so newly-added items can never be double-persisted.
        pre_existing = list(state.summary.escalations)
        raised = 0
        # Conflicts -> escalations
        for c in state.summary.conflicts:
            esc = Escalation(category="CONFLICT", severity="HIGH",
                             reason=f"Conflicting values for {c.field}",
                             evidence="; ".join(f"{s.value}@{s.location}" for s in c.sources))
            state.summary.escalations.append(esc)
            sink.raise_escalation(esc)
            raised += 1
        # Flagged med changes -> escalations
        for it in state.summary.medication_reconciliation.items:
            if it.flagged:
                esc = Escalation(category="MED_CHANGE", severity="MEDIUM",
                                 reason=f"{it.change.value} without documented reason: {it.name}",
                                 evidence=it.name)
                state.summary.escalations.append(esc)
                sink.raise_escalation(esc)
                raised += 1
        # Pre-existing interaction escalations -> persist to sink (iterate snapshot,
        # not live list, to prevent double-persisting any newly-added items above).
        for esc in pre_existing:
            if esc.category == "INTERACTION":
                sink.raise_escalation(esc)
                raised += 1
        obj = state.next_objective()
        if obj:
            obj.done = True
        state.trace.append(StepRecord(
            step=state.step_count, node="escalate",
            reasoning="surface conflicts, interactions, and unexplained med changes",
            action="ESCALATE", inputs=f"conflicts={len(state.summary.conflicts)}",
            result=f"raised {raised} escalation(s)", next_plan="compose draft"))
        return state
    return escalate_node
