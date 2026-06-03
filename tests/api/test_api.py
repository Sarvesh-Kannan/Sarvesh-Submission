# tests/api/test_api.py
"""API tests run fully offline: we override the LLM dependency with a deterministic
mock client (no network). Even with zero extraction the agent must produce a DRAFT,
flag everything MISSING (no fabrication), and surface the deterministic conflicts."""
import json

from fastapi.testclient import TestClient

from app.api.main import app, get_llm_client
from app.llm import LLMClient


def _mock_client_factory():
    # bare mock; the service registers a default 'extract' handler (extract nothing)
    return LLMClient(backend="mock")


app.dependency_overrides[get_llm_client] = _mock_client_factory
client = TestClient(app)


def test_health_reports_backend():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["backend"] == "mock"


def test_patients_lists_patient_2():
    r = client.get("/api/patients")
    assert r.status_code == 200
    assert "patient_2" in r.json()["patients"]


def test_process_patient_returns_draft_with_flags_and_conflicts():
    r = client.post("/api/process_patient", json={"patient_id": "patient_2"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "COMPLETED"
    assert "DRAFT" in body["draft_markdown"].upper()
    assert "MISSING/PENDING - FLAG FOR CLINICIAN REVIEW" in body["draft_markdown"]
    # deterministic conflicts surface even with no LLM extraction
    fields = {c["field"] for c in body["conflicts"]}
    assert "serum_sodium" in fields
    assert len(body["trace"]) >= 5


def test_process_unknown_patient_404():
    r = client.post("/api/process_patient", json={"patient_id": "nope"})
    assert r.status_code == 404


def test_upload_creates_patient_folder_with_pdfs():
    import shutil
    from app.api import service
    files = [
        ("files", ("admission.pdf", b"%PDF-1.4 a", "application/pdf")),
        ("files", ("labs.pdf", b"%PDF-1.4 b", "application/pdf")),
    ]
    r = client.post("/api/upload", files=files)
    assert r.status_code == 200
    body = r.json()
    assert body["patient_id"].startswith("upload-")
    assert set(body["files"]) == {"admission.pdf", "labs.pdf"}
    assert body["patient_id"] in service.list_patients()
    shutil.rmtree(service.DATA_DIR / body["patient_id"], ignore_errors=True)


def test_upload_rejects_non_pdf():
    r = client.post("/api/upload", files=[("files", ("n.txt", b"x", "text/plain"))])
    assert r.status_code == 400


def test_stream_trace_emits_steps_then_complete():
    # finite SSE stream: TestClient returns the full body once it ends
    r = client.get("/api/stream_trace", params={"patient_id": "patient_2"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    events = [json.loads(line[len("data: "):])
              for line in r.text.splitlines() if line.startswith("data: ")]
    types = [e["type"] for e in events]
    assert types[0] == "start"
    assert "step" in types
    assert types[-1] == "complete"
    # the final event carries the assembled draft + conflicts
    final = events[-1]["result"]
    assert "DRAFT" in final["draft_markdown"].upper()
    assert any(c["field"] == "serum_sodium" for c in final["conflicts"])
