# app/tools/drug_interactions.py
"""Mock drug-interaction database. Deterministic, offline, rules-based. The agent
decides WHEN to call this; findings must be surfaced and escalated, not buried.
Brand->generic aliases map the messy source names (Oflox, Emeset...) to rules."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

# Map brand / messy names found in the notes to a normalized generic token.
ALIASES = {
    "oflox": "ofloxacin", "oflox tz": "ofloxacin", "ofloxacin": "ofloxacin",
    "emeset": "ondansetron", "ondansetron": "ondansetron", "zedott": "ondansetron",
    "loperamide": "loperamide",
    "raciper": "esomeprazole", "pan": "pantoprazole", "pantoprazole": "pantoprazole",
    "meftal spas": "mefenamic_acid", "meftal": "mefenamic_acid",
    "ultracet": "tramadol_paracetamol",
    "meropenem": "meropenem", "meromac": "meropenem",
}


@dataclass
class InteractionFinding:
    reason: str
    severity: str           # LOW | MEDIUM | HIGH
    drugs: tuple[str, ...]


def _normalize(name: str) -> str:
    key = name.strip().lower()
    return ALIASES.get(key, key)


class DrugInteractionLookupTool:
    name = "drug_interaction_lookup"

    def check(self, meds: list[str], context: Optional[dict] = None) -> list[InteractionFinding]:
        context = context or {}
        norm = {_normalize(m) for m in meds}
        findings: list[InteractionFinding] = []

        # Rule 1: antimotility agent in infectious/inflammatory/bloody-stool colitis.
        if "loperamide" in norm and (
            context.get("infectious_colitis") or context.get("bloody_stool")
        ):
            findings.append(InteractionFinding(
                reason=("Loperamide (antimotility) is contraindicated in infectious / "
                        "inflammatory colitis with blood in stool — risk of toxic megacolon."),
                severity="HIGH",
                drugs=("loperamide",),
            ))

        # Rule 2: ondansetron + fluoroquinolone => additive QT prolongation.
        if "ondansetron" in norm and "ofloxacin" in norm:
            findings.append(InteractionFinding(
                reason="Ondansetron + fluoroquinolone (ofloxacin): additive QT-prolongation risk.",
                severity="MEDIUM",
                drugs=("ondansetron", "ofloxacin"),
            ))

        # Rule 3: NSAID with documented renal concern.
        if "mefenamic_acid" in norm and context.get("renal_concern"):
            findings.append(InteractionFinding(
                reason="NSAID (mefenamic acid) with renal impairment / elevated creatinine — nephrotoxicity risk.",
                severity="MEDIUM",
                drugs=("mefenamic_acid",),
            ))

        return findings
