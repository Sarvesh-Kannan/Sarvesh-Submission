import json
import app.vision_ingest as vi
from app.llm import LLMClient


def test_transcribe_pdf_builds_segments_and_caches(tmp_path, monkeypatch):
    # Avoid needing a real PDF/renderer: monkeypatch the renderer.
    monkeypatch.setattr(vi, "render_pdf_to_images", lambda p, dpi=150, max_pages=None: [b"i1", b"i2"])
    client = LLMClient(backend="mock")
    pages = {"n": 0}
    def handler(prompt, images):
        pages["n"] += 1
        return f"DOCUMENT TYPE: page\nvalue {pages['n']}"
    client.register_vision_mock("transcribe", handler)
    cache = tmp_path / "cache.json"
    segs = vi.transcribe_pdf(tmp_path / "x.pdf", client, cache_path=cache)
    assert len(segs) == 2
    assert any("value 1" in v for v in segs.values())
    assert cache.exists()
    # second call uses cache (handler not invoked again)
    before = pages["n"]
    segs2 = vi.transcribe_pdf(tmp_path / "x.pdf", client, cache_path=cache)
    assert pages["n"] == before        # served from cache
    assert segs2 == segs


def test_transcribe_skips_empty_pages(tmp_path, monkeypatch):
    monkeypatch.setattr(vi, "render_pdf_to_images", lambda p, dpi=150, max_pages=None: [b"a", b"b"])
    client = LLMClient(backend="mock")
    client.register_vision_mock("transcribe", lambda prompt, images: "   " if id(images) else "")
    cache = tmp_path / "c.json"
    segs = vi.transcribe_pdf(tmp_path / "x.pdf", client, cache_path=cache)
    assert segs == {}                  # blank transcriptions are dropped, never fabricated
    assert not cache.exists()          # empty result is NOT cached (no cache poisoning)


def test_corrupt_cache_does_not_crash_and_retranscribes(tmp_path, monkeypatch):
    monkeypatch.setattr(vi, "render_pdf_to_images", lambda p, dpi=150, max_pages=None: [b"i1"])
    client = LLMClient(backend="mock")
    client.register_vision_mock("transcribe", lambda prompt, images: "DOCUMENT TYPE: x\nvalue 1")
    cache = tmp_path / "c.json"
    cache.write_text("{ this is not valid json", encoding="utf-8")   # truncated/corrupt
    segs = vi.transcribe_pdf(tmp_path / "x.pdf", client, cache_path=cache)
    assert any("value 1" in v for v in segs.values())   # re-transcribed instead of crashing
