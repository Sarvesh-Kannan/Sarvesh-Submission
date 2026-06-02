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
