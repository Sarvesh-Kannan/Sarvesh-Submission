# tests/learning/test_composer_hook.py
"""Test that the optional correction_memory_path hook in make_composer_node:
  - writes a *_draft.improved.md alongside the raw draft when a memory file exists;
  - NEVER overwrites the raw *_draft.md;
  - preserves every MISSING safety flag (factual-coverage guard intact).
"""
import json

from app.graph import AgentDeps, build_graph
from app.learning.correction_memory import CorrectionMemory
from app.llm import LLMClient
from app.schemas import MISSING_FLAG
from app.state import AgentState


def _mock_client():
    """Minimal mock: returns empty fields so the draft is full of MISSING flags."""
    client = LLMClient(backend="mock")
    client.register_mock("extract", lambda prompt: {"fields": []})
    return client


def test_composer_hook_writes_improved_draft_and_preserves_missing_flag(tmp_path):
    # Build a CorrectionMemory file with one innocuous substitution rule
    # that does NOT touch any flag or number so the guard allows it.
    mem_path = tmp_path / "mem.json"
    mem = CorrectionMemory(store_path=mem_path)
    # Teach: "DRAFT" -> "draft" (lower-case cosmetic change, no flag/number affected)
    mem.learn_from_pair(
        "This is a DRAFT document.",
        "This is a draft document.",
    )

    deps = AgentDeps(
        client=_mock_client(),
        drafts_dir=tmp_path / "drafts",
        escalations_dir=tmp_path / "esc",
        correction_memory_path=mem_path,
    )
    graph = build_graph(deps)
    st = AgentState(patient_id="pHook", max_steps=15, source_segments={"S1": "x"})
    final = AgentState.model_validate(graph.invoke(st, config={"recursion_limit": 50}))

    drafts = tmp_path / "drafts"
    raw_path = drafts / "pHook_draft.md"
    improved_path = drafts / "pHook_draft.improved.md"

    # Raw draft must always exist and must NOT be overwritten.
    assert raw_path.exists(), "raw draft must be written"
    raw_md = raw_path.read_text(encoding="utf-8")

    # Improved draft must also be written when memory file exists.
    assert improved_path.exists(), "improved draft must be written when correction_memory_path is set"
    improved_md = improved_path.read_text(encoding="utf-8")

    # Safety: every MISSING flag in the raw draft must still be in the improved draft.
    raw_missing_count = raw_md.count(MISSING_FLAG)
    assert raw_missing_count > 0, "test assumes at least one MISSING flag (mock returns no fields)"
    assert improved_md.count(MISSING_FLAG) >= raw_missing_count, (
        "MISSING flags must be preserved: correction memory guard must not drop any flag"
    )


def test_composer_hook_skipped_when_memory_file_absent(tmp_path):
    """When correction_memory_path points to a non-existent file, no improved draft is created."""
    deps = AgentDeps(
        client=_mock_client(),
        drafts_dir=tmp_path / "drafts",
        escalations_dir=tmp_path / "esc",
        correction_memory_path=tmp_path / "nonexistent_mem.json",
    )
    graph = build_graph(deps)
    st = AgentState(patient_id="pNoMem", max_steps=15, source_segments={"S1": "x"})
    graph.invoke(st, config={"recursion_limit": 50})

    drafts = tmp_path / "drafts"
    assert (drafts / "pNoMem_draft.md").exists(), "raw draft must still be written"
    assert not (drafts / "pNoMem_draft.improved.md").exists(), (
        "improved draft must NOT be written when memory file is absent"
    )


def test_composer_hook_skipped_when_no_memory_path(tmp_path):
    """When correction_memory_path is None (default), no improved draft is created."""
    deps = AgentDeps(
        client=_mock_client(),
        drafts_dir=tmp_path / "drafts",
        escalations_dir=tmp_path / "esc",
        # correction_memory_path defaults to None
    )
    graph = build_graph(deps)
    st = AgentState(patient_id="pNone", max_steps=15, source_segments={"S1": "x"})
    graph.invoke(st, config={"recursion_limit": 50})

    drafts = tmp_path / "drafts"
    assert (drafts / "pNone_draft.md").exists()
    assert not (drafts / "pNone_draft.improved.md").exists()
