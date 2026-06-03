"""diagnose_graph.py — prove the LangGraph pipeline carries extracted data all the
way to the FastAPI payload (no silent None-overwrite between nodes).

Runs the REAL supervisor graph on patient_2's REAL source text. The only thing
mocked is the LLM *extraction call*, which returns fields whose `source_quote` is a
genuine substring of the chart — so the no-fabrication verifier KEEPS them (exactly
as it would for a real Gemini extraction). If the pipeline were dropping data, these
assertions would fail.

    python diagnose_graph.py            # deterministic mock extraction (no key/quota)
    python diagnose_graph.py --gemini   # real Gemini extraction (uses your key)
"""
from __future__ import annotations

import json
import sys

from app.api import service
from app.llm import LLMClient

# Quotes below are copied verbatim from data/patients/patient_2/source_notes.md, so
# the verifier's substring check passes and the fields are retained.
def _mock_extract(prompt: str) -> dict:
    if "discharge_medications" in prompt:  # the medication-reconciliation prompt
        return {
            "admission_medications": [
                {"name": "Meropenem", "dose": "1g", "frequency": "q8h", "duration": None,
                 "source_quote": "INJ. MEROMAC (Meropenem) 1g IV", "location": "SECTION 5"},
                {"name": "Pantoprazole", "dose": "40mg", "frequency": "OD", "duration": None,
                 "source_quote": "INJ. PAN (Pantoprazole) 40mg IV", "location": "SECTION 5"},
            ],
            "discharge_medications": [
                {"name": "Raciper", "dose": "40MG", "frequency": "1-0-0", "duration": "7 Days",
                 "source_quote": "TAB. RACIPER 40MG", "location": "SECTION 1"},
                {"name": "Loperamide", "dose": "2MG", "frequency": "1-0-1", "duration": "5 Days",
                 "source_quote": "TAB. LOPERAMIDE 2MG", "location": "SECTION 1"},
            ],
        }
    fields = []
    if "principal_diagnosis" in prompt:
        fields = [
            {"field": "principal_diagnosis", "value": "Acute gastroenteritis with dehydration",
             "source_quote": "ACUTE GASTROENTERITIS WITH DEHYDRATION", "location": "SECTION 1"},
            {"field": "secondary_diagnoses", "value": "Urinary tract infection",
             "source_quote": "URINARY TRACT INFECTION", "location": "SECTION 1"},
        ]
    elif "hospital_course" in prompt:
        fields = [
            {"field": "discharge_condition", "value": "Hemodynamically stable",
             "source_quote": "Hemodynamically stable", "location": "SECTION 1"},
        ]
    return {"fields": fields}


def main() -> int:
    use_gemini = "--gemini" in sys.argv
    if use_gemini:
        client = LLMClient(backend="gemini")
        print(f"[diagnostic] backend=gemini model={client.model}\n")
    else:
        client = LLMClient(backend="mock")
        client.register_mock("extract", _mock_extract)
        print("[diagnostic] backend=mock with deterministic, source-grounded extraction\n")

    # run_to_completion is EXACTLY what POST /api/process_patient calls, so this also
    # exercises the FastAPI serialization path.
    result = service.run_to_completion("patient_2", client, no_vision=True)

    # 1) the payload must be clean, JSON-serializable (no LangGraph objects leaking)
    payload = json.dumps(result)  # raises if anything is non-serializable
    summary = result["summary"]

    # Hard checks are model-independent proofs that the pipeline carries data.
    # (discharge_condition is intentionally NOT a hard check: whether a given field
    # is SOURCED depends on what the LLM returned and whether its quote verifies —
    # a MISSING here is the no-fabrication guardrail, not a dropped field.)
    checks = [
        ("principal_diagnosis survived extraction -> verifier -> draft -> payload",
         summary["principal_diagnosis"]["status"] == "SOURCED"
         and bool(summary["principal_diagnosis"]["value"])),
        ("discharge_medications populated",
         len(summary["discharge_medications"]) >= 2),
        ("medication_reconciliation computed from the lists",
         len(summary["medication_reconciliation"]["items"]) >= 1),
        ("conflicts still detected (serum_sodium)",
         any(c["field"] == "serum_sodium" for c in result["conflicts"])),
        ("FastAPI payload is clean JSON (no LangGraph objects leaked)",
         isinstance(payload, str) and len(payload) > 0),
    ]

    print(f"status={result['status']}  steps={result['steps']}/{result['max_steps']}  "
          f"conflicts={len(result['conflicts'])}  escalations={len(result['escalations'])}\n")
    print("EXTRACTED FIELDS THAT REACHED THE FINAL DRAFT NODE + API PAYLOAD")
    print(f"  principal_diagnosis : {summary['principal_diagnosis']['value']!r} "
          f"[{summary['principal_diagnosis']['status']}]")
    print(f"  discharge_condition : {summary['discharge_condition']['value']!r} "
          f"[{summary['discharge_condition']['status']}]")
    print(f"  discharge_meds      : {[m['name'] for m in summary['discharge_medications']]}")
    print(f"  med_reconciliation  : "
          f"{[(i['name'], i['change'], 'FLAG' if i['flagged'] else 'ok') for i in summary['medication_reconciliation']['items']]}\n")

    ok = True
    for label, passed in checks:
        print(f"  [{'PASS' if passed else 'FAIL'}] {label}")
        ok = ok and bool(passed)

    print("\n" + ("ALL CHECKS PASSED — the graph carries extracted data through to the "
                  "FastAPI JSON; no data-passing failure." if ok else
                  "FAILURE — data was dropped between nodes."))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
