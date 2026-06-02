# app/learning/synth_patients.py
"""Generate synthetic agent-style discharge drafts for the learning experiment.
Each draft uses the same '## Section' markdown shape as the Part 1 composer and
deliberately contains (a) learnable style noise (abbreviations + hedging the hidden
reviewer will normalize) and (b) protected content (numbers + a MISSING flag) that
the correction memory's safety guard must never drop. Deterministic by seed."""
from __future__ import annotations

import random
from dataclasses import dataclass

from app.schemas import MISSING_FLAG

_DIAGNOSES = ["acute gastroenteritis", "urinary tract infection",
              "community acquired pneumonia", "acute pyelonephritis",
              "diabetic ketoacidosis"]
_MEDS = ["PPI 40mg OD", "ondansetron 4mg TDS", "ofloxacin 200mg BD",
         "paracetamol 650mg SOS", "loperamide 2mg BD"]
_HEDGES = ["likely", "possibly", "probably"]


@dataclass
class SyntheticDraft:
    patient_id: str
    draft_md: str


def generate_drafts(n: int, seed: int = 0) -> list[SyntheticDraft]:
    rng = random.Random(seed)
    out: list[SyntheticDraft] = []
    for i in range(n):
        dx = rng.choice(_DIAGNOSES)
        hedge = rng.choice(_HEDGES)
        meds = rng.sample(_MEDS, k=3)
        na = rng.randint(120, 138)
        creat = round(rng.uniform(0.8, 1.7), 2)
        md = (
            f"# Discharge Summary DRAFT - Patient synth_{i:02d}\n"
            f"## Principal Diagnosis\n{hedge} {dx}\n"
            f"## Hospital Course\nPatient given IV fluids and PPI. "
            f"Condition {hedge} improving. BP and PR monitored.\n"
            f"## Discharge Medications\n" + "\n".join(f"- {m}" for m in meds) + "\n"
            f"## Labs\nSodium {na} mmol/L. Creatinine {creat} mg/dL.\n"
            f"## Allergies\n{MISSING_FLAG}\n"
        )
        out.append(SyntheticDraft(patient_id=f"synth_{i:02d}", draft_md=md))
    return out
