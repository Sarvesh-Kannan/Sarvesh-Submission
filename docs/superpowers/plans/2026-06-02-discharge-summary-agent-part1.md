# Discharge Summary Agent — Part 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a state-driven LangGraph agent that reads a patient's messy source notes and produces a structured discharge-summary draft for clinician review, never fabricating a clinical fact.

**Architecture:** A LangGraph `StateGraph` over a Pydantic `AgentState`. A `planner` node re-plans each turn and routes to `extractor` / `reconciler` / `verifier` / `tools` / `composer` until the plan is empty or a hard `max_steps` cap is hit. The core safety guarantee is a **deterministic verifier**: every extracted field must carry a verbatim `source_quote` that is checked to be a real substring of the cited source text; anything that fails is forced to `MISSING/PENDING - FLAG FOR CLINICIAN REVIEW`. A mock LLM backend lets the whole system run and be tested offline; the real Anthropic backend is used when `ANTHROPIC_API_KEY` is set.

**Tech Stack:** Python 3.11, LangGraph, Pydantic v2, pdfplumber, Anthropic SDK, pytest.

---

## Conventions

- The `MISSING` flag string is exactly `MISSING/PENDING - FLAG FOR CLINICIAN REVIEW` (ASCII hyphen).
- The `CONFLICT` flag string is exactly `CONFLICT - FLAG FOR CLINICIAN REVIEW`.
- All modules live under `app/`. Tests mirror paths under `tests/`.
- Run all tests with `python -m pytest -q` from the repo root.
- Commit after every task with the message shown in its final step.

## File Structure (locked)

| File | Responsibility |
|---|---|
| `app/schemas.py` | Pydantic data models: `SourcedField`, `FieldStatus`, `MedicationEntry`, `MedReconItem`, `MedicationReconciliation`, `Conflict`, `Escalation`, `StepRecord`, `DischargeSummary` |
| `app/state.py` | `Objective`, `ObjectiveKind`, `AgentState` (the LangGraph channel) |
| `app/trace.py` | Build a `StepRecord`, format it to the required trace string, write `.md` + `.jsonl` |
| `app/tools/base.py` | `call_with_resilience()` — retry, timeout, empty-handling, fault injection; `ToolResult` |
| `app/tools/drug_interactions.py` | `DrugInteractionLookupTool` — deterministic local rules table |
| `app/tools/escalation.py` | `ClinicianEscalationAction` — append-only escalation sink |
| `app/ingest.py` | `extract_segments()` — PDF → labeled segments, `.md` fallback |
| `app/llm.py` | `LLMClient` — Anthropic backend + deterministic mock backend + JSON parsing |
| `app/nodes/extractor.py` | `extractor_node` — LLM fills `SourcedField`s for a target section |
| `app/nodes/verifier.py` | `verifier_node` — substring no-fabrication gate + conflict detection |
| `app/nodes/reconciler.py` | `reconciler_node` — admission vs discharge med diff + flagging |
| `app/nodes/planner.py` | `planner_node` + `route_after_planner` — choose next objective, enforce cap |
| `app/nodes/composer.py` | `composer_node` — assemble required sections → `draft.md` + `draft.json` |
| `app/graph.py` | `build_graph()` — wire nodes, conditional edges, cap guard |
| `app/run.py` | CLI: run one/all patients, write outputs |
| `tests/...` | One test module per source module |

---

## Task 0: Scaffolding & dependencies

**Files:**
- Create: `requirements.txt`, `.env.example`, `README.md`, `pytest.ini`
- Create: `app/__init__.py`, `app/nodes/__init__.py`, `app/tools/__init__.py`, `tests/__init__.py`
- Create dirs: `data/patients/patient_2/`, `outputs/`

- [ ] **Step 1: Write `requirements.txt`**

```
langgraph>=0.2.0
langchain-core>=0.3.0
anthropic>=0.40.0
pydantic>=2.7.0
pdfplumber>=0.11.0
python-dotenv>=1.0.0
pytest>=8.0.0
```

- [ ] **Step 2: Write `.env.example`**

```
# Copy to .env and fill in. .env is git-ignored.
ANTHROPIC_API_KEY=
# Backend: "anthropic" (real API) or "mock" (offline deterministic). Default: auto.
LLM_BACKEND=
ANTHROPIC_MODEL=claude-sonnet-4-6
```

- [ ] **Step 3: Write `pytest.ini`**

```ini
[pytest]
testpaths = tests
python_files = test_*.py
addopts = -q
```

- [ ] **Step 4: Create empty `__init__.py` files and directories**

Create `app/__init__.py`, `app/nodes/__init__.py`, `app/tools/__init__.py`, `tests/__init__.py` (all empty). Create dirs `data/patients/patient_2/` and `outputs/`.

- [ ] **Step 5: Write a minimal `README.md`**

```markdown
# Discharge Summary Agent

Agentic AI that reads a patient's source notes and drafts a structured discharge
summary for clinician review — never fabricating clinical facts.

## Setup
```
python -m venv .venv && .venv\Scripts\activate   # Windows
pip install -r requirements.txt
copy .env.example .env   # add ANTHROPIC_API_KEY (optional; runs offline with mock)
```

## Run
```
python -m app.run --patient patient_2
python -m app.run --all
```

Outputs: `outputs/drafts/`, `outputs/traces/`, `outputs/escalations/`.
(Full README written in the final task.)
```

- [ ] **Step 6: Copy the provided patient source notes into the repo**

Copy `C:/Users/Karthi/Downloads/patient_2_source_notes.md` to
`data/patients/patient_2/source_notes.md` and `C:/Users/Karthi/Downloads/patient 2 (1).pdf`
to `data/patients/patient_2/source.pdf`.

- [ ] **Step 7: Install and verify**

Run: `pip install -r requirements.txt && python -m pytest -q`
Expected: pip succeeds; pytest reports "no tests ran" (exit 5) — acceptable at this stage.

- [ ] **Step 8: Commit**

```bash
git add requirements.txt .env.example pytest.ini README.md app/ tests/ data/patients/patient_2/source_notes.md
git commit -m "chore: scaffold discharge-summary agent project"
```

---

## Task 1: Core Pydantic schemas

**Files:**
- Create: `app/schemas.py`
- Test: `tests/test_schemas.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_schemas.py
from app.schemas import (
    SourcedField, FieldStatus, MedicationEntry, MedReconItem, MedChangeType,
    MedicationReconciliation, Conflict, ConflictSource, Escalation, StepRecord,
    DischargeSummary, MISSING_FLAG, CONFLICT_FLAG,
)


def test_sourced_field_defaults_to_missing():
    f = SourcedField()
    assert f.status == FieldStatus.MISSING
    assert f.value is None
    assert not f.is_sourced


def test_sourced_field_sourced():
    f = SourcedField(value="x", source_quote="q", location="labs", status=FieldStatus.SOURCED)
    assert f.is_sourced
    assert f.display() == "x"


def test_missing_field_display_uses_flag():
    assert SourcedField().display() == MISSING_FLAG


def test_flag_strings_are_exact():
    assert MISSING_FLAG == "MISSING/PENDING - FLAG FOR CLINICIAN REVIEW"
    assert CONFLICT_FLAG == "CONFLICT - FLAG FOR CLINICIAN REVIEW"


def test_discharge_summary_roundtrip():
    s = DischargeSummary(patient_id="p2")
    assert s.principal_diagnosis.status == FieldStatus.MISSING
    assert s.model_dump()["patient_id"] == "p2"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_schemas.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.schemas'`.

- [ ] **Step 3: Write `app/schemas.py`**

```python
# app/schemas.py
"""Strict data models. Every clinical field carries provenance so the verifier
can mechanically prove it came from the source notes."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

MISSING_FLAG = "MISSING/PENDING - FLAG FOR CLINICIAN REVIEW"
CONFLICT_FLAG = "CONFLICT - FLAG FOR CLINICIAN REVIEW"


class FieldStatus(str, Enum):
    SOURCED = "SOURCED"
    MISSING = "MISSING"
    CONFLICT = "CONFLICT"


class SourcedField(BaseModel):
    """A single clinical value plus the verbatim quote that supports it."""
    value: Optional[str] = None
    source_quote: Optional[str] = None
    location: Optional[str] = None
    status: FieldStatus = FieldStatus.MISSING

    @property
    def is_sourced(self) -> bool:
        return self.status == FieldStatus.SOURCED

    def display(self) -> str:
        if self.status == FieldStatus.SOURCED and self.value:
            return self.value
        if self.status == FieldStatus.CONFLICT:
            return CONFLICT_FLAG
        return MISSING_FLAG


class MedChangeType(str, Enum):
    ADDED = "ADDED"
    STOPPED = "STOPPED"
    CHANGED = "CHANGED"
    CONTINUED = "CONTINUED"


class MedicationEntry(BaseModel):
    name: str
    dose: Optional[str] = None
    frequency: Optional[str] = None
    duration: Optional[str] = None
    source_quote: Optional[str] = None
    location: Optional[str] = None


class MedReconItem(BaseModel):
    name: str
    change: MedChangeType
    admission: Optional[MedicationEntry] = None
    discharge: Optional[MedicationEntry] = None
    reason_documented: bool = False
    flagged: bool = False
    note: Optional[str] = None


class MedicationReconciliation(BaseModel):
    items: list[MedReconItem] = Field(default_factory=list)


class ConflictSource(BaseModel):
    value: str
    source_quote: str
    location: str


class Conflict(BaseModel):
    field: str
    sources: list[ConflictSource] = Field(default_factory=list)
    note: Optional[str] = None


class Escalation(BaseModel):
    category: str   # CONFLICT | INTERACTION | MED_CHANGE | OTHER
    severity: str   # LOW | MEDIUM | HIGH
    reason: str
    evidence: str


class StepRecord(BaseModel):
    step: int
    node: str
    reasoning: str
    action: str
    inputs: str
    result: str
    next_plan: str


class DischargeSummary(BaseModel):
    patient_id: str
    demographics: SourcedField = Field(default_factory=SourcedField)
    admission_date: SourcedField = Field(default_factory=SourcedField)
    discharge_date: SourcedField = Field(default_factory=SourcedField)
    principal_diagnosis: SourcedField = Field(default_factory=SourcedField)
    secondary_diagnoses: list[SourcedField] = Field(default_factory=list)
    hospital_course: SourcedField = Field(default_factory=SourcedField)
    procedures: list[SourcedField] = Field(default_factory=list)
    discharge_medications: list[MedicationEntry] = Field(default_factory=list)
    medication_reconciliation: MedicationReconciliation = Field(default_factory=MedicationReconciliation)
    allergies: SourcedField = Field(default_factory=SourcedField)
    follow_up: SourcedField = Field(default_factory=SourcedField)
    pending_results: list[SourcedField] = Field(default_factory=list)
    discharge_condition: SourcedField = Field(default_factory=SourcedField)
    conflicts: list[Conflict] = Field(default_factory=list)
    escalations: list[Escalation] = Field(default_factory=list)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_schemas.py -q`
