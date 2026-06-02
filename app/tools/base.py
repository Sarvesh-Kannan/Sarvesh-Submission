# app/tools/base.py
"""Every external/tool call goes through here so the agent can retry, time out,
detect empty results, and report failure WITHOUT crashing and WITHOUT pretending
a failed call succeeded."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable, Optional


@dataclass
class ToolResult:
    ok: bool
    value: Any = None
    error: Optional[str] = None
    attempts: int = 0


def call_with_resilience(
    fn: Callable[[], Any],
    *,
    retries: int = 3,
    timeout_s: float = 10.0,
    backoff_s: float = 0.01,
    empty_is_failure: bool = False,
    fault_injection: bool = False,
) -> ToolResult:
    """Run `fn` up to `retries` times. Returns a ToolResult; never raises."""
    if fault_injection:
        return ToolResult(ok=False, error="fault_injection: forced failure", attempts=0)

    last_error = "unknown error"
    for attempt in range(1, retries + 1):
        start = time.monotonic()
        try:
            value = fn()
        except Exception as exc:  # noqa: BLE001 - we deliberately catch all tool errors
            last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(backoff_s)
            continue
        elapsed = time.monotonic() - start
        if elapsed > timeout_s:
            last_error = f"timeout after {elapsed:.2f}s"
            continue
        if empty_is_failure and (value is None or value == [] or value == ""):
            last_error = "empty result"
            return ToolResult(ok=False, value=None, error=last_error, attempts=attempt)
        return ToolResult(ok=True, value=value, attempts=attempt)
    return ToolResult(ok=False, value=None, error=last_error, attempts=retries)
