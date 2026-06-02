# tests/test_ingest.py
from app.ingest import segment_text, extract_segments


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
