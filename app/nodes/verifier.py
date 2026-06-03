# app/nodes/verifier.py
"""The no-fabrication gate. For every SOURCED field we PROVE the source_quote is a
real substring of the cited source text; if not, we force it to MISSING. We also
scan for the same logical value disagreeing across segments and record Conflicts
WITHOUT picking a winner."""
from __future__ import annotations

import re

from app.schemas import (Conflict, ConflictSource, FieldStatus, SourcedField,
                         StepRecord)
from app.state import AgentState

_SCALAR_FIELDS = ["demographics", "admission_date", "discharge_date",
                  "principal_diagnosis", "hospital_course", "allergies",
                  "follow_up", "discharge_condition"]
_LIST_FIELDS = ["secondary_diagnoses", "procedures", "pending_results"]


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip().lower()


def quote_supported(quote: str, source: str) -> bool:
    if not quote or not source:
        return False
    return _norm(quote) in _norm(source)


def _verify_field(field: SourcedField, segments: dict[str, str]) -> SourcedField:
    if field.status != FieldStatus.SOURCED:
        return field
    haystack = segments.get(field.location or "", "") or "\n".join(segments.values())
    if not quote_supported(field.source_quote or "", haystack):
        return SourcedField(status=FieldStatus.MISSING)
    return field


# Conflict detection: scan all segments for labeled numeric values.
_SODIUM_RE = re.compile(r"(?:sodium|\bna\+?\b)[^0-9]{0,40}(\d{2,3}(?:\.\d+)?)", re.IGNORECASE)

_UTI_RE = re.compile(r"urinary tract infection|\bUTI\b", re.IGNORECASE)
_NEG_CULTURE_RE = re.compile(
    r"no significant bacteriuria|no growth|sterile|<\s*10[, ]?000\s*CFU", re.IGNORECASE)


def _detect_uti_culture_conflict(segments: dict[str, str]) -> "Conflict | None":
    uti_hit = neg_hit = None
    for loc, text in segments.items():
        if uti_hit is None and _UTI_RE.search(text):
            uti_hit = ConflictSource(value="UTI diagnosed",
                source_quote=_UTI_RE.search(text).group(0), location=loc)
        if neg_hit is None and _NEG_CULTURE_RE.search(text):
            neg_hit = ConflictSource(value="urine culture negative",
                source_quote=_NEG_CULTURE_RE.search(text).group(0), location=loc)
    if uti_hit and neg_hit:
        return Conflict(field="uti_vs_urine_culture", sources=[uti_hit, neg_hit],
            note="UTI diagnosis conflicts with the urine culture result; do not reconcile automatically.")
    return None


def _detect_sodium_conflict(segments: dict[str, str]) -> Conflict | None:
    found: list[ConflictSource] = []
    seen_values: set[str] = set()
    for loc, text in segments.items():
        for m in _SODIUM_RE.finditer(text):
            val = m.group(1)
            if val in seen_values:
                continue
            seen_values.add(val)
            found.append(ConflictSource(value=val, source_quote=m.group(0).strip(),
                                        location=loc))
    distinct = {round(float(s.value)) for s in found}
    if len(distinct) >= 2:
        return Conflict(field="serum_sodium", sources=found,
                        note="Serum sodium differs across notes; do not reconcile automatically.")
    return None


# Competing PRINCIPAL/acute diagnoses. Comorbidities (e.g. T2DM) are intentionally
# excluded; these are mutually-notable acute diagnoses that should be reconciled.
_DIAGNOSIS_TERMS = {
    "acute gastroenteritis": r"gastroenteritis",
    "urinary tract infection": r"urinary tract infection|\bUTI\b",
    "diabetic ketoacidosis": r"diabetic ketoacidosis|\bDKA\b",
    "acute pyelonephritis": r"pyelonephritis",
    "enteric fever (typhoid)": r"enteric fever|typhoid|salmonella typhi",
}


