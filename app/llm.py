# app/llm.py
"""LLM access with two backends:
  - "anthropic": real Claude API (used when ANTHROPIC_API_KEY is set).
  - "mock": deterministic, offline; routes by a registered task name. Lets the
    whole agent run and be tested without a key.
Includes JSON extraction because we ask the model for strict JSON."""
from __future__ import annotations

import json
import os
import re
from typing import Callable, Optional

from app.tools.base import call_with_resilience

_JSON_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", re.DOTALL)


def extract_json(raw: str):
    """Pull the first JSON object/array out of an LLM response, or None."""
    if not raw:
        return None
    m = _JSON_FENCE.search(raw)
    candidate = m.group(1) if m else None
    if candidate is None:
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1 and end > start:
            candidate = raw[start:end + 1]
    if candidate is None:
        return None
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        return None


def resolve_backend(explicit: Optional[str] = None) -> str:
    if explicit:
        return explicit
    env = os.getenv("LLM_BACKEND")
    if env:
        return env
    return "anthropic" if os.getenv("ANTHROPIC_API_KEY") else "mock"


class LLMClient:
    def __init__(self, backend: Optional[str] = None, model: Optional[str] = None):
        self.backend = resolve_backend(backend)
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
        self._mocks: dict[str, Callable[[str], dict]] = {}
        self._vision_mocks: dict[str, Callable] = {}

    def register_mock(self, task: str, handler: Callable[[str], dict]) -> None:
        self._mocks[task] = handler

    def has_mock(self, task: str) -> bool:
        return task in self._mocks

    def complete_json(self, task: str, prompt: str, retries: int = 3) -> Optional[dict]:
        if self.backend == "mock":
            handler = self._mocks.get(task)
            if handler is None:
                raise KeyError(f"no mock registered for task '{task}'")
            return handler(prompt)
        result = call_with_resilience(
            lambda: self._anthropic_call(prompt), retries=retries, timeout_s=60.0,
            empty_is_failure=True,
        )
        if not result.ok:
            return None
        return extract_json(result.value)

    def register_vision_mock(self, task: str, handler) -> None:
        self._vision_mocks[task] = handler

    def has_vision_mock(self, task: str) -> bool:
        return task in self._vision_mocks

    def complete_vision(self, task: str, prompt: str, images: list[bytes],
                        retries: int = 3) -> Optional[str]:
        if self.backend == "mock":
            handler = self._vision_mocks.get(task)
            if handler is None:
                raise KeyError(f"no vision mock registered for task '{task}'")
            return handler(prompt, images)
        result = call_with_resilience(
            lambda: self._anthropic_vision(prompt, images),
            retries=retries, timeout_s=180.0, empty_is_failure=True)
        return result.value if result.ok else None

    def _anthropic_vision(self, prompt: str, images: list[bytes]) -> str:
        import base64
        import anthropic
        client = anthropic.Anthropic(timeout=120.0)
        content = [{"type": "image", "source": {"type": "base64",
                    "media_type": "image/png",
                    "data": base64.standard_b64encode(img).decode()}}
                   for img in images]
        content.append({"type": "text", "text": prompt})
        msg = client.messages.create(model=self.model, max_tokens=4000,
                                     messages=[{"role": "user", "content": content}])
        return "".join(b.text for b in msg.content if b.type == "text")

    def _anthropic_call(self, prompt: str) -> str:
        import anthropic
        # Pass SDK-level timeout so slow/hung calls are actually interrupted;
        # call_with_resilience's timeout is cooperative/post-hoc and cannot
        # interrupt a blocking network call.
        client = anthropic.Anthropic(timeout=60.0)
        msg = client.messages.create(
            model=self.model,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(block.text for block in msg.content if block.type == "text")
