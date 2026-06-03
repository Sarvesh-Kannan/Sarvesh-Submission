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


def transcribe_pdfs(pdf_paths, client: LLMClient, cache_path=None,
                    dpi: int = 150, max_pages: int | None = None) -> dict[str, str]:
    """Transcribe one OR MORE PDFs (e.g. several uploaded documents) into a single
    labelled-segments dict. `max_pages` caps the TOTAL pages across all files."""
    cache_path = Path(cache_path) if cache_path else None
    if cache_path and cache_path.exists():
        try:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass  # corrupt/truncated cache (e.g. killed mid-write) -> re-transcribe
    segments: dict[str, str] = {}
    remaining = max_pages
    for pdf_path in pdf_paths:
        if remaining is not None and remaining <= 0:
            break
        pdf_path = Path(pdf_path)
        images = render_pdf_to_images(pdf_path, dpi=dpi, max_pages=remaining)
        for i, img in enumerate(images):
            text = client.complete_vision("transcribe", _TRANSCRIBE_PROMPT, [img])
            if text and text.strip():
                # Label segments with the file stem so multi-document uploads stay
                # attributable (the verifier cites these locations).
                segments[f"{pdf_path.stem}_p{i + 1}"] = text.strip()
            if remaining is not None:
                remaining -= 1
    # Only cache a non-empty result. Caching an empty transcription (e.g. when the
    # API was rate-limited and every page came back empty) would poison the cache
    # and prevent a later retry from ever succeeding; instead we leave no cache so
    # the caller falls back (markdown/pdfplumber) and a future run can retry.
    if cache_path and segments:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(segments, indent=2), encoding="utf-8")
    return segments


def transcribe_pdf(pdf_path, client: LLMClient, cache_path=None,
                   dpi: int = 150, max_pages: int | None = None) -> dict[str, str]:
    """Single-PDF convenience wrapper around `transcribe_pdfs`."""
    return transcribe_pdfs([pdf_path], client, cache_path=cache_path,
                           dpi=dpi, max_pages=max_pages)