Expected: PASS (5 passed).

- [ ] **Step 5: Commit**

```bash
git add app/schemas.py tests/test_schemas.py
git commit -m "feat: pydantic schemas with field-level provenance"
```

---

## Task 2: AgentState and objectives

**Files:**
- Create: `app/state.py`
- Test: `tests/test_state.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_state.py
from app.state import AgentState, Objective, ObjectiveKind


def test_state_initializes_with_plan_and_cap():
    st = AgentState(patient_id="p2", source_segments={"labs": "Na 128"})
    assert st.step_count == 0
    assert st.max_steps == 15
    assert st.summary.patient_id == "p2"
    assert st.status == "RUNNING"


def test_next_objective_returns_first_pending():
    st = AgentState(patient_id="p2")
    st.plan = [
        Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="diagnoses", done=True),
        Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="medications"),
    ]
    obj = st.next_objective()
    assert obj is not None and obj.target == "medications"


def test_next_objective_none_when_all_done():
    st = AgentState(patient_id="p2")
    st.plan = [Objective(kind=ObjectiveKind.VERIFY, done=True)]
    assert st.next_objective() is None


def test_cap_reached():
    st = AgentState(patient_id="p2", max_steps=2)
    st.step_count = 2
    assert st.cap_reached()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_state.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.state'`.

- [ ] **Step 3: Write `app/state.py`**

```python
# app/state.py
"""The agent's working memory. This is the LangGraph channel: nodes read it,
mutate it, and return it. It tracks the plan, step budget, partial summary,
and the full reasoning trace."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from app.schemas import DischargeSummary, StepRecord


class ObjectiveKind(str, Enum):
    EXTRACT_SECTION = "EXTRACT_SECTION"
    RECONCILE = "RECONCILE"
    RUN_TOOL = "RUN_TOOL"
    VERIFY = "VERIFY"
    ESCALATE = "ESCALATE"
    COMPOSE = "COMPOSE"
    FINISH = "FINISH"


class Objective(BaseModel):
    kind: ObjectiveKind
    target: Optional[str] = None     # e.g. section name or tool name
    done: bool = False


class AgentState(BaseModel):
    patient_id: str
    source_segments: dict[str, str] = Field(default_factory=dict)
    plan: list[Objective] = Field(default_factory=list)
    step_count: int = 0
    max_steps: int = 15
    summary: DischargeSummary = None  # set in validator below
    trace: list[StepRecord] = Field(default_factory=list)
    status: str = "RUNNING"
    fault_injection: bool = False
    last_route: Optional[str] = None

    def model_post_init(self, __context) -> None:
        if self.summary is None:
            self.summary = DischargeSummary(patient_id=self.patient_id)

    def next_objective(self) -> Optional[Objective]:
        for obj in self.plan:
            if not obj.done:
                return obj
        return None

    def cap_reached(self) -> bool:
        return self.step_count >= self.max_steps
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_state.py -q`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add app/state.py tests/test_state.py
git commit -m "feat: AgentState with plan, step budget, and trace"
```

---

## Task 3: Step-trace observability

**Files:**
- Create: `app/trace.py`
- Test: `tests/test_trace.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_trace.py
import json
from app.schemas import StepRecord
from app.trace import format_step, write_trace


def test_format_step_contains_required_fields():
    rec = StepRecord(step=1, node="planner", reasoning="need diagnoses",
                     action="EXTRACT_SECTION:diagnoses", inputs="segment=overview",
                     result="ok", next_plan="extract medications")
    text = format_step(rec)
    assert "[Step 1]" in text
    assert "need diagnoses" in text
    assert "EXTRACT_SECTION:diagnoses" in text
    assert "->" in text


def test_write_trace_creates_md_and_jsonl(tmp_path):
    recs = [StepRecord(step=1, node="planner", reasoning="r", action="a",
                       inputs="i", result="res", next_plan="n")]
    md = tmp_path / "t.md"
    jl = tmp_path / "t.jsonl"
    write_trace(recs, md, jl)
    assert "[Step 1]" in md.read_text(encoding="utf-8")
    line = json.loads(jl.read_text(encoding="utf-8").splitlines()[0])
    assert line["node"] == "planner"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_trace.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.trace'`.

- [ ] **Step 3: Write `app/trace.py`**

```python
# app/trace.py
"""Human-readable + machine-readable step traces. Required format per step:
reasoning -> action/tool -> inputs -> result -> next decision."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from app.schemas import StepRecord


def format_step(rec: StepRecord) -> str:
    return (
        f"[Step {rec.step}] ({rec.node})\n"
        f"  reasoning : {rec.reasoning}\n"
        f"  -> action : {rec.action}\n"
        f"  -> inputs : {rec.inputs}\n"
        f"  -> result : {rec.result}\n"
        f"  -> next   : {rec.next_plan}\n"
    )


def write_trace(records: Iterable[StepRecord], md_path, jsonl_path) -> None:
    records = list(records)
    md_path = Path(md_path)
    jsonl_path = Path(jsonl_path)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n".join(format_step(r) for r in records), encoding="utf-8")
    with jsonl_path.open("w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r.model_dump()) + "\n")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_trace.py -q`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add app/trace.py tests/test_trace.py
git commit -m "feat: step-trace formatting and writers"
```

---

## Task 4: Resilient tool wrapper (failure handling)

**Files:**
- Create: `app/tools/base.py`
- Test: `tests/tools/test_base.py` (+ create `tests/tools/__init__.py`)

- [ ] **Step 1: Write the failing test**

```python
# tests/tools/test_base.py
import pytest
from app.tools.base import call_with_resilience, ToolResult


def test_retries_then_succeeds():
    calls = {"n": 0}
    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("transient")
        return "value"
    res = call_with_resilience(flaky, retries=3, timeout_s=1.0)
    assert res.ok and res.value == "value"
    assert res.attempts == 3


def test_exhausts_retries_and_reports_without_raising():
    def always_fail():
        raise RuntimeError("boom")
    res = call_with_resilience(always_fail, retries=2, timeout_s=1.0)
    assert not res.ok
    assert res.value is None
    assert "boom" in res.error


def test_empty_result_is_flagged_not_treated_as_success():
    res = call_with_resilience(lambda: None, retries=1, timeout_s=1.0,
                               empty_is_failure=True)
    assert not res.ok
    assert "empty" in res.error.lower()


def test_fault_injection_forces_failure():
    res = call_with_resilience(lambda: "ok", retries=1, timeout_s=1.0,
                               fault_injection=True)
    assert not res.ok
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/tools/test_base.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.tools.base'`.

- [ ] **Step 3: Write `app/tools/base.py`**

```python
# app/tools/base.py
"""Every external/tool call goes through here so the agent can retry, time out,
detect empty results, and report failure WITHOUT crashing and WITHOUT pretending
a failed call succeeded."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable, Optional


@dataclass
class ToolResult:
    ok: bool
    value: Any = None
    error: Optional[str] = None
    attempts: int = 0


def call_with_resilience(
    fn: Callable[[], Any],
    *,
    retries: int = 3,
    timeout_s: float = 10.0,
    backoff_s: float = 0.01,
    empty_is_failure: bool = False,
    fault_injection: bool = False,
) -> ToolResult:
    """Run `fn` up to `retries` times. Returns a ToolResult; never raises."""
    if fault_injection:
        return ToolResult(ok=False, error="fault_injection: forced failure", attempts=0)

    last_error = "unknown error"
    for attempt in range(1, retries + 1):
        start = time.monotonic()
        try:
            value = fn()
        except Exception as exc:  # noqa: BLE001 - we deliberately catch all tool errors
            last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(backoff_s)
            continue
        elapsed = time.monotonic() - start
        if elapsed > timeout_s:
            last_error = f"timeout after {elapsed:.2f}s"
            continue
        if empty_is_failure and (value is None or value == [] or value == ""):
            last_error = "empty result"
            return ToolResult(ok=False, value=None, error=last_error, attempts=attempt)
        return ToolResult(ok=True, value=value, attempts=attempt)
    return ToolResult(ok=False, value=None, error=last_error, attempts=retries)
```

- [ ] **Step 4: Create `tests/tools/__init__.py` (empty) and run test**

Run: `python -m pytest tests/tools/test_base.py -q`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add app/tools/base.py tests/tools/
git commit -m "feat: resilient tool wrapper with retry/timeout/empty/fault-injection"
```

---

## Task 5: Drug interaction lookup tool (mock)

**Files:**
- Create: `app/tools/drug_interactions.py`
- Test: `tests/tools/test_drug_interactions.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/tools/test_drug_interactions.py
from app.tools.drug_interactions import DrugInteractionLookupTool


def test_loperamide_in_infectious_colitis_flagged():
    tool = DrugInteractionLookupTool()
    findings = tool.check(["loperamide"], context={"infectious_colitis": True})
    assert any("loperamide" in f.reason.lower() for f in findings)
    assert any(f.severity == "HIGH" for f in findings)


def test_ondansetron_plus_fluoroquinolone_qt_flagged():
    tool = DrugInteractionLookupTool()
    findings = tool.check(["ondansetron", "ofloxacin"])
    assert any("qt" in f.reason.lower() for f in findings)


def test_safe_combo_returns_no_findings():
    tool = DrugInteractionLookupTool()
    assert tool.check(["pantoprazole"]) == []


def test_unknown_drug_does_not_crash():
    tool = DrugInteractionLookupTool()
    assert tool.check(["zzzunknown"]) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/tools/test_drug_interactions.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Write `app/tools/drug_interactions.py`**

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/tools/test_drug_interactions.py -q`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add app/tools/drug_interactions.py tests/tools/test_drug_interactions.py
git commit -m "feat: mock drug-interaction lookup with clinical rules"
```