def _detect_diagnosis_conflict(segments: dict[str, str]):
    found = []
    seen = set()
    for label, pat in _DIAGNOSIS_TERMS.items():
        rx = re.compile(pat, re.IGNORECASE)
        for loc, text in segments.items():
            m = rx.search(text)
            if m and label not in seen:
                seen.add(label)
                found.append(ConflictSource(value=label, source_quote=m.group(0),
                                            location=loc))
                break
    # Require the competing diagnoses to span at least two distinct notes/segments.
    # Two acute diagnoses co-listed in a single note (e.g. a discharge summary's
    # own principal + secondary) is not a cross-note disagreement and must not flag.
    distinct_locations = {cs.location for cs in found}
    if len(found) >= 2 and len(distinct_locations) >= 2:
        return Conflict(field="principal_diagnosis_disagreement", sources=found,
                        note="Competing principal diagnoses across notes; reconcile, do not pick one.")
    return None


_THYROID_RE = re.compile(r"thyroid disorder|hypothyroid|hyperthyroid", re.IGNORECASE)
_DIABETES_RE = re.compile(r"\bT2DM\b|type 2 diabetes|diabetes mellitus|diabetic ketoacidosis|\bDKA\b", re.IGNORECASE)


def _detect_history_conflict(segments: dict[str, str]):
    th = di = None
    for loc, text in segments.items():
        if th is None and _THYROID_RE.search(text):
            th = ConflictSource(value="thyroid disorder", source_quote=_THYROID_RE.search(text).group(0), location=loc)
        if di is None and _DIABETES_RE.search(text):
            di = ConflictSource(value="diabetes / T2DM", source_quote=_DIABETES_RE.search(text).group(0), location=loc)
    if th and di:
        return Conflict(field="history_disagreement", sources=[th, di],
                        note="Documented chronic condition differs across notes (thyroid disorder vs diabetes); reconcile.")
    return None


def verifier_node(state: AgentState) -> AgentState:
    state.step_count += 1
    downgraded = 0
    for name in _SCALAR_FIELDS:
        before = getattr(state.summary, name)
        after = _verify_field(before, state.source_segments)
        if after.status != before.status:
            downgraded += 1
        setattr(state.summary, name, after)
    for name in _LIST_FIELDS:
        verified = []
        for f in getattr(state.summary, name):
            after = _verify_field(f, state.source_segments)
            if after.status != f.status:
                downgraded += 1
            if after.status == FieldStatus.SOURCED:
                verified.append(after)
        setattr(state.summary, name, verified)

    meds_dropped = 0
    for attr in ("admission_medications",):
        kept = []
        for m in getattr(state, attr):
            if quote_supported(m.source_quote or "", "\n".join(state.source_segments.values())):
                kept.append(m)
            else:
                meds_dropped += 1
        setattr(state, attr, kept)
    kept_dis = []
    for m in state.summary.discharge_medications:
        if quote_supported(m.source_quote or "", "\n".join(state.source_segments.values())):
            kept_dis.append(m)
        else:
            meds_dropped += 1
    state.summary.discharge_medications = kept_dis

    conflicts_found = 0
    sodium = _detect_sodium_conflict(state.source_segments)
    if sodium and not any(c.field == "serum_sodium" for c in state.summary.conflicts):
        state.summary.conflicts.append(sodium)
        conflicts_found += 1

    uti = _detect_uti_culture_conflict(state.source_segments)
    if uti and not any(c.field == "uti_vs_urine_culture" for c in state.summary.conflicts):
        state.summary.conflicts.append(uti)
        conflicts_found += 1

    for detector, field in ((_detect_diagnosis_conflict, "principal_diagnosis_disagreement"),
                            (_detect_history_conflict, "history_disagreement")):
        conflict = detector(state.source_segments)
        if conflict and not any(c.field == field for c in state.summary.conflicts):
            state.summary.conflicts.append(conflict)
            conflicts_found += 1

    obj = state.next_objective()
    if obj:
        obj.done = True
    state.trace.append(StepRecord(
        step=state.step_count, node="verifier",
        reasoning="prove every sourced field's quote is a real substring; scan for conflicts",
        action="VERIFY",
        inputs=f"scalar={len(_SCALAR_FIELDS)} list={len(_LIST_FIELDS)}",
        result=f"downgraded {downgraded} unsupported field(s); {conflicts_found} conflict(s); dropped {meds_dropped} unsupported med(s)",
        next_plan="escalate conflicts, then compose draft" if conflicts_found else "compose draft",
    ))
    return state
