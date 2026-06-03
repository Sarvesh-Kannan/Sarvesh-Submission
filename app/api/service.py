# app/api/service.py
"""Thin service layer between the FastAPI endpoints and the LangGraph supervisor.

`iter_run` is the core: it drives the compiled graph with `stream_mode="values"`
and yields one event per *new* trace record as the supervisor delegates to its
sub-agents, then a final `complete` event carrying the assembled draft. The web
layer streams these as Server-Sent Events; `run_to_completion` consumes the same
generator for the non-streaming endpoint. Keeping a single source of truth means
the live trace and the final result can never disagree."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator, Optional

from app.graph import AgentDeps, build_graph
from app.ingest import extract_segments
from app.llm import LLMClient, ensure_offline_extract
from app.nodes.composer import render_markdown
from app.state import AgentState

DATA_DIR = Path("data/patients")
OUT_DIR = Path("outputs")


def list_patients(data_dir: Path = DATA_DIR) -> list[str]:
    if not Path(data_dir).exists():
        return []
    return sorted(p.name for p in Path(data_dir).iterdir() if p.is_dir())


def _result_dict(state: AgentState) -> dict:
    """Structured result the frontend renders (draft + safety highlights + trace)."""
    return {
        "patient_id": state.patient_id,
        "status": state.status,
        "steps": state.step_count,
        "max_steps": state.max_steps,
        "backend": None,  # filled by caller (client not on state)
        "draft_markdown": render_markdown(state.summary),
        "summary": state.summary.model_dump(mode="json"),
        "conflicts": [c.model_dump(mode="json") for c in state.summary.conflicts],
        "escalations": [e.model_dump(mode="json") for e in state.summary.escalations],
        "trace": [r.model_dump(mode="json") for r in state.trace],
    }


def iter_run(patient_id: str, client: LLMClient, *, no_vision: bool = True,
             max_pages: Optional[int] = None, max_steps: int = 15,
             data_dir: Path = DATA_DIR, out_dir: Path = OUT_DIR) -> Iterator[dict]:
    """Yield streaming events: {'type':'step','record':{...}} per new trace record,
    then {'type':'complete','result':{...}}. Raises only on unexpected errors; the
    agent itself degrades safely (MISSING fields) rather than crashing."""
    patient_dir = Path(data_dir) / patient_id
    # Offline demo mode: deterministic source-grounded extraction for screenshots/video.
    if os.getenv("DEMO_EXTRACT") == "1" and client.backend == "mock" and not client.has_mock("extract"):
        from app.api.demo_extract import register_demo_extract
        register_demo_extract(client)
    ensure_offline_extract(client)  # no-op if a handler is already registered
    segments = extract_segments(patient_dir, client=client,
                                use_vision=not no_vision, max_pages=max_pages)
    deps = AgentDeps(client=client, drafts_dir=Path(out_dir) / "drafts",
                     escalations_dir=Path(out_dir) / "escalations")
    graph = build_graph(deps)
    state = AgentState(patient_id=patient_id, source_segments=segments, max_steps=max_steps)

    emitted = 0
    last = None
    for values in graph.stream(state, stream_mode="values", config={"recursion_limit": 50}):
        trace = values.get("trace", []) if isinstance(values, dict) else values.trace
        while emitted < len(trace):
            rec = trace[emitted]
            yield {"type": "step",
                   "record": rec.model_dump(mode="json") if hasattr(rec, "model_dump") else rec}
            emitted += 1
        last = values

    final = AgentState.model_validate(last) if last is not None else state
    result = _result_dict(final)
    result["backend"] = client.backend
    result["model"] = client.model
    yield {"type": "complete", "result": result}


def run_to_completion(patient_id: str, client: LLMClient, **opts) -> dict:
    """Run the agent fully and return the structured result (non-streaming)."""
    result = None
    for event in iter_run(patient_id, client, **opts):
        if event["type"] == "complete":
            result = event["result"]
    return result
