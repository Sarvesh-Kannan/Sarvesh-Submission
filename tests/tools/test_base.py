# tests/tools/test_base.py
import pytest
from app.tools.base import call_with_resilience, ToolResult


def test_retries_then_succeeds():
    calls = {"n": 0}
    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("transient")
        return "value"
    res = call_with_resilience(flaky, retries=3, timeout_s=1.0)
    assert res.ok and res.value == "value"
    assert res.attempts == 3


def test_exhausts_retries_and_reports_without_raising():
    def always_fail():
        raise RuntimeError("boom")
    res = call_with_resilience(always_fail, retries=2, timeout_s=1.0)
    assert not res.ok
    assert res.value is None
    assert "boom" in res.error


def test_empty_result_is_flagged_not_treated_as_success():
    res = call_with_resilience(lambda: None, retries=1, timeout_s=1.0,
                               empty_is_failure=True)
    assert not res.ok
    assert "empty" in res.error.lower()


def test_fault_injection_forces_failure():
    res = call_with_resilience(lambda: "ok", retries=1, timeout_s=1.0,
                               fault_injection=True)
    assert not res.ok
