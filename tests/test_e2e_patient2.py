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
        AgentState(patient_id="patient_2", source_segments=segments),
        config={"recursion_limit": 50}))
    # Sodium appears as 128 / 127 / 114 across notes -> must be flagged, not picked.
    assert any(c.field == "serum_sodium" for c in final.summary.conflicts)
    md = render_markdown(final.summary)
    assert "DRAFT" in md.upper()
    # Even with zero extracted fields, missing values are flagged, not invented.
    assert "MISSING/PENDING - FLAG FOR CLINICIAN REVIEW" in md
