# tests/test_llm.py
from app.llm import LLMClient, extract_json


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
