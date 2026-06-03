# app/vision_ingest.py
"""Read scanned/handwritten PDFs by rendering each page to an image and having
Claude vision transcribe it. The transcription becomes the agent's source text;
the Part 1 verifier still proves every extracted field against it. The prompt
forbids inference and marks unreadable text [illegible] — it never invents values.
Transcriptions are cached on disk so a run is paid for once."""
from __future__ import annotations

import json
from pathlib import Path

from app.llm import LLMClient

_TRANSCRIBE_PROMPT = (
    "You are transcribing ONE scanned page of a patient's clinical record "
    "(it may be handwritten or a photographed printout). Output PLAIN TEXT only. "
    "Preserve every medical value, drug name, dose, route, frequency, date, vital "
    "sign and lab result EXACTLY as written. Mark anything you cannot read as "
    "[illegible]. Do NOT infer, summarise, correct, or add anything that is not "
    "visibly present on the page. If you can identify the form, put it on the first "
    "line as 'DOCUMENT TYPE: <name>'."
)


def render_pdf_to_images(pdf_path, dpi: int = 150, max_pages: int | None = None) -> list[bytes]:
    import fitz  # PyMuPDF
    doc = fitz.open(str(pdf_path))
    images: list[bytes] = []
    for i, page in enumerate(doc):
        if max_pages is not None and i >= max_pages:
            break
        pix = page.get_pixmap(dpi=dpi)
        images.append(pix.tobytes("png"))
    doc.close()
    return images


def transcribe_pdf(pdf_path, client: LLMClient, cache_path=None,
                   dpi: int = 150, max_pages: int | None = None) -> dict[str, str]:
    cache_path = Path(cache_path) if cache_path else None
    if cache_path and cache_path.exists():
        try:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass  # corrupt/truncated cache (e.g. killed mid-write) -> re-transcribe
    images = render_pdf_to_images(pdf_path, dpi=dpi, max_pages=max_pages)
    segments: dict[str, str] = {}
    for i, img in enumerate(images):
        text = client.complete_vision("transcribe", _TRANSCRIBE_PROMPT, [img])
        if text and text.strip():
            segments[f"page_{i + 1}"] = text.strip()
    # Only cache a non-empty result. Caching an empty transcription (e.g. when the
    # API was rate-limited and every page came back empty) would poison the cache
    # and prevent a later retry from ever succeeding; instead we leave no cache so
    # the caller falls back (markdown/pdfplumber) and a future run can retry.
    if cache_path and segments:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(segments, indent=2), encoding="utf-8")
    return segments