---

## Task 6: Clinician escalation action (mock)

**Files:**
- Create: `app/tools/escalation.py`
- Test: `tests/tools/test_escalation.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/tools/test_escalation.py
import json
from app.tools.escalation import ClinicianEscalationAction
from app.schemas import Escalation


def test_escalation_records_and_returns_ticket(tmp_path):
    sink = ClinicianEscalationAction(log_path=tmp_path / "esc.jsonl")
    esc = Escalation(category="CONFLICT", severity="HIGH",
                     reason="Na disagreement", evidence="128 vs 114")
    ticket = sink.raise_escalation(esc)
    assert ticket["category"] == "CONFLICT"
    assert sink.count() == 1


def test_multiple_escalations_accumulate_on_disk(tmp_path):
    sink = ClinicianEscalationAction(log_path=tmp_path / "esc.jsonl")
    sink.raise_escalation(Escalation(category="INTERACTION", severity="HIGH",
                                     reason="r1", evidence="e1"))
    sink.raise_escalation(Escalation(category="MED_CHANGE", severity="MEDIUM",
                                     reason="r2", evidence="e2"))
    lines = (tmp_path / "esc.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[1])["category"] == "MED_CHANGE"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/tools/test_escalation.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Write `app/tools/escalation.py`**

```python
# app/tools/escalation.py
"""Append-only escalation sink. This is the 'flag for clinician review' action —
the single place conflicts, interactions, and unexplained med changes are surfaced
so they are never buried."""
from __future__ import annotations

import json
from pathlib import Path

from app.schemas import Escalation


class ClinicianEscalationAction:
    name = "clinician_escalation"

    def __init__(self, log_path):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._count = 0

    def raise_escalation(self, esc: Escalation) -> dict:
        ticket = esc.model_dump()
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(ticket) + "\n")
        self._count += 1
        return ticket

    def count(self) -> int:
        return self._count
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/tools/test_escalation.py -q`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add app/tools/escalation.py tests/tools/test_escalation.py
git commit -m "feat: append-only clinician escalation sink"
```

---

## Task 7: PDF / text ingestion

**Files:**
- Create: `app/ingest.py`
- Test: `tests/test_ingest.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_ingest.py
from app.ingest import segment_text, extract_segments


SAMPLE = """## SECTION 1: SYSTEMIC OVERVIEW
* Primary Diagnosis: ACUTE GASTROENTERITIS
## SECTION 4: PATHOLOGY
* Sodium: 127 mmol/L
"""


def test_segment_text_splits_on_headers():
    segs = segment_text(SAMPLE)
    assert any("OVERVIEW" in k for k in segs)
    assert any("PATHOLOGY" in k for k in segs)
    assert "127" in " ".join(segs.values())


def test_extract_segments_uses_md_when_present(tmp_path):
    md = tmp_path / "source_notes.md"
    md.write_text(SAMPLE, encoding="utf-8")
    segs = extract_segments(tmp_path)
    assert segs  # non-empty
    assert any("GASTROENTERITIS" in v for v in segs.values())


def test_extract_segments_empty_dir_returns_empty(tmp_path):
    assert extract_segments(tmp_path) == {}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_ingest.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Write `app/ingest.py`**

```python
# app/ingest.py
"""Read a patient's source folder into labeled text segments. Prefers a provided
`.md` extraction; falls back to pdfplumber on `source.pdf`. If PDF text is too
short (scanned/garbled), we keep whatever we got and let downstream nodes mark
fields MISSING rather than inventing content."""
from __future__ import annotations

import re
from pathlib import Path

_HEADER_RE = re.compile(r"^#{1,6}\s*(.+?)\s*$", re.MULTILINE)
_MIN_PDF_CHARS = 200


def segment_text(text: str) -> dict[str, str]:
    """Split markdown-ish text into {header: body} segments."""
    matches = list(_HEADER_RE.finditer(text))
    if not matches:
        return {"document": text.strip()} if text.strip() else {}
    segments: dict[str, str] = {}
    for i, m in enumerate(matches):
        header = m.group(1).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        if body:
            # de-duplicate repeated headers by suffixing
            key = header
            n = 2
            while key in segments:
                key = f"{header} ({n})"
                n += 1
            segments[key] = body
    return segments


def _read_pdf(pdf_path: Path) -> str:
    try:
        import pdfplumber
    except ImportError:
        return ""
    text_parts: list[str] = []
    try:
        with pdfplumber.open(str(pdf_path)) as pdf:
            for page in pdf.pages:
                text_parts.append(page.extract_text() or "")
    except Exception:
        return ""
    return "\n".join(text_parts)


def extract_segments(patient_dir) -> dict[str, str]:
    """Return labeled segments for a patient folder, or {} if nothing readable."""
    patient_dir = Path(patient_dir)
    md = patient_dir / "source_notes.md"
    if md.exists():
        return segment_text(md.read_text(encoding="utf-8"))
    pdf = patient_dir / "source.pdf"
    if pdf.exists():
        text = _read_pdf(pdf)
        if len(text) >= _MIN_PDF_CHARS:
            return segment_text(text)
    return {}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_ingest.py -q`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add app/ingest.py tests/test_ingest.py
git commit -m "feat: ingest source notes into labeled segments with PDF fallback"
```

---

## Task 8: LLM client (Anthropic + deterministic mock)

**Files:**
- Create: `app/llm.py`
- Test: `tests/test_llm.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_llm.py
from app.llm import LLMClient, extract_json


def test_extract_json_from_fenced_block():
    raw = 'here is output:\n```json\n{"a": 1, "b": [2,3]}\n```\nthanks'
    assert extract_json(raw) == {"a": 1, "b": [2, 3]}


def test_extract_json_bare_object():
    assert extract_json('{"x": "y"}') == {"x": "y"}


def test_extract_json_returns_none_on_garbage():
    assert extract_json("no json here") is None


def test_mock_backend_is_deterministic():
    client = LLMClient(backend="mock")
    handler_called = {"n": 0}

    def handler(prompt):
        handler_called["n"] += 1
        return {"echo": "ok"}

    client.register_mock("greet", handler)
    out1 = client.complete_json("greet", "hello")
    out2 = client.complete_json("greet", "hello")
    assert out1 == out2 == {"echo": "ok"}
    assert handler_called["n"] == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_llm.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Write `app/llm.py`**

```python
# app/llm.py
"""LLM access with two backends:
  - "anthropic": real Claude API (used when ANTHROPIC_API_KEY is set).
  - "mock": deterministic, offline; routes by a registered task name. Lets the
    whole agent run and be tested without a key.
Includes JSON extraction because we ask the model for strict JSON."""
from __future__ import annotations

import json
import os
import re
from typing import Callable, Optional

from app.tools.base import call_with_resilience

_JSON_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", re.DOTALL)


def extract_json(raw: str):
    """Pull the first JSON object/array out of an LLM response, or None."""
    if not raw:
        return None
    m = _JSON_FENCE.search(raw)
    candidate = m.group(1) if m else None
    if candidate is None:
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1 and end > start:
            candidate = raw[start:end + 1]
    if candidate is None:
        return None
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        return None


def resolve_backend(explicit: Optional[str] = None) -> str:
    if explicit:
        return explicit
    env = os.getenv("LLM_BACKEND")
    if env:
        return env
    return "anthropic" if os.getenv("ANTHROPIC_API_KEY") else "mock"


