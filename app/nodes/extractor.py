# app/nodes/extractor.py
"""Extractor node: ask the LLM to pull a target section's fields, each WITH a
verbatim source_quote. We only set the fields we recognize; the verifier proves
the quotes. Unknown/empty results are recorded in the trace, never invented."""
from __future__ import annotations

from typing import Callable

from app.llm import LLMClient
from app.schemas import FieldStatus, MedicationEntry, SourcedField, StepRecord
from app.state import AgentState

# Map the planner's section target -> which summary fields the LLM should fill.
SECTION_FIELDS = {
    "demographics": ["demographics", "admission_date", "discharge_date"],
    "diagnoses": ["principal_diagnosis", "secondary_diagnoses"],
    "course": ["hospital_course", "procedures", "discharge_condition"],
    "allergies": ["allergies"],
    "followup": ["follow_up", "pending_results"],
}

_PROMPT = """You are a clinical information extractor. From the SOURCE TEXT below,
extract ONLY the requested fields. For EACH field you MUST return a verbatim
`source_quote` copied exactly from the source. If a field is not present, DO NOT
include it (do not guess).

Requested fields: {fields}

Return strict JSON:
{{"fields": [{{"field": "<name>", "value": "<normalized value>",
  "source_quote": "<verbatim quote from source>", "location": "{location}"}}]}}

SOURCE TEXT ({location}):
{source}
"""

_LIST_FIELDS = {"secondary_diagnoses", "procedures", "pending_results"}

_MED_PROMPT = """You are reconciling medications. From the SOURCE TEXT, extract TWO lists:
1) admission_medications: drugs the patient was on at admission / during inpatient stay
   (home meds + inpatient IV/oral drug charts).
2) discharge_medications: drugs prescribed at discharge.
For EACH medication you MUST include a verbatim `source_quote` copied exactly from the
source. Do NOT invent a medication that is not written in the source.

Return strict JSON:
{{"admission_medications": [{{"name": "...", "dose": "...", "frequency": "...",
  "duration": "...", "source_quote": "<verbatim>", "location": "..."}}],
  "discharge_medications": [ ...same shape... ]}}

SOURCE TEXT:
{source}
"""


def _to_med(rec: dict) -> MedicationEntry:
    return MedicationEntry(
        name=rec.get("name") or "UNKNOWN",
        dose=rec.get("dose"), frequency=rec.get("frequency"),
        duration=rec.get("duration"), source_quote=rec.get("source_quote"),
        location=rec.get("location"))


def make_extractor_node(client: LLMClient) -> Callable[[AgentState], AgentState]:
    def extractor_node(state: AgentState) -> AgentState:
        state.step_count += 1
        obj = state.next_objective()
        target = obj.target if obj else "diagnoses"

        if target == "medications":
            source = "\n\n".join(f"[{k}]\n{v}" for k, v in state.source_segments.items())
            data = client.complete_json("extract", _MED_PROMPT.format(source=source))
            data = data if isinstance(data, dict) else {}
            adm = [_to_med(r) for r in data.get("admission_medications", []) or []]
            dis = [_to_med(r) for r in data.get("discharge_medications", []) or []]
            state.admission_medications.extend(adm)
            state.summary.discharge_medications.extend(dis)
            if obj:
                obj.done = True
            state.trace.append(StepRecord(
                step=state.step_count, node="extractor",
                reasoning="extract admission + discharge medication lists with provenance",
                action="EXTRACT_SECTION:medications",
                inputs=f"segments={list(state.source_segments.keys())}",
                result=f"admission={len(adm)} discharge={len(dis)} medication(s)",
                next_plan="verify medication quotes, then reconcile"))
            return state

        wanted = SECTION_FIELDS.get(target, [])
        # Provide the whole document; the model cites which location it used.
        source = "\n\n".join(f"[{k}]\n{v}" for k, v in state.source_segments.items())
        prompt = _PROMPT.format(fields=", ".join(wanted),
                                location=", ".join(state.source_segments.keys()),
                                source=source)
        data = client.complete_json("extract", prompt)
        records = (data or {}).get("fields", []) if isinstance(data, dict) else []

        applied = 0
        for rec in records:
            name = rec.get("field")
            if name not in wanted:
                continue
            sf = SourcedField(value=rec.get("value"),
                              source_quote=rec.get("source_quote"),
                              location=rec.get("location"),
                              status=FieldStatus.SOURCED)
            if name in _LIST_FIELDS:
                getattr(state.summary, name).append(sf)
            else:
                setattr(state.summary, name, sf)
            applied += 1

        if obj:
            obj.done = True
        result = f"applied {applied} field(s)" if applied else "no fields extracted"
        state.trace.append(StepRecord(
            step=state.step_count, node="extractor",
            reasoning=f"source section '{target}' for fields: {wanted}",
            action=f"EXTRACT_SECTION:{target}",
            inputs=f"segments={list(state.source_segments.keys())}",
            result=result,
            next_plan="verify extracted fields against source",
        ))
        return state

    return extractor_node
