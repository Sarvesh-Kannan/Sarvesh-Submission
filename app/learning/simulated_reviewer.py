# app/learning/simulated_reviewer.py
"""A stand-in clinician with a fixed, deterministic editing policy that is HIDDEN
from the agent. It expands a known set of abbreviations and removes hedging words.
The policy is consistent (so it is learnable) and idempotent (editing an already-
edited draft changes nothing). It never alters numbers or safety flags."""
from __future__ import annotations

import re

# Ordered so multi-word/longer keys are handled before substrings if any overlap.
_ABBREVIATIONS = {
    "PPI": "proton pump inhibitor",
    "IV": "intravenous",
    "BP": "blood pressure",
    "PR": "pulse rate",
    "RR": "respiratory rate",
    "SOS": "as needed",
    "TDS": "three times daily",
    "BD": "twice daily",
    "OD": "once daily",
}
_HEDGES = ["likely", "possibly", "probably"]


class SimulatedReviewer:
    """edit(draft_md) -> edited_md. Deterministic; hidden from the agent."""

    def edit(self, md: str) -> str:
        out = md
        for abbr, full in _ABBREVIATIONS.items():
            out = re.sub(rf"\b{re.escape(abbr)}\b", full, out)
        for hedge in _HEDGES:
            # remove the hedge word (case-insensitive) and collapse the doubled space
            out = re.sub(rf"\b{hedge}\b\s*", "", out, flags=re.IGNORECASE)
        out = re.sub(r"[ \t]{2,}", " ", out)
        return out