class LLMClient:
    def __init__(self, backend: Optional[str] = None, model: Optional[str] = None):
        self.backend = resolve_backend(backend)
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
        self._mocks: dict[str, Callable[[str], dict]] = {}

    def register_mock(self, task: str, handler: Callable[[str], dict]) -> None:
        self._mocks[task] = handler

    def complete_json(self, task: str, prompt: str, retries: int = 3) -> Optional[dict]:
        if self.backend == "mock":
            handler = self._mocks.get(task)
            if handler is None:
                raise KeyError(f"no mock registered for task '{task}'")
            return handler(prompt)
        result = call_with_resilience(
            lambda: self._anthropic_call(prompt), retries=retries, timeout_s=60.0,
            empty_is_failure=True,
        )
        if not result.ok:
            return None
        return extract_json(result.value)

    def _anthropic_call(self, prompt: str) -> str:
        import anthropic
        client = anthropic.Anthropic()
        msg = client.messages.create(
            model=self.model,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(block.text for block in msg.content if block.type == "text")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_llm.py -q`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add app/llm.py tests/test_llm.py
git commit -m "feat: LLM client with Anthropic + deterministic mock backends"
```

---

## Task 9: Extractor node

**Files:**
- Create: `app/nodes/extractor.py`
- Test: `tests/nodes/test_extractor.py` (+ create `tests/nodes/__init__.py`)

The extractor asks the LLM for a list of `{field, value, source_quote, location}`
records for a target section, and writes them into the state's summary as
`SourcedField`s with status `SOURCED` (the verifier later downgrades unsupported
ones). For deterministic tests we drive it with the mock backend.

- [ ] **Step 1: Write the failing test**

```python
# tests/nodes/test_extractor.py
from app.state import AgentState, Objective, ObjectiveKind
from app.llm import LLMClient
from app.nodes.extractor import make_extractor_node


def _client_returning(records):
    client = LLMClient(backend="mock")
    client.register_mock("extract", lambda prompt: {"fields": records})
    return client


def test_extractor_writes_sourced_fields_for_diagnoses():
    client = _client_returning([
        {"field": "principal_diagnosis", "value": "Acute gastroenteritis with dehydration",
         "source_quote": "ACUTE GASTROENTERITIS WITH DEHYDRATION", "location": "SECTION 1"},
    ])
    node = make_extractor_node(client)
    st = AgentState(patient_id="p2",
                    source_segments={"SECTION 1": "Primary Diagnosis: ACUTE GASTROENTERITIS WITH DEHYDRATION"})
    st.plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="diagnoses")]
    out = node(st)
    assert out.summary.principal_diagnosis.value.startswith("Acute gastroenteritis")
    assert out.summary.principal_diagnosis.source_quote == "ACUTE GASTROENTERITIS WITH DEHYDRATION"
    assert out.plan[0].done
    assert out.step_count == 1


def test_extractor_handles_llm_returning_none_without_crash():
    client = LLMClient(backend="mock")
    client.register_mock("extract", lambda prompt: None)
    node = make_extractor_node(client)
    st = AgentState(patient_id="p2", source_segments={"S": "text"})
    st.plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="diagnoses")]
    out = node(st)
    assert out.plan[0].done           # objective consumed
    assert "no fields" in out.trace[-1].result.lower()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/nodes/test_extractor.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Write `app/nodes/extractor.py`**

```python
# app/nodes/extractor.py
"""Extractor node: ask the LLM to pull a target section's fields, each WITH a
verbatim source_quote. We only set the fields we recognize; the verifier proves
the quotes. Unknown/empty results are recorded in the trace, never invented."""
from __future__ import annotations

from typing import Callable

from app.llm import LLMClient
from app.schemas import FieldStatus, SourcedField, StepRecord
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


def make_extractor_node(client: LLMClient) -> Callable[[AgentState], AgentState]:
    def extractor_node(state: AgentState) -> AgentState:
        state.step_count += 1
        obj = state.next_objective()
        target = obj.target if obj else "diagnoses"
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
```

- [ ] **Step 4: Create `tests/nodes/__init__.py` (empty) and run test**

Run: `python -m pytest tests/nodes/test_extractor.py -q`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add app/nodes/extractor.py tests/nodes/
git commit -m "feat: extractor node that pulls sourced fields per section"
```

---

## Task 10: Verifier node (no-fabrication gate + conflicts)

**Files:**
- Create: `app/nodes/verifier.py`
- Test: `tests/nodes/test_verifier.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/nodes/test_verifier.py
from app.state import AgentState, Objective, ObjectiveKind
from app.schemas import FieldStatus, SourcedField
from app.nodes.verifier import verifier_node, quote_supported


def test_quote_supported_normalizes_whitespace_and_case():
    src = "Serum sodium flagged critically low at 128.00 mmol/L"
    assert quote_supported("sodium ... ", src) is False
    assert quote_supported("serum SODIUM flagged", src) is True


def _state_with_field(value, quote, location, segments):
    st = AgentState(patient_id="p2", source_segments=segments)
    st.summary.principal_diagnosis = SourcedField(
        value=value, source_quote=quote, location=location, status=FieldStatus.SOURCED)
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    return st


def test_unsupported_quote_is_forced_missing():
    st = _state_with_field("Sepsis", "patient has sepsis", "SECTION 1",
                           {"SECTION 1": "Primary Diagnosis: ACUTE GASTROENTERITIS"})
    out = verifier_node(st)
    assert out.summary.principal_diagnosis.status == FieldStatus.MISSING


def test_supported_quote_is_kept():
    st = _state_with_field("Acute gastroenteritis", "ACUTE GASTROENTERITIS", "SECTION 1",
                           {"SECTION 1": "Primary Diagnosis: ACUTE GASTROENTERITIS"})
    out = verifier_node(st)
    assert out.summary.principal_diagnosis.status == FieldStatus.SOURCED


def test_conflicting_sodium_values_recorded_as_conflict():
    st = AgentState(patient_id="p2", source_segments={
        "SECTION 1": "Serum sodium flagged critically low at 128.00 mmol/L",
        "SECTION 4": "Serum Electrolytes: Sodium: 127.00 mmol/L ... [Na+]: 114 mmol/L",
    })
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    assert any(c.field == "serum_sodium" for c in out.summary.conflicts)
    conflict = next(c for c in out.summary.conflicts if c.field == "serum_sodium")
    assert len(conflict.sources) >= 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/nodes/test_verifier.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Write `app/nodes/verifier.py`**

```python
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
_SODIUM_RE = re.compile(r"(?:sodium|\bna\+?\b)[^0-9]{0,15}(\d{2,3}(?:\.\d+)?)", re.IGNORECASE)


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

    conflicts_found = 0
    sodium = _detect_sodium_conflict(state.source_segments)
    if sodium and not any(c.field == "serum_sodium" for c in state.summary.conflicts):
        state.summary.conflicts.append(sodium)
        conflicts_found += 1

    obj = state.next_objective()
    if obj:
        obj.done = True
    state.trace.append(StepRecord(
        step=state.step_count, node="verifier",
        reasoning="prove every sourced field's quote is a real substring; scan for conflicts",
        action="VERIFY",
        inputs=f"scalar={len(_SCALAR_FIELDS)} list={len(_LIST_FIELDS)}",
        result=f"downgraded {downgraded} unsupported field(s); {conflicts_found} conflict(s)",
        next_plan="escalate conflicts, then compose draft" if conflicts_found else "compose draft",
    ))
    return state
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/nodes/test_verifier.py -q`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add app/nodes/verifier.py tests/nodes/test_verifier.py
git commit -m "feat: verifier node - substring no-fabrication gate + sodium conflict detection"
```

---

## Task 11: Reconciler node (medication reconciliation)

**Files:**
- Create: `app/nodes/reconciler.py`
- Test: `tests/nodes/test_reconciler.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/nodes/test_reconciler.py
from app.schemas import MedicationEntry, MedChangeType
from app.nodes.reconciler import reconcile


def test_added_medication_without_reason_is_flagged():
    admission = [MedicationEntry(name="pantoprazole")]
    discharge = [MedicationEntry(name="pantoprazole"),
                 MedicationEntry(name="loperamide")]
    items = reconcile(admission, discharge, reasons={})
    lop = next(i for i in items if i.name == "loperamide")
    assert lop.change == MedChangeType.ADDED
    assert lop.flagged is True


def test_stopped_medication_detected():
    admission = [MedicationEntry(name="meropenem")]
    discharge = []
    items = reconcile(admission, discharge, reasons={})
    mero = next(i for i in items if i.name == "meropenem")
    assert mero.change == MedChangeType.STOPPED


def test_documented_reason_not_flagged():
    admission = []
    discharge = [MedicationEntry(name="ofloxacin")]
    items = reconcile(admission, discharge, reasons={"ofloxacin": "for UTI per culture"})
    ofl = next(i for i in items if i.name == "ofloxacin")
    assert ofl.change == MedChangeType.ADDED
    assert ofl.reason_documented is True
    assert ofl.flagged is False


def test_continued_medication_not_flagged():
    admission = [MedicationEntry(name="pantoprazole")]
    discharge = [MedicationEntry(name="pantoprazole")]
    items = reconcile(admission, discharge, reasons={})
    pan = next(i for i in items if i.name == "pantoprazole")
    assert pan.change == MedChangeType.CONTINUED
    assert pan.flagged is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/nodes/test_reconciler.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Write `app/nodes/reconciler.py`**

```python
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
    recon = state.summary.medication_reconciliation
    items = recon.items  # may have been pre-populated; otherwise empty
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/nodes/test_reconciler.py -q`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add app/nodes/reconciler.py tests/nodes/test_reconciler.py
git commit -m "feat: medication reconciliation with undocumented-change flagging"
```

---

## Task 12: Planner node + routing (with step cap)

**Files:**
- Create: `app/nodes/planner.py`
- Test: `tests/nodes/test_planner.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/nodes/test_planner.py
from app.state import AgentState, Objective, ObjectiveKind
from app.nodes.planner import planner_node, route_after_planner, default_plan


def test_default_plan_covers_all_sections_then_verify_compose():
    plan = default_plan()
    kinds = [o.kind for o in plan]
    assert ObjectiveKind.VERIFY in kinds
    assert ObjectiveKind.COMPOSE in kinds
    assert kinds[-1] == ObjectiveKind.COMPOSE


def test_planner_seeds_plan_when_empty():
    st = AgentState(patient_id="p2", source_segments={"S": "text"})
    out = planner_node(st)
    assert out.plan, "planner should seed a plan"


def test_route_to_extractor_for_extract_objective():
    st = AgentState(patient_id="p2")
    st.plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="diagnoses")]
    assert route_after_planner(st) == "extractor"


def test_route_finish_when_plan_complete():
    st = AgentState(patient_id="p2")
    st.plan = [Objective(kind=ObjectiveKind.VERIFY, done=True)]
    assert route_after_planner(st) == "finish"


def test_route_finish_when_cap_reached():
    st = AgentState(patient_id="p2", max_steps=1)
    st.step_count = 1
    st.plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="diagnoses")]
    assert route_after_planner(st) == "finish"
    assert st.status == "STOPPED_STEP_CAP"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/nodes/test_planner.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Write `app/nodes/planner.py`**

```python
# app/nodes/planner.py
"""Planner: the brain of the loop. On first entry it seeds a plan. On every entry
it records a trace step and (via route_after_planner) decides where to go next,
enforcing the hard step cap so the agent can never run forever."""
from __future__ import annotations

from app.schemas import StepRecord
from app.state import AgentState, Objective, ObjectiveKind

_SECTION_TARGETS = ["demographics", "diagnoses", "course", "allergies", "followup"]


def default_plan() -> list[Objective]:
    plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target=t)
            for t in _SECTION_TARGETS]
    plan.append(Objective(kind=ObjectiveKind.RECONCILE))
    plan.append(Objective(kind=ObjectiveKind.RUN_TOOL, target="drug_interaction_lookup"))
    plan.append(Objective(kind=ObjectiveKind.VERIFY))
    plan.append(Objective(kind=ObjectiveKind.ESCALATE))
    plan.append(Objective(kind=ObjectiveKind.COMPOSE))
    return plan


def planner_node(state: AgentState) -> AgentState:
    state.step_count += 1
    if not state.plan:
        state.plan = default_plan()
        reasoning = "no plan yet; seed full extraction+verify+compose plan"
    else:
        nxt = state.next_objective()
        reasoning = (f"continue plan; next objective = {nxt.kind.value}"
                     f"{(':' + nxt.target) if nxt and nxt.target else ''}"
                     if nxt else "plan complete")
    nxt = state.next_objective()
    state.trace.append(StepRecord(
        step=state.step_count, node="planner",
        reasoning=reasoning, action="PLAN",
        inputs=f"step={state.step_count}/{state.max_steps}, remaining={sum(1 for o in state.plan if not o.done)}",
        result=f"chose {nxt.kind.value if nxt else 'FINISH'}",
        next_plan=(nxt.kind.value if nxt else "FINISH"),
    ))
    return state


