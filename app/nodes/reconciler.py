# app/nodes/reconciler.py
"""Medication reconciliation: diff admission/home meds against discharge meds.
Anything added/stopped/changed WITHOUT a documented reason is flagged for the
clinician rather than silently resolved."""
from __future__ import annotations

from app.schemas import (MedChangeType, MedicationEntry, MedReconItem,
                         StepRecord)
from app.state import AgentState
from app.tools.drug_interactions import _normalize


def _key(entry: MedicationEntry) -> str:
    return _normalize(entry.name)


def reconcile(admission: list[MedicationEntry], discharge: list[MedicationEntry],
              reasons: dict[str, str]) -> list[MedReconItem]:
    adm = {_key(e): e for e in admission}
    dis = {_key(e): e for e in discharge}
    # reasons may be keyed by raw or normalized name; normalize keys.
    norm_reasons = {_normalize(k): v for k, v in reasons.items()}
    items: list[MedReconItem] = []

    for key in sorted(set(adm) | set(dis)):
        a, d = adm.get(key), dis.get(key)
        if a and d:
            changed = (a.dose != d.dose) or (a.frequency != d.frequency)
            change = MedChangeType.CHANGED if changed else MedChangeType.CONTINUED
        elif d and not a:
            change = MedChangeType.ADDED
        else:
            change = MedChangeType.STOPPED
        documented = key in norm_reasons
        flagged = change in (MedChangeType.ADDED, MedChangeType.STOPPED,
                             MedChangeType.CHANGED) and not documented
        items.append(MedReconItem(
            name=(d or a).name, change=change, admission=a, discharge=d,
            reason_documented=documented, flagged=flagged,
            note=norm_reasons.get(key),
        ))
    return items


def reconciler_node(state: AgentState) -> AgentState:
    state.step_count += 1
    items = reconcile(state.admission_medications,
                      state.summary.discharge_medications, reasons={})
    state.summary.medication_reconciliation.items = items
    flagged = sum(1 for i in items if i.flagged)
    obj = state.next_objective()
    if obj:
        obj.done = True
    state.trace.append(StepRecord(
        step=state.step_count, node="reconciler",
        reasoning="diff admission vs discharge meds; flag undocumented changes",
        action="RECONCILE",
        inputs=f"{len(items)} reconciled medication(s)",
        result=f"{flagged} change(s) flagged for clinician review",
        next_plan="run interaction check on discharge meds",
    ))
    return state
