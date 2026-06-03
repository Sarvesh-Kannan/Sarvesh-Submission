# tests/test_ingest.py
import app.ingest as ingest
from app.ingest import segment_text, extract_segments
from app.llm import LLMClient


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


def test_extract_segments_prefers_vision_for_anthropic_client(tmp_path, monkeypatch):
    (tmp_path / "source.pdf").write_bytes(b"%PDF-1.4 fake")
    (tmp_path / "source_notes.md").write_text("## S\nfallback text\n", encoding="utf-8")
    monkeypatch.setattr(ingest, "_vision_available", lambda c: True)
    monkeypatch.setattr("app.vision_ingest.transcribe_pdfs",
                        lambda pdfs, client, cache_path=None, **k: {"page_1": "VISION sodium 127"})
    segs = ingest.extract_segments(tmp_path, client=LLMClient(backend="anthropic"))
    assert any("VISION" in v for v in segs.values())   # used vision, not the markdown


def test_extract_segments_reads_multiple_pdfs(tmp_path, monkeypatch):
    (tmp_path / "admission.pdf").write_bytes(b"%PDF-1.4 a")
    (tmp_path / "labs.pdf").write_bytes(b"%PDF-1.4 b")
    monkeypatch.setattr(ingest, "_vision_available", lambda c: True)
    captured = {}

    def fake(pdfs, client, cache_path=None, **k):
        captured["n"] = len(list(pdfs))
        return {"admission_p1": "x", "labs_p1": "y"}

    monkeypatch.setattr("app.vision_ingest.transcribe_pdfs", fake)
    segs = ingest.extract_segments(tmp_path, client=LLMClient(backend="anthropic"))
    assert captured["n"] == 2          # both uploaded PDFs handed to vision
    assert set(segs) == {"admission_p1", "labs_p1"}


def test_extract_segments_falls_back_to_markdown_without_vision(tmp_path):
    (tmp_path / "source_notes.md").write_text("## S\nfallback text\n", encoding="utf-8")
    segs = ingest.extract_segments(tmp_path, client=None)
    assert any("fallback text" in v for v in segs.values())