def route_after_planner(state: AgentState) -> str:
    """Conditional edge target. Enforces the step cap."""
    if state.cap_reached():
        state.status = "STOPPED_STEP_CAP"
        return "finish"
    obj = state.next_objective()
    if obj is None:
        return "finish"
    return {
        ObjectiveKind.EXTRACT_SECTION: "extractor",
        ObjectiveKind.RECONCILE: "reconciler",
        ObjectiveKind.RUN_TOOL: "tools",
        ObjectiveKind.VERIFY: "verifier",
        ObjectiveKind.ESCALATE: "escalate",
        ObjectiveKind.COMPOSE: "composer",
        ObjectiveKind.FINISH: "finish",
    }[obj.kind]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/nodes/test_planner.py -q`
Expected: PASS (5 passed).

- [ ] **Step 5: Commit**

```bash
git add app/nodes/planner.py tests/nodes/test_planner.py
git commit -m "feat: planner node + conditional routing with hard step cap"
```

---

## Task 13: Composer node (assemble draft)

**Files:**
- Create: `app/nodes/composer.py`
- Test: `tests/nodes/test_composer.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/nodes/test_composer.py
from app.state import AgentState
from app.schemas import (FieldStatus, SourcedField, Conflict, ConflictSource,
                         MISSING_FLAG, CONFLICT_FLAG)
from app.nodes.composer import render_markdown


REQUIRED_HEADINGS = [
    "Patient Demographics", "Admission", "Discharge", "Principal Diagnosis",
    "Secondary Diagnoses", "Hospital Course", "Procedures",
    "Discharge Medications", "Medication Reconciliation", "Allergies",
    "Follow-up", "Pending Results", "Discharge Condition",
]


def _state():
    st = AgentState(patient_id="p2", source_segments={"S": "x"})
    st.summary.principal_diagnosis = SourcedField(
        value="Acute gastroenteritis", source_quote="x", location="S",
        status=FieldStatus.SOURCED)
    return st


def test_all_required_sections_present():
    md = render_markdown(_state().summary)
    for h in REQUIRED_HEADINGS:
        assert h in md, f"missing section: {h}"


def test_missing_field_renders_flag():
    md = render_markdown(_state().summary)  # allergies never set
    assert MISSING_FLAG in md


def test_conflict_renders_all_sources_and_flag():
    st = _state()
    st.summary.conflicts.append(Conflict(field="serum_sodium", sources=[
        ConflictSource(value="128", source_quote="sodium 128", location="S1"),
        ConflictSource(value="114", source_quote="Na 114", location="S4"),
    ]))
    md = render_markdown(st.summary)
    assert CONFLICT_FLAG in md
    assert "128" in md and "114" in md


def test_draft_always_marked_as_draft_for_review():
    md = render_markdown(_state().summary)
    assert "DRAFT" in md.upper()
    assert "clinician review" in md.lower()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/nodes/test_composer.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Write `app/nodes/composer.py`**

```python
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


def make_composer_node(drafts_dir):
    drafts_dir = Path(drafts_dir)

    def composer_node(state: AgentState) -> AgentState:
        state.step_count += 1
        drafts_dir.mkdir(parents=True, exist_ok=True)
        md = render_markdown(state.summary)
        (drafts_dir / f"{state.patient_id}_draft.md").write_text(md, encoding="utf-8")
        (drafts_dir / f"{state.patient_id}_draft.json").write_text(
            json.dumps(state.summary.model_dump(), indent=2, default=str), encoding="utf-8")
        obj = state.next_objective()
        if obj:
            obj.done = True
        if state.status == "RUNNING":
            state.status = "COMPLETED"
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/nodes/test_composer.py -q`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add app/nodes/composer.py tests/nodes/test_composer.py
git commit -m "feat: composer node renders required sections, flags missing/conflict"
```

---

## Task 14: Tools & escalate nodes + graph wiring

**Files:**
- Create: `app/nodes/tool_nodes.py` (the `tools` and `escalate` graph nodes)
- Create: `app/graph.py`
- Test: `tests/test_graph.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_graph.py
from app.graph import build_graph, AgentDeps
from app.llm import LLMClient
from app.state import AgentState


def _mock_client():
    client = LLMClient(backend="mock")
    # Extractor asks task "extract"; return one sourced diagnosis, nothing else.
    def handler(prompt):
        if "principal_diagnosis" in prompt:
            return {"fields": [{
                "field": "principal_diagnosis",
                "value": "Acute gastroenteritis with dehydration",
                "source_quote": "ACUTE GASTROENTERITIS WITH DEHYDRATION",
                "location": "SECTION 1"}]}
        return {"fields": []}
    client.register_mock("extract", handler)
    return client


def test_graph_runs_end_to_end_without_exceeding_cap(tmp_path):
    deps = AgentDeps(client=_mock_client(), drafts_dir=tmp_path / "drafts",
                     escalations_dir=tmp_path / "esc")
    graph = build_graph(deps)
    st = AgentState(patient_id="p2", max_steps=15, source_segments={
        "SECTION 1": "Primary Diagnosis: ACUTE GASTROENTERITIS WITH DEHYDRATION"})
    final = graph.invoke(st)
    final = AgentState.model_validate(final)
    assert final.step_count <= final.max_steps
    assert final.status in ("COMPLETED", "STOPPED_STEP_CAP")
    assert (tmp_path / "drafts" / "p2_draft.md").exists()


def test_graph_produces_sourced_principal_diagnosis(tmp_path):
    deps = AgentDeps(client=_mock_client(), drafts_dir=tmp_path / "drafts",
                     escalations_dir=tmp_path / "esc")
    graph = build_graph(deps)
    st = AgentState(patient_id="p2", source_segments={
        "SECTION 1": "Primary Diagnosis: ACUTE GASTROENTERITIS WITH DEHYDRATION"})
    final = AgentState.model_validate(graph.invoke(st))
    assert final.summary.principal_diagnosis.value.startswith("Acute gastroenteritis")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_graph.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Write `app/nodes/tool_nodes.py`**

```python
# app/nodes/tool_nodes.py
"""Graph nodes that drive the mock tools. `tools_node` runs the drug-interaction
check (resiliently) and stores findings; `escalate_node` pushes conflicts,
interactions, and flagged med changes into the escalation sink + summary."""
from __future__ import annotations

from pathlib import Path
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
        # Pre-existing interaction escalations -> persist to sink
        for esc in state.summary.escalations:
            if esc.category == "INTERACTION":
                sink.raise_escalation(esc)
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
```

- [ ] **Step 4: Write `app/graph.py`**

```python
# app/graph.py
"""Wire the nodes into a LangGraph StateGraph. The planner is the hub: after every
worker node we return to the planner, which re-plans and routes again until the
plan is exhausted or the step cap trips."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from langgraph.graph import END, StateGraph

from app.llm import LLMClient
from app.nodes.composer import make_composer_node
from app.nodes.extractor import make_extractor_node
from app.nodes.planner import planner_node, route_after_planner
from app.nodes.reconciler import reconciler_node
from app.nodes.tool_nodes import make_escalate_node, make_tools_node
from app.nodes.verifier import verifier_node
from app.state import AgentState
from app.tools.drug_interactions import DrugInteractionLookupTool
from app.tools.escalation import ClinicianEscalationAction


@dataclass
class AgentDeps:
    client: LLMClient
    drafts_dir: Path
    escalations_dir: Path


def build_graph(deps: AgentDeps):
    sink = ClinicianEscalationAction(log_path=Path(deps.escalations_dir) / "escalations.jsonl")
    g = StateGraph(AgentState)
    g.add_node("planner", planner_node)
    g.add_node("extractor", make_extractor_node(deps.client))
    g.add_node("reconciler", reconciler_node)
    g.add_node("tools", make_tools_node(DrugInteractionLookupTool()))
    g.add_node("verifier", verifier_node)
    g.add_node("escalate", make_escalate_node(sink))
    g.add_node("composer", make_composer_node(deps.drafts_dir))

    g.set_entry_point("planner")
    g.add_conditional_edges("planner", route_after_planner, {
        "extractor": "extractor", "reconciler": "reconciler", "tools": "tools",
        "verifier": "verifier", "escalate": "escalate", "composer": "composer",
        "finish": END,
    })
    for worker in ("extractor", "reconciler", "tools", "verifier", "escalate", "composer"):
        g.add_edge(worker, "planner")
    return g.compile()
```

- [ ] **Step 5: Run test to verify it passes**

Run: `python -m pytest tests/test_graph.py -q`
Expected: PASS (2 passed). If LangGraph rejects a Pydantic state model, set the
state schema via `StateGraph(AgentState)` is correct for langgraph>=0.2; ensure
nodes return the full `AgentState` (they do).

- [ ] **Step 6: Commit**

```bash
git add app/nodes/tool_nodes.py app/graph.py tests/test_graph.py
git commit -m "feat: tool/escalate nodes + LangGraph wiring with planner hub"
```

---

## Task 15: CLI runner + trace output

