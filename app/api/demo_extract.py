"""Deterministic, source-grounded extraction for the bundled patient_2 chart.

Used ONLY for offline demos / the required video (set LLM_BACKEND=mock and
DEMO_EXTRACT=1) so the UI shows a populated draft without spending LLM quota.
Every `source_quote` below is a verbatim substring of
data/patients/patient_2/source_notes.md, so the no-fabrication verifier KEEPS the
field — this never bypasses the guardrail (a wrong quote would be dropped to MISSING).
"""
from __future__ import annotations

_LOC = "patient_2 source notes"


def demo_extract_handler(prompt: str) -> dict:
    if "discharge_medications" in prompt:  # the medication-reconciliation prompt
        return {
            "admission_medications": [
                {"name": "Meropenem", "dose": "1g", "frequency": "Every 8 Hours", "duration": None,
                 "source_quote": "INJ. MEROMAC (Meropenem) 1g IV", "location": _LOC},
                {"name": "Pantoprazole", "dose": "40mg", "frequency": "Once Daily", "duration": None,
                 "source_quote": "INJ. PAN (Pantoprazole) 40mg IV", "location": _LOC},
                {"name": "Ondansetron", "dose": "4mg", "frequency": "Three Times Daily", "duration": None,
                 "source_quote": "INJ. EMESET (Ondansetron) 4mg IV", "location": _LOC},
            ],
            "discharge_medications": [
                {"name": "Raciper", "dose": "40MG", "frequency": "1-0-0", "duration": "7 Days",
                 "source_quote": "TAB. RACIPER 40MG", "location": _LOC},
                {"name": "Emeset", "dose": "4MG", "frequency": "1-1-1", "duration": "3 Days",
                 "source_quote": "TAB. EMESET 4MG", "location": _LOC},
                {"name": "Oflox TZ", "dose": None, "frequency": "1-0-1", "duration": "5 Days",
                 "source_quote": "TAB. OFLOX TZ", "location": _LOC},
                {"name": "Zedott", "dose": None, "frequency": "1-1-1", "duration": "3 Days",
                 "source_quote": "TAB. ZEDOTT", "location": _LOC},
                {"name": "Meftal Spas", "dose": None, "frequency": "1 TAB SOS", "duration": None,
                 "source_quote": "TAB. MEFTAL SPAS", "location": _LOC},
                {"name": "Loperamide", "dose": "2MG", "frequency": "1-0-1", "duration": "5 Days",
                 "source_quote": "TAB. LOPERAMIDE 2MG", "location": _LOC},
            ],
        }
    if "principal_diagnosis" in prompt:
        return {"fields": [
            {"field": "principal_diagnosis", "value": "Acute gastroenteritis with dehydration",
             "source_quote": "ACUTE GASTROENTERITIS WITH DEHYDRATION", "location": _LOC},
            {"field": "secondary_diagnoses", "value": "Urinary tract infection",
             "source_quote": "URINARY TRACT INFECTION", "location": _LOC},
        ]}
    if "hospital_course" in prompt:
        return {"fields": [
            {"field": "hospital_course",
             "value": ("Admitted and managed with IV fluid resuscitation, an empirical intravenous "
                       "antibiotic regimen, IV proton pump inhibitors, IV antiemetics and continuous "
                       "supportive care."),
             "source_quote": ("IV fluid resuscitation, empirical intravenous antibiotic regimen, IV "
                              "Proton Pump Inhibitors (PPIs), IV antiemetics, and continuous supportive "
                              "clinical care"),
             "location": _LOC},
            {"field": "procedures", "value": "IV cannulation (20G, left upper extremity)",
             "source_quote": "IV Cannulation established via left upper extremity using a 20G catheter",
             "location": _LOC},
            {"field": "procedures", "value": "CT KUB scan",
             "source_quote": "CT KUB scan completed", "location": _LOC},
            {"field": "discharge_condition", "value": "Hemodynamically stable",
             "source_quote": "Hemodynamically stable", "location": _LOC},
        ]}
    if "follow_up" in prompt:
        return {"fields": [
            {"field": "follow_up",
             "value": ("Return immediately to emergency care for recurrence of fever, loose stools, "
                       "vomiting or profound fatigue; scheduled review on 09.03.2026 for repeat CBC."),
             "source_quote": ("Return immediately to emergency care if there is a recurrence of pyrexia, "
                              "loose stools, active emesis, or profound fatigue"),
             "location": _LOC},
            {"field": "pending_results", "value": "Urine culture and sensitivity — awaited",
             "source_quote": "Urine culture and sensitivity profile remaining awaited", "location": _LOC},
        ]}
    if "demographics" in prompt:  # demographics + admission/discharge dates
        return {"fields": [
            {"field": "admission_date", "value": "26/2/26",
             "source_quote": "26/2/26", "location": _LOC},
            {"field": "discharge_date", "value": "2/3/26",
             "source_quote": "2/3/26", "location": _LOC},
        ]}
    return {"fields": []}


def register_demo_extract(client) -> None:
    client.register_mock("extract", demo_extract_handler)
