# app/nodes/composer.py
"""Composer: render the verified state into the required discharge-summary
sections. Never fills a blank — missing fields show the MISSING flag, conflicts
show every source and the CONFLICT flag. Output is always labeled a DRAFT."""
from __future__ import annotations

import json
from pathlib import Path

from app.schemas import (CONFLICT_FLAG, DischargeSummary, FieldStatus,
                         MISSING_FLAG, SourcedField, StepRecord)
from app.state import AgentState


def _fv(field: SourcedField) -> str:
    return field.display()


def _list(fields: list[SourcedField]) -> str:
    sourced = [f for f in fields if f.status == FieldStatus.SOURCED and f.value]
    if not sourced:
        return f"- {MISSING_FLAG}"
    return "\n".join(f"- {f.value}" for f in sourced)


def render_markdown(s: DischargeSummary) -> str:
    lines: list[str] = []
    lines.append(f"# Discharge Summary DRAFT — Patient {s.patient_id}")
    lines.append("> **This is a DRAFT for clinician review. Not an auto-finalized "
                 "clinical document.**\n")

    lines.append("## Patient Demographics")
    lines.append(_fv(s.demographics))
    lines.append("\n## Admission & Discharge Dates")
    lines.append(f"- Admission: {_fv(s.admission_date)}")
    lines.append(f"- Discharge: {_fv(s.discharge_date)}")

    lines.append("\n## Principal Diagnosis")
    lines.append(_fv(s.principal_diagnosis))
    lines.append("\n## Secondary Diagnoses")
    lines.append(_list(s.secondary_diagnoses))

    lines.append("\n## Hospital Course")
    lines.append(_fv(s.hospital_course))
    lines.append("\n## Procedures")
    lines.append(_list(s.procedures))

    lines.append("\n## Discharge Medications")
    if s.discharge_medications:
        for m in s.discharge_medications:
            parts = [m.name, m.dose or "", m.frequency or "", m.duration or ""]
            lines.append("- " + " | ".join(p for p in parts if p))
    else:
        lines.append(f"- {MISSING_FLAG}")

    lines.append("\n## Medication Reconciliation (admission → discharge)")
    if s.medication_reconciliation.items:
        for it in s.medication_reconciliation.items:
            flag = "  ⚠️ FLAG FOR RECONCILIATION" if it.flagged else ""
            reason = f" (reason: {it.note})" if it.note else ""
            lines.append(f"- {it.name}: {it.change.value}{reason}{flag}")
    else:
        lines.append(f"- {MISSING_FLAG}")

    lines.append("\n## Allergies")
    lines.append(_fv(s.allergies))

    lines.append("\n## Follow-up Instructions")
    lines.append(_fv(s.follow_up))

    lines.append("\n## Pending Results")
    lines.append(_list(s.pending_results))

    lines.append("\n## Discharge Condition")
    lines.append(_fv(s.discharge_condition))

    if s.conflicts:
        lines.append("\n## ⚠️ Conflicts — " + CONFLICT_FLAG)
        for c in s.conflicts:
            lines.append(f"- **{c.field}**: " + "; ".join(
                f"{src.value} (\"{src.source_quote}\" @ {src.location})" for src in c.sources))
            if c.note:
                lines.append(f"  - {c.note}")

    if s.escalations:
        lines.append("\n## ⚠️ Escalations to Clinician")
        for e in s.escalations:
            lines.append(f"- [{e.severity}/{e.category}] {e.reason} — evidence: {e.evidence}")

    return "\n".join(lines) + "\n"


def _incomplete_section(state: AgentState) -> str:
    """Build the INCOMPLETE section listing not-done objectives (for cap-hit drafts)."""
    remaining = [
        f"{o.kind.value}" + (f":{o.target}" if o.target else "")
        for o in state.plan if not o.done
    ]
    lines = ["\n## ⚠️ INCOMPLETE — step cap reached"]
    remaining_str = ", ".join(remaining) if remaining else "(none listed)"
    lines.append(f"Remaining objectives not completed: {remaining_str}")
    lines.append("This draft is partial. All unfilled fields are flagged MISSING/PENDING.")
    return "\n".join(lines) + "\n"


def make_composer_node(drafts_dir, correction_memory_path=None):
    drafts_dir = Path(drafts_dir)

    def composer_node(state: AgentState) -> AgentState:
        state.step_count += 1
        drafts_dir.mkdir(parents=True, exist_ok=True)
        md = render_markdown(state.summary)
        # Append INCOMPLETE section when cap was hit.
        if state.status == "STOPPED_STEP_CAP":
            md = md.rstrip("\n") + "\n" + _incomplete_section(state)
        (drafts_dir / f"{state.patient_id}_draft.md").write_text(md, encoding="utf-8")
        # Optional post-editor: apply learned corrections without touching the raw draft.
        if correction_memory_path is not None:
            _cm_path = Path(correction_memory_path)
            if _cm_path.exists():
                from app.learning.correction_memory import CorrectionMemory
                improved = CorrectionMemory(_cm_path).apply(md)
                (drafts_dir / f"{state.patient_id}_draft.improved.md").write_text(
                    improved, encoding="utf-8")
        (drafts_dir / f"{state.patient_id}_draft.json").write_text(
            json.dumps(state.summary.model_dump(), indent=2, default=str), encoding="utf-8")
        obj = state.next_objective()
        if obj:
            obj.done = True
        # Keep STOPPED_STEP_CAP if already set; only upgrade RUNNING → COMPLETED.
        if state.status == "RUNNING":
            state.status = "COMPLETED"
        state.composed = True
        state.trace.append(StepRecord(
            step=state.step_count, node="composer",
            reasoning="assemble verified fields into required sections",
            action="COMPOSE",
            inputs=f"conflicts={len(state.summary.conflicts)} escalations={len(state.summary.escalations)}",
            result=f"wrote {state.patient_id}_draft.md/.json",
            next_plan="FINISH",
        ))
        return state

    return composer_node
