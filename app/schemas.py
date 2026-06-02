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
