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
