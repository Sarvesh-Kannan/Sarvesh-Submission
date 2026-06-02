# app/state.py
"""The agent's working memory. This is the LangGraph channel: nodes read it,
mutate it, and return it. It tracks the plan, step budget, partial summary,
and the full reasoning trace."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from app.schemas import DischargeSummary, MedicationEntry, StepRecord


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
    admission_medications: list[MedicationEntry] = Field(default_factory=list)
    plan: list[Objective] = Field(default_factory=list)
    step_count: int = 0
    max_steps: int = 15
    summary: Optional[DischargeSummary] = None  # set in model_post_init below
    trace: list[StepRecord] = Field(default_factory=list)
    status: str = "RUNNING"
    fault_injection: bool = False
    last_route: Optional[str] = None
    composed: bool = False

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
