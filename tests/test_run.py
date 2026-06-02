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


def test_run_patient_offline_no_handlers_does_not_crash(tmp_path):
    pdir = tmp_path / "patient_x"; pdir.mkdir()
    (pdir / "source_notes.md").write_text(
        "## SECTION 1\n* Sodium: 128.00 mmol/L\n## SECTION 4\n* Sodium: 114 mmol/L\n",
        encoding="utf-8")
    out = tmp_path / "outputs"
    status = run_patient(pdir, out, client=LLMClient(backend="mock"))
    assert (out / "drafts" / "patient_x_draft.md").exists()
    assert status == "COMPLETED"
    draft = (out / "drafts" / "patient_x_draft.md").read_text(encoding="utf-8")
    assert "MISSING/PENDING - FLAG FOR CLINICIAN REVIEW" in draft
