# app/llm.py
"""LLM access with pluggable backends:
  - "gemini": real Google Gemini API (used when GEMINI_API_KEY / GOOGLE_API_KEY is set).
              Multimodal, so it also powers the scanned-PDF vision transcription.
  - "anthropic": real Claude API (used when ANTHROPIC_API_KEY is set).
  - "mock": deterministic, offline; routes by a registered task name. Lets the
            whole agent run and be tested without any key.
Includes JSON extraction because we ask the model for strict JSON."""
from __future__ import annotations

import json
import os
import re
from typing import Callable, Optional

from app.tools.base import call_with_resilience

_JSON_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", re.DOTALL)

# Per-backend default models (override via env).
_DEFAULT_MODELS = {
    "gemini": ("GEMINI_MODEL", "gemini-3.5-flash"),
    "anthropic": ("ANTHROPIC_MODEL", "claude-sonnet-4-6"),
}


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


def _gemini_key() -> Optional[str]:
    return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")


# Substrings that mark a transient Gemini error worth retrying on a different model.
_GEMINI_TRANSIENT = ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE", "500", "INTERNAL")


def _is_transient_gemini_error(exc: Exception) -> bool:
    msg = str(exc)
    return any(tok in msg for tok in _GEMINI_TRANSIENT)


def ensure_offline_extract(client: "LLMClient") -> bool:
    """Offline/no-key safety net: if on the mock backend with no extract handler,
    register a no-op so the agent runs with NO extraction (every field flagged
    MISSING) instead of crashing. Returns True if it registered one. Never fabricates.
    Single source of truth shared by the CLI, the API and the diagnostics."""
    if client.backend == "mock" and not client.has_mock("extract"):
        client.register_mock("extract", lambda prompt: {})
        return True
    return False


def resolve_backend(explicit: Optional[str] = None) -> str:
    """Decide which backend to use. Gemini is preferred when its key is present
    (this project's default provider), then Anthropic, else the offline mock."""
    if explicit:
        return explicit
    env = os.getenv("LLM_BACKEND")
    if env:
        return env
    if _gemini_key():
        return "gemini"
    if os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic"
    return "mock"


class LLMClient:
    def __init__(self, backend: Optional[str] = None, model: Optional[str] = None):
        self.backend = resolve_backend(backend)
        self.model = model or self._default_model()
        self._mocks: dict[str, Callable[[str], dict]] = {}
        self._vision_mocks: dict[str, Callable] = {}

    def _default_model(self) -> str:
        env_key, default = _DEFAULT_MODELS.get(self.backend, _DEFAULT_MODELS["anthropic"])
        return os.getenv(env_key, default)

    # ---- text completion -------------------------------------------------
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
            lambda: self._text_call(prompt), retries=retries, timeout_s=60.0,
            empty_is_failure=True,
        )
        if not result.ok:
            return None
        return extract_json(result.value)

    def _text_call(self, prompt: str) -> str:
        if self.backend == "gemini":
            return self._gemini_call(prompt)
        return self._anthropic_call(prompt)

    # ---- vision completion ----------------------------------------------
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
            lambda: self._vision_call(prompt, images),
            retries=retries, timeout_s=180.0, empty_is_failure=True)
        return result.value if result.ok else None

    def _vision_call(self, prompt: str, images: list[bytes]) -> str:
        if self.backend == "gemini":
            return self._gemini_vision(prompt, images)
        return self._anthropic_vision(prompt, images)

    # ---- Gemini backend --------------------------------------------------
    def _gemini_client(self):
        from google import genai
        from google.genai import types
        # SDK-level timeout (milliseconds) so a hung call is actually interrupted;
        # call_with_resilience's timeout is post-hoc and cannot interrupt a blocking
        # network call. Gemini is the default provider and does many sequential
        # vision calls, so this matters.
        return genai.Client(api_key=_gemini_key(),
                            http_options=types.HttpOptions(timeout=120_000))

    def _gemini_models(self) -> list[str]:
        """Primary model first, then fallbacks (env GEMINI_FALLBACK_MODELS, default
        gemini-2.5-flash-lite). Lets a flaky/quota-limited primary (e.g. a 503 on
        gemini-3.5-flash) fall back instead of silently producing an all-MISSING draft."""
        fallbacks = os.getenv("GEMINI_FALLBACK_MODELS", "gemini-2.5-flash-lite")
        ordered, seen = [], set()
        for m in [self.model, *[s.strip() for s in fallbacks.split(",")]]:
            if m and m not in seen:
                seen.add(m)
                ordered.append(m)
        return ordered

    def _gemini_generate(self, contents, config=None) -> str:
        """Try the primary model, falling back to the next on a transient (503/429)
        error. A non-transient error (e.g. 400) is raised immediately."""
        client = self._gemini_client()
        last_exc: Optional[Exception] = None
        for model in self._gemini_models():
            try:
                resp = client.models.generate_content(model=model, contents=contents, config=config)
                return resp.text or ""
            except Exception as exc:  # noqa: BLE001 - decide retry vs raise below
                last_exc = exc
                if _is_transient_gemini_error(exc):
                    continue
                raise
        if last_exc is not None:
            raise last_exc
        return ""

    def _gemini_call(self, prompt: str) -> str:
        from google.genai import types
        return self._gemini_generate(
            prompt, config=types.GenerateContentConfig(response_mime_type="application/json"))

    def _gemini_vision(self, prompt: str, images: list[bytes]) -> str:
        from google.genai import types
        parts = [types.Part.from_bytes(data=img, mime_type="image/png") for img in images]
        parts.append(prompt)
        return self._gemini_generate(parts)

    # ---- Anthropic backend ----------------------------------------------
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
