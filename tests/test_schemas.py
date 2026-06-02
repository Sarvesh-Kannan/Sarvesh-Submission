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