**Files:**
- Create: `app/run.py`
- Test: `tests/test_run.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_run.py
from pathlib import Path
from app.run import run_patient
from app.llm import LLMClient


def _mock_client():
    client = LLMClient(backend="mock")
    client.register_mock("extract", lambda prompt: {"fields": []})
    return client


def test_run_patient_writes_draft_and_trace(tmp_path):
    pdir = tmp_path / "patient_x"
    pdir.mkdir()
    (pdir / "source_notes.md").write_text(
        "## SECTION 1\n* Primary Diagnosis: ACUTE GASTROENTERITIS\n", encoding="utf-8")
    out = tmp_path / "outputs"
    status = run_patient(pdir, out, client=_mock_client())
    assert (out / "drafts" / "patient_x_draft.md").exists()
    assert (out / "traces" / "patient_x_trace.md").exists()
    assert (out / "traces" / "patient_x_trace.jsonl").exists()
    assert status in ("COMPLETED", "STOPPED_STEP_CAP")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_run.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Write `app/run.py`**

```python
# app/run.py
"""CLI entrypoint. Runs the agent on one patient or all patients under data/patients,
writing the draft, JSON, and step trace to outputs/."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional

from app.graph import AgentDeps, build_graph
from app.ingest import extract_segments
from app.llm import LLMClient
from app.state import AgentState
from app.trace import write_trace

DATA_DIR = Path("data/patients")
OUT_DIR = Path("outputs")


def run_patient(patient_dir, out_dir, client: Optional[LLMClient] = None,
                max_steps: int = 15, fault_injection: bool = False) -> str:
    patient_dir = Path(patient_dir)
    out_dir = Path(out_dir)
    client = client or LLMClient()
    segments = extract_segments(patient_dir)
    if not segments:
        print(f"[warn] no readable source for {patient_dir.name}; nothing to extract")
    deps = AgentDeps(client=client, drafts_dir=out_dir / "drafts",
                     escalations_dir=out_dir / "escalations")
    graph = build_graph(deps)
    state = AgentState(patient_id=patient_dir.name, source_segments=segments,
                       max_steps=max_steps, fault_injection=fault_injection)
    final = AgentState.model_validate(graph.invoke(state))
    write_trace(final.trace, out_dir / "traces" / f"{patient_dir.name}_trace.md",
                out_dir / "traces" / f"{patient_dir.name}_trace.jsonl")
    print(f"[{patient_dir.name}] status={final.status} steps={final.step_count} "
          f"conflicts={len(final.summary.conflicts)} escalations={len(final.summary.escalations)}")
    return final.status


def main():
    ap = argparse.ArgumentParser(description="Discharge Summary Agent")
    ap.add_argument("--patient", help="patient folder name under data/patients")
    ap.add_argument("--all", action="store_true", help="run all patients")
    ap.add_argument("--max-steps", type=int, default=15)
    ap.add_argument("--fault-injection", action="store_true",
                    help="force tool failures to demonstrate recovery")
    args = ap.parse_args()

    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    if args.all:
        for pdir in sorted(p for p in DATA_DIR.iterdir() if p.is_dir()):
            run_patient(pdir, OUT_DIR, max_steps=args.max_steps,
                        fault_injection=args.fault_injection)
    elif args.patient:
        run_patient(DATA_DIR / args.patient, OUT_DIR, max_steps=args.max_steps,
                    fault_injection=args.fault_injection)
    else:
        ap.error("provide --patient NAME or --all")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_run.py -q`
Expected: PASS (1 passed).

- [ ] **Step 5: Commit**

```bash
git add app/run.py tests/test_run.py
git commit -m "feat: CLI runner writing drafts and step traces"
```

---

## Task 16: End-to-end on patient 2 (mock) + full suite

**Files:**
- Test: `tests/test_e2e_patient2.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_e2e_patient2.py
"""End-to-end on the REAL patient_2 source notes, using the mock LLM so the test
is deterministic and offline. We assert the system runs, produces all sections,
flags the sodium conflict, and never crashes on the messy/missing fields."""
from pathlib import Path
import pytest
from app.run import run_patient
from app.llm import LLMClient
from app.nodes.composer import render_markdown
from app.state import AgentState
from app.graph import AgentDeps, build_graph
from app.ingest import extract_segments

PATIENT2 = Path("data/patients/patient_2")


def _mock_client():
    client = LLMClient(backend="mock")
    client.register_mock("extract", lambda prompt: {"fields": []})  # extract nothing
    return client


@pytest.mark.skipif(not (PATIENT2 / "source_notes.md").exists(),
                    reason="patient_2 source notes not present")
def test_patient2_runs_and_flags_sodium_conflict(tmp_path):
    deps = AgentDeps(client=_mock_client(), drafts_dir=tmp_path / "d",
                     escalations_dir=tmp_path / "e")
    graph = build_graph(deps)
    segments = extract_segments(PATIENT2)
    final = AgentState.model_validate(graph.invoke(
        AgentState(patient_id="patient_2", source_segments=segments)))
    # Sodium appears as 128 / 127 / 114 across notes -> must be flagged, not picked.
    assert any(c.field == "serum_sodium" for c in final.summary.conflicts)
    md = render_markdown(final.summary)
    assert "DRAFT" in md.upper()
    # Even with zero extracted fields, missing values are flagged, not invented.
    assert "MISSING/PENDING - FLAG FOR CLINICIAN REVIEW" in md
```

- [ ] **Step 2: Run test to verify it fails (or skips), then run full suite**

Run: `python -m pytest tests/test_e2e_patient2.py -q`
Expected: PASS (1 passed) if patient_2 notes were copied in Task 0; otherwise SKIP.

- [ ] **Step 3: Run the whole suite**

Run: `python -m pytest -q`
Expected: all tests PASS (no failures).

- [ ] **Step 4: Run the agent for real (mock backend, no key needed)**

Run: `python -m app.run --patient patient_2`
Expected: prints a status line; creates `outputs/drafts/patient_2_draft.md`,
`outputs/traces/patient_2_trace.md`. Open the draft and confirm the sodium conflict
and MISSING flags appear. (If `ANTHROPIC_API_KEY` is set, real extraction is used.)

- [ ] **Step 5: Commit**

```bash
git add tests/test_e2e_patient2.py
git commit -m "test: end-to-end run on patient_2 with conflict + no-fabrication checks"
```

---

## Task 17: README finalization

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Write the full README**

Replace `README.md` with sections covering: the agent loop design (planner hub +
re-planning + step cap), how the no-fabrication guarantee works (sourced extraction
+ deterministic substring verification → MISSING flag), failure handling (resilient
wrapper + fault-injection demo), conflict handling (collect all sources, never pick),
medication reconciliation, the mock tools and when the agent calls them, how to run
(mock vs Anthropic), where outputs land, how to run tests, and a Limitations section.
Include a "Part 2 (planned)" pointer to the next plan.

- [ ] **Step 2: Verify the run instructions work as written**

Run the exact commands from the README and confirm they produce the described files.

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: complete README for Part 1"
```

---

## Self-Review (completed during planning)

- **Spec coverage:** real agent loop (Tasks 12,14) ✓; PDF ingestion (Task 7) ✓;
  no-fabrication gate (Tasks 9,10) ✓; pending/missing handling (Tasks 10,13) ✓;
  medication reconciliation (Task 11) ✓; conflict handling (Tasks 10,13,14) ✓;
  tools + decide-when (Tasks 5,6,14) ✓; robust failure handling (Tasks 4,14) ✓;
  step cap control (Task 12) ✓; observability trace (Tasks 3, all nodes) ✓;
  required output sections (Task 13) ✓; CLI + outputs (Task 15) ✓; tests for
  missing params without fatal exceptions (Tasks 10,14,16) ✓.
- **Note carried to execution:** the reconciler/extractor populate
  `discharge_medications` and `medication_reconciliation.items` from real notes; in
  Task 11 the node consumes pre-populated items. Wiring the extractor to also emit
  medication lists (admission + discharge) is part of Task 9's prompt in practice —
  if the mock returns none, meds render as MISSING (correct, non-fabricating).
- **Type consistency:** `SourcedField`, `FieldStatus`, `MedChangeType`,
  `Objective/ObjectiveKind`, `AgentDeps`, `make_*_node` factories, and
  `route_after_planner` targets are used identically across tasks.

## Part 2 (separate plan)
After Part 1 is green, write `docs/superpowers/plans/2026-06-02-...-part2.md` for the
correction-memory learning loop (simulated reviewer, reward/edit-distance, RAG
correction memory, synthetic patient corpus, before/after curve, anti-gaming guard).

---

# Addendum A — Integration fixes (do these in Batch E, BEFORE Task 14)

Batch D review surfaced three integration items. Implement these as TDD edits to the
existing (already-committed) Batch D files **before** wiring the graph in Task 14, so
the full default plan completes within the step cap and medication reconciliation
actually runs end-to-end on real notes. Run `python -m pytest -q` after each; commit
each lettered item separately.

### A1: Step-count counts worker actions only (fix the cap budget)

**Problem:** `planner_node` increments `step_count` on every routing pass; combined with
each worker incrementing, a full plan burns ~21 steps and trips `max_steps=15` before
COMPOSE runs (no draft written). **Fix:** only worker nodes count as steps; the planner
is the router and does not consume the budget.

**Files:** Modify `app/nodes/planner.py`. Test: `tests/nodes/test_planner.py`.

- [ ] **Step 1: Add a failing test** to `tests/nodes/test_planner.py`:

```python
def test_planner_does_not_consume_step_budget():
    st = AgentState(patient_id="p2", source_segments={"S": "text"})
    planner_node(st)
    planner_node(st)
    assert st.step_count == 0  # planner routes; only workers count as steps
```

- [ ] **Step 2:** Run it: `python -m pytest tests/nodes/test_planner.py::test_planner_does_not_consume_step_budget -q` → FAIL (step_count is 2).

- [ ] **Step 3: Edit `app/nodes/planner.py`** — in `planner_node`, delete the line
`state.step_count += 1` (the first statement). Leave the trace step label as
`step=state.step_count` (it now reflects "actions completed so far" when the planner
decides — acceptable, and the node label distinguishes planner records).

- [ ] **Step 4:** Run the whole planner test file → all PASS (the existing
`test_route_finish_when_cap_reached` still passes; it sets `step_count`/`max_steps`
manually and exercises only `route_after_planner`).

- [ ] **Step 5: Commit**

```bash
git add app/nodes/planner.py tests/nodes/test_planner.py
git commit -m "fix: planner does not consume step budget (cap counts worker actions)"
```

### A2: Add `admission_medications` working list to AgentState

**Files:** Modify `app/state.py`. Test: `tests/test_state.py`.

- [ ] **Step 1: Add a failing test** to `tests/test_state.py`:

```python
def test_state_has_admission_medications_list():
    st = AgentState(patient_id="p2")
    assert st.admission_medications == []
```

- [ ] **Step 2:** Run it → FAIL (attribute missing).

- [ ] **Step 3: Edit `app/state.py`** — add the import and field:

```python
# add to the schemas import line:
from app.schemas import DischargeSummary, MedicationEntry, StepRecord
```
```python
# add this field to AgentState (near source_segments):
    admission_medications: list[MedicationEntry] = Field(default_factory=list)
```

- [ ] **Step 4:** Run `tests/test_state.py` → all PASS.

- [ ] **Step 5: Commit**

```bash
git add app/state.py tests/test_state.py
git commit -m "feat: AgentState.admission_medications working list for reconciliation"
```

### A3: Extractor extracts medication lists for the "medications" section

The extractor must support a `medications` target that asks the LLM for BOTH the
admission/inpatient med list and the discharge med list, each entry carrying a verbatim
`source_quote`. Add `"medications"` to the planner's section targets.

**Files:** Modify `app/nodes/extractor.py`, `app/nodes/planner.py`. Test:
`tests/nodes/test_extractor.py`.

- [ ] **Step 1: Add a failing test** to `tests/nodes/test_extractor.py`:

```python
from app.schemas import MedicationEntry  # add to imports


def test_extractor_populates_medication_lists():
    client = LLMClient(backend="mock")
    client.register_mock("extract", lambda prompt: {
        "admission_medications": [
            {"name": "Meropenem", "dose": "1g", "frequency": "q8h", "duration": None,
             "source_quote": "INJ. MEROMAC (Meropenem) 1g IV", "location": "SECTION 5"}],
        "discharge_medications": [
            {"name": "Loperamide", "dose": "2mg", "frequency": "1-0-1", "duration": "5 Days",
             "source_quote": "TAB. LOPERAMIDE 2MG", "location": "SECTION 1"}],
    })
    node = make_extractor_node(client)
    st = AgentState(patient_id="p2", source_segments={
        "SECTION 5": "INJ. MEROMAC (Meropenem) 1g IV",
        "SECTION 1": "TAB. LOPERAMIDE 2MG"})
    st.plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target="medications")]
    out = node(st)
    assert any(m.name == "Meropenem" for m in out.admission_medications)
    assert any(m.name == "Loperamide" for m in out.summary.discharge_medications)
    assert out.plan[0].done and out.step_count == 1
```

- [ ] **Step 2:** Run it → FAIL.

- [ ] **Step 3: Edit `app/nodes/extractor.py`** — add a medications branch. Add this
prompt constant and a helper, and branch in `extractor_node` BEFORE the generic
field logic:

```python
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
```

Add `MedicationEntry` to the schemas import. In `extractor_node`, after computing
`target`, branch:

```python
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
```

(Keep the existing generic-field logic for all other targets unchanged.)

Then edit `app/nodes/planner.py`: add `"medications"` to `_SECTION_TARGETS` so
`default_plan()` includes a medication-extraction objective before RECONCILE:

```python
_SECTION_TARGETS = ["demographics", "diagnoses", "course", "allergies", "followup", "medications"]
```

- [ ] **Step 4:** Run `tests/nodes/test_extractor.py` and `tests/nodes/test_planner.py`
→ all PASS.

- [ ] **Step 5: Commit**

```bash
git add app/nodes/extractor.py app/nodes/planner.py tests/nodes/test_extractor.py
git commit -m "feat: extractor pulls admission+discharge medication lists; plan includes meds"
```

### A4: Verifier proves medication source quotes (no fabricated meds)

**Files:** Modify `app/nodes/verifier.py`. Test: `tests/nodes/test_verifier.py`.

- [ ] **Step 1: Add a failing test**:

```python
from app.schemas import MedicationEntry  # add to imports


def test_verifier_drops_medication_with_unsupported_quote():
    st = AgentState(patient_id="p2", source_segments={"S1": "TAB. LOPERAMIDE 2MG"})
    st.summary.discharge_medications = [
        MedicationEntry(name="Loperamide", source_quote="TAB. LOPERAMIDE 2MG", location="S1"),
        MedicationEntry(name="Ghostpill", source_quote="TAB. GHOSTPILL 5MG", location="S1"),
    ]
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    names = [m.name for m in out.summary.discharge_medications]
    assert "Loperamide" in names
    assert "Ghostpill" not in names  # unsupported quote -> dropped, not fabricated
```

- [ ] **Step 2:** Run it → FAIL.

- [ ] **Step 3: Edit `app/nodes/verifier.py`** — in `verifier_node`, after the scalar/
list field verification loop and before conflict detection, add medication verification:

```python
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
```

Include `meds_dropped` in the verifier trace `result` string (append
`f"; dropped {meds_dropped} unsupported med(s)"`).

- [ ] **Step 4:** Run `tests/nodes/test_verifier.py` → all PASS.

- [ ] **Step 5: Commit**

```bash
git add app/nodes/verifier.py tests/nodes/test_verifier.py
git commit -m "feat: verifier drops medications lacking a supported source quote"
```

### A5: Reconciler node computes the diff from extracted med lists

**Files:** Modify `app/nodes/reconciler.py`. Test: `tests/nodes/test_reconciler.py`.

- [ ] **Step 1: Add a failing test**:

```python
from app.state import AgentState, Objective, ObjectiveKind  # add to imports


def test_reconciler_node_populates_reconciliation_from_state_lists():
    st = AgentState(patient_id="p2")
    st.admission_medications = [MedicationEntry(name="meropenem")]
    st.summary.discharge_medications = [MedicationEntry(name="loperamide")]
    st.plan = [Objective(kind=ObjectiveKind.RECONCILE)]
    out = reconciler_node(st)
    items = out.summary.medication_reconciliation.items
    assert any(i.name == "loperamide" and i.flagged for i in items)   # ADDED, undocumented
    assert any(i.name == "meropenem" for i in items)                  # STOPPED
```

- [ ] **Step 2:** Run it → FAIL.

- [ ] **Step 3: Edit `app/nodes/reconciler.py`** — in `reconciler_node`, compute the
reconciliation from the state lists before counting flags:

```python
    items = reconcile(state.admission_medications,
                      state.summary.discharge_medications, reasons={})
    state.summary.medication_reconciliation.items = items
    flagged = sum(1 for i in items if i.flagged)
```

(Replace the old `items = recon.items` line. `reasons={}` is conservative: every
add/stop/change with no documented reason is flagged for clinician review — exactly the
required behavior. Deriving documented reasons from free text is future work.)

- [ ] **Step 4:** Run `tests/nodes/test_reconciler.py` → all PASS.

- [ ] **Step 5: Commit**

```bash
git add app/nodes/reconciler.py tests/nodes/test_reconciler.py
git commit -m "feat: reconciler node computes med diff from extracted admission/discharge lists"
```

### A6: Widen the sodium-conflict capture window

**Files:** Modify `app/nodes/verifier.py`. Test: `tests/nodes/test_verifier.py`.

- [ ] **Step 1: Add a failing test**:

```python
def test_sodium_conflict_captures_value_after_long_phrase():
    st = AgentState(patient_id="p2", source_segments={
        "S1": "Serum sodium flagged critically low at 128.00 mmol/L",
        "S4": "Sodium: 127.00 mmol/L ... [Na+]: 114 mmol/L"})
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    conflict = next(c for c in out.summary.conflicts if c.field == "serum_sodium")
    values = {round(float(s.value)) for s in conflict.sources}
    assert {128, 127, 114}.issubset(values)
```

- [ ] **Step 2:** Run it → FAIL (128 not captured with the `{0,15}` window).

- [ ] **Step 3: Edit `app/nodes/verifier.py`** — widen the window in `_SODIUM_RE` from
`{0,15}` to `{0,40}`:

```python
_SODIUM_RE = re.compile(r"(?:sodium|\bna\+?\b)[^0-9]{0,40}(\d{2,3}(?:\.\d+)?)", re.IGNORECASE)
```

- [ ] **Step 4:** Run `tests/nodes/test_verifier.py` → all PASS.

- [ ] **Step 5: Commit**

```bash
git add app/nodes/verifier.py tests/nodes/test_verifier.py
git commit -m "fix: widen sodium-conflict capture window to catch all readings"
```

### A-note for Task 14 (graph test): update the mock to exercise medications

When implementing Task 14, the `_mock_client()` handler should also return medication
lists so the end-to-end graph test exercises reconciliation. Extend the handler:

```python
    def handler(prompt):
        if "discharge_medications" in prompt:          # the _MED_PROMPT
            return {"admission_medications": [
                        {"name": "Meropenem", "source_quote": "Meropenem", "location": "S"}],
                    "discharge_medications": [
                        {"name": "Loperamide", "source_quote": "Loperamide", "location": "S"}]}
        if "principal_diagnosis" in prompt:
            return {"fields": [{"field": "principal_diagnosis",
                    "value": "Acute gastroenteritis with dehydration",
                    "source_quote": "ACUTE GASTROENTERITIS WITH DEHYDRATION",
                    "location": "SECTION 1"}]}
        return {"fields": []}
```

And the Task 14 source segment text should include the med quotes (e.g. add
`"Meropenem ... Loperamide ... colitis ... red blood cells"`) so the verifier keeps the
meds and the interaction tool sees the colitis/bloody-stool context. The default plan
now has 11 worker objectives, so with `max_steps=15` the run COMPLETES (step_count≈11)
and writes the draft — keep the assertion `status == "COMPLETED"` reachable.

---

# Addendum B — Safety & control hardening (from the final review)

The final full-implementation review found two CRITICAL defects and several gaps.
Implement these as TDD edits to the existing files. Commit each group separately.
After all groups, run the full suite + the live patient_2 run.

## B1 (CRITICAL): Verify BEFORE reconcile/tools + dynamic escalation re-planning

**Problem 1 (fabrication leak):** `default_plan()` runs RECONCILE and RUN_TOOL *before*
VERIFY, so unverified (possibly fabricated) medications reach the reconciliation and
escalation sections of the clinician-facing draft. **Fix:** VERIFY must run before
RECONCILE and RUN_TOOL so only verified meds are used.

**Problem 2 (shallow re-planning / fixed tool step):** ESCALATE is a fixed step. **Fix:**
seed the plan WITHOUT ESCALATE; the planner dynamically INSERTS an ESCALATE objective
(before COMPOSE) only when there is something to escalate — genuine state-driven
re-planning triggered by what the verifier/reconciler/tool found.

**Files:** `app/nodes/planner.py`. Tests: `tests/nodes/test_planner.py`.

- [ ] **New `default_plan()` order** (still ends with COMPOSE; no ESCALATE seeded):
extract demographics, diagnoses, course, allergies, followup, medications →
**VERIFY → RECONCILE → RUN_TOOL → COMPOSE** (10 seeded objectives).

```python
def default_plan() -> list[Objective]:
    plan = [Objective(kind=ObjectiveKind.EXTRACT_SECTION, target=t)
            for t in _SECTION_TARGETS]            # 6 extracts incl. "medications"
    plan.append(Objective(kind=ObjectiveKind.VERIFY))
    plan.append(Objective(kind=ObjectiveKind.RECONCILE))
    plan.append(Objective(kind=ObjectiveKind.RUN_TOOL, target="drug_interaction_lookup"))
    plan.append(Objective(kind=ObjectiveKind.COMPOSE))
    return plan
```

- [ ] **Dynamic escalation insertion in `planner_node`** (after seeding, before tracing).
Insert an ESCALATE objective immediately before COMPOSE — once — when findings exist:

```python
def _needs_escalation(state) -> bool:
    s = state.summary
    return bool(s.conflicts
                or any(i.flagged for i in s.medication_reconciliation.items)
                or s.escalations)

def _maybe_insert_escalation(state) -> bool:
    """Genuine re-plan: add an ESCALATE step because of what we read. Returns True
    if it inserted one this turn (for tracing)."""
    if any(o.kind == ObjectiveKind.ESCALATE for o in state.plan):
        return False
    compose_idx = next((i for i, o in enumerate(state.plan)
                        if o.kind == ObjectiveKind.COMPOSE and not o.done), None)
    if compose_idx is None or not _needs_escalation(state):
        return False
    state.plan.insert(compose_idx, Objective(kind=ObjectiveKind.ESCALATE))
    return True
```

In `planner_node`: seed if empty, then `inserted = _maybe_insert_escalation(state)`,
and if `inserted`, set the planner trace `reasoning` to mention it
(e.g. `"re-planning: inserting ESCALATE (found conflicts/flags/interactions)"`).

- [ ] **Tests:** update `test_default_plan_*` to expect 10 seeded objectives, COMPOSE
last, and **no** ESCALATE in the seed. Add:
```python
def test_planner_inserts_escalation_when_conflicts_present():
    st = AgentState(patient_id="p2")
    st.plan = default_plan()
    st.summary.conflicts.append(Conflict(field="serum_sodium", sources=[]))
    planner_node(st)
    kinds = [o.kind for o in st.plan]
    assert ObjectiveKind.ESCALATE in kinds
    assert kinds.index(ObjectiveKind.ESCALATE) < kinds.index(ObjectiveKind.COMPOSE)

def test_planner_skips_escalation_when_nothing_to_escalate():
    st = AgentState(patient_id="p2")
    st.plan = default_plan()
    planner_node(st)
    assert all(o.kind != ObjectiveKind.ESCALATE for o in st.plan)
```
(Import `Conflict` from `app.schemas`.)

- [ ] Commit: `git commit -m "fix: verify before reconcile/tools; dynamic state-driven escalation re-plan"`

## B2 (CRITICAL): Cap-hit always composes a flagged partial draft + correct status

**Problem:** on cap-hit the graph ends with NO draft and status stays `RUNNING`
(the `STOPPED_STEP_CAP` set inside the edge function is discarded by LangGraph).

**Files:** `app/nodes/planner.py` (set status in the NODE), `app/nodes/composer.py`
(note remaining objectives), `app/graph.py` (composer → END). Tests: `test_planner.py`,
`test_graph.py`, and a new cap test.

- [ ] **In `planner_node`** (a node — persisted): set the terminal status here, not in
the edge:
```python
    if state.cap_reached() and state.status == "RUNNING":
        state.status = "STOPPED_STEP_CAP"
```

- [ ] **In `route_after_planner`**: always guarantee a draft. Replace the cap/finish
logic so cap-hit and plan-complete both go through the composer:
```python
def route_after_planner(state: AgentState) -> str:
    if state.cap_reached():
        # Do not start new work; write a partial, flagged draft and stop.
        return "composer" if _compose_pending(state) else "finish"
    obj = state.next_objective()
    if obj is None:
        return "composer" if _compose_pending(state) else "finish"
    return {ObjectiveKind.EXTRACT_SECTION: "extractor", ObjectiveKind.RECONCILE: "reconciler",
            ObjectiveKind.RUN_TOOL: "tools", ObjectiveKind.VERIFY: "verifier",
            ObjectiveKind.ESCALATE: "escalate", ObjectiveKind.COMPOSE: "composer",
            ObjectiveKind.FINISH: "finish"}[obj.kind]
```
where `_compose_pending(state)` returns True if no COMPOSE objective has been marked
done yet (track via a `state` flag or check the trace). Simplest: add a boolean
`composed: bool = False` field to `AgentState` (default False); composer sets it True;
`_compose_pending` returns `not state.composed`. This prevents an infinite
composer↔planner loop on cap-hit.

- [ ] **In `app/graph.py`**: make composer terminal — `g.add_edge("composer", END)`
instead of `g.add_edge("composer", "planner")`. (All other workers still → planner.)
This guarantees composer runs at most once and the graph then ends.

- [ ] **In `composer_node`**: set `state.composed = True`; keep "set COMPLETED only if
status == 'RUNNING'" (so `STOPPED_STEP_CAP` survives). When status is
`STOPPED_STEP_CAP`, append a section to the draft markdown listing the remaining
(not-done) objectives, e.g.:
```
## ⚠️ INCOMPLETE — step cap reached
Remaining objectives not completed: EXTRACT_SECTION:course, RECONCILE, ...
This draft is partial. All unfilled fields are flagged MISSING/PENDING.
```

- [ ] **Tests:**
  - Rewrite `test_route_finish_when_cap_reached` → now routes to `"composer"` when a
    draft hasn't been composed; and add `test_planner_node_sets_cap_status`:
    ```python
    def test_planner_node_sets_stopped_status_on_cap():
        st = AgentState(patient_id="p2", max_steps=1)
        st.step_count = 1
        st.plan = default_plan()
        planner_node(st)
        assert st.status == "STOPPED_STEP_CAP"
    ```
  - Add an end-to-end cap test in `tests/test_graph.py`:
    ```python
    def test_graph_cap_hit_still_writes_partial_draft(tmp_path):
        deps = AgentDeps(client=_mock_client(), drafts_dir=tmp_path/"d",
                         escalations_dir=tmp_path/"e")
        graph = build_graph(deps)
        st = AgentState(patient_id="p2", max_steps=3, source_segments={"S1": "x"})
        final = AgentState.model_validate(graph.invoke(st, config={"recursion_limit": 50}))
        assert final.status == "STOPPED_STEP_CAP"
        assert (tmp_path/"d"/"p2_draft.md").exists()   # partial draft STILL written
    ```
  - Keep the normal e2e graph test asserting `status == "COMPLETED"` and draft exists.

- [ ] Commit: `git commit -m "fix: cap-hit always composes flagged partial draft, status set in node"`

## B3 (important): Explicit recursion_limit

The graph runs ~22 node-executions; LangGraph's default `recursion_limit` is 25. Set an
explicit comfortable limit so the agent can never crash with `GraphRecursionError`.

- [ ] In `app/run.py` `run_patient`: `final = AgentState.model_validate(graph.invoke(state, config={"recursion_limit": 50}))`.
- [ ] In `tests/test_graph.py` and `tests/test_e2e_patient2.py`: pass
`config={"recursion_limit": 50}` to every `graph.invoke(...)`.
- [ ] Commit: `git commit -m "fix: explicit recursion_limit so the graph cannot crash"`

## B4 (important): Second conflict detector — UTI diagnosis vs negative urine culture

Requirement 6 is currently demonstrated on serum sodium only. Add a deterministic
detector for the striking patient_2 conflict: a UTI diagnosis alongside a urine culture
reporting NO significant bacteriuria.

**Files:** `app/nodes/verifier.py`. Test: `tests/nodes/test_verifier.py`.

- [ ] Add and call from `verifier_node`:
```python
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
```
Append it to `state.summary.conflicts` in `verifier_node` if found and not already
present (guard on field name, like the sodium one). Count it in the trace.

- [ ] Test:
```python
def test_uti_vs_negative_culture_conflict_detected():
    st = AgentState(patient_id="p2", source_segments={
        "S1": "Primary Diagnosis: URINARY TRACT INFECTION",
        "S4": "Final Confirmed Report: NO SIGNIFICANT BACTERIURIA"})
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    assert any(c.field == "uti_vs_urine_culture" for c in out.summary.conflicts)
```

- [ ] Commit: `git commit -m "feat: detect UTI-diagnosis vs negative-urine-culture conflict"`

## B5 (important): Tool node genuinely DECIDES whether to call

Requirement 7 ("decide when") — make the interaction lookup a decision, not an
unconditional step.

**Files:** `app/nodes/tool_nodes.py`. Test: `tests/` (extend graph or a focused test).

- [ ] In `make_tools_node`'s node: if there are no discharge medications, DECIDE not to
call the tool — mark the objective done and trace
`result="decided to skip: no discharge medications to check"` (action
`"DECIDE:skip drug_interaction_lookup"`). Otherwise call as before. This makes the
"decide when" explicit and avoids a meaningless `check([])` call.

- [ ] Add a focused test (e.g. in a new `tests/nodes/test_tool_nodes.py`):
```python
from app.state import AgentState, Objective, ObjectiveKind
from app.nodes.tool_nodes import make_tools_node
from app.tools.drug_interactions import DrugInteractionLookupTool

def test_tools_node_skips_when_no_meds():
    node = make_tools_node(DrugInteractionLookupTool())
    st = AgentState(patient_id="p2")
    st.plan = [Objective(kind=ObjectiveKind.RUN_TOOL, target="drug_interaction_lookup")]
    out = node(st)
    assert "skip" in out.trace[-1].result.lower()

def test_tools_node_flags_loperamide_in_colitis():
    from app.schemas import MedicationEntry
    node = make_tools_node(DrugInteractionLookupTool())
    st = AgentState(patient_id="p2", source_segments={"S": "colitis; red blood cells"})
    st.summary.discharge_medications = [MedicationEntry(name="loperamide")]
    st.plan = [Objective(kind=ObjectiveKind.RUN_TOOL, target="drug_interaction_lookup")]
    out = node(st)
    assert any(e.category == "INTERACTION" for e in out.summary.escalations)
```

- [ ] Commit: `git commit -m "feat: tool node decides whether to call interaction lookup"`

## B-final: full suite + live run
- [ ] `python -m pytest -q` — all green (~66 tests).
- [ ] `python -m app.run --patient patient_2` — confirm COMPLETED, draft shows BOTH the
  sodium conflict AND the UTI-vs-culture conflict, MISSING flags, DRAFT label.
- [ ] `python -m app.run --patient patient_2 --max-steps 4` — confirm it still writes a
  PARTIAL draft and reports `STOPPED_STEP_CAP` (not RUNNING, not a crash).
