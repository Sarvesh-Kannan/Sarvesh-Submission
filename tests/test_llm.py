# tests/test_llm.py
from app.llm import LLMClient, extract_json, resolve_backend


def test_extract_json_from_fenced_block():
    raw = 'here is output:\n```json\n{"a": 1, "b": [2,3]}\n```\nthanks'
    assert extract_json(raw) == {"a": 1, "b": [2, 3]}


def test_extract_json_bare_object():
    assert extract_json('{"x": "y"}') == {"x": "y"}


def test_extract_json_returns_none_on_garbage():
    assert extract_json("no json here") is None


def test_mock_backend_is_deterministic():
    client = LLMClient(backend="mock")
    handler_called = {"n": 0}

    def handler(prompt):
        handler_called["n"] += 1
        return {"echo": "ok"}

    client.register_mock("greet", handler)
    out1 = client.complete_json("greet", "hello")
    out2 = client.complete_json("greet", "hello")
    assert out1 == out2 == {"echo": "ok"}
    assert handler_called["n"] == 2


def test_vision_mock_backend_is_deterministic():
    client = LLMClient(backend="mock")
    seen = {}
    def handler(prompt, images):
        seen["n_images"] = len(images)
        return "DOCUMENT TYPE: lab\nSodium 127 mmol/L"
    client.register_vision_mock("transcribe", handler)
    assert client.has_vision_mock("transcribe")
    out = client.complete_vision("transcribe", "transcribe this", [b"img1", b"img2"])
    assert "Sodium 127" in out
    assert seen["n_images"] == 2


def test_vision_unregistered_task_raises():
    import pytest
    client = LLMClient(backend="mock")
    with pytest.raises(KeyError):
        client.complete_vision("transcribe", "p", [b"x"])


def test_resolve_backend_prefers_gemini_when_key_present(monkeypatch):
    monkeypatch.delenv("LLM_BACKEND", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "y")   # gemini still wins
    assert resolve_backend() == "gemini"


def test_resolve_backend_falls_back_to_anthropic_then_mock(monkeypatch):
    monkeypatch.delenv("LLM_BACKEND", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "y")
    assert resolve_backend() == "anthropic"
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert resolve_backend() == "mock"


def test_gemini_default_model_and_explicit_override(monkeypatch):
    monkeypatch.delenv("LLM_BACKEND", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    client = LLMClient()
    assert client.backend == "gemini"
    assert client.model.startswith("gemini")
    # explicit backend overrides env auto-detection
    assert LLMClient(backend="mock").backend == "mock"
