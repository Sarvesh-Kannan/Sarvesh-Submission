# app/ingest.py
"""Read a patient's source folder into labeled text segments. Prefers a provided
`.md` extraction; falls back to pdfplumber on `source.pdf`. If PDF text is too
short (scanned/garbled), we keep whatever we got and let downstream nodes mark
fields MISSING rather than inventing content."""
from __future__ import annotations

import re
from pathlib import Path

_HEADER_RE = re.compile(r"^#{1,6}\s*(.+?)\s*$", re.MULTILINE)
_MIN_PDF_CHARS = 200


def segment_text(text: str) -> dict[str, str]:
    """Split markdown-ish text into {header: body} segments."""
    matches = list(_HEADER_RE.finditer(text))
    if not matches:
        return {"document": text.strip()} if text.strip() else {}
    segments: dict[str, str] = {}
    for i, m in enumerate(matches):
        header = m.group(1).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        if body:
            # de-duplicate repeated headers by suffixing
            key = header
            n = 2
            while key in segments:
                key = f"{header} ({n})"
                n += 1
            segments[key] = body
    return segments


def _read_pdf(pdf_path: Path) -> str:
    try:
        import pdfplumber
    except ImportError:
        return ""
    text_parts: list[str] = []
    try:
        with pdfplumber.open(str(pdf_path)) as pdf:
            for page in pdf.pages:
                text_parts.append(page.extract_text() or "")
    except Exception:
        return ""
    return "\n".join(text_parts)


def _vision_available(client) -> bool:
    """True for real multimodal backends (Gemini or Anthropic), which can read
    scanned/handwritten pages. The offline mock backend uses the text fallback."""
    return client is not None and getattr(client, "backend", None) in ("gemini", "anthropic")


def extract_segments(patient_dir, client=None, use_vision: bool = True,
                     cache_path=None, max_pages=None) -> dict[str, str]:
    """Return labeled segments for a patient folder, or {} if nothing readable."""
    patient_dir = Path(patient_dir)
    # Read ALL PDFs in the folder (a patient/upload may have several documents).
    pdfs = sorted(patient_dir.glob("*.pdf"))
    if use_vision and _vision_available(client) and pdfs:
        from app.vision_ingest import transcribe_pdfs
        # Cache key depends on page cap so a capped run and a full run don't collide.
        suffix = f"_p{max_pages}" if max_pages is not None else ""
        cache = cache_path or (patient_dir / f"_vision_cache{suffix}.json")
        segs = transcribe_pdfs(pdfs, client, cache_path=cache, max_pages=max_pages)
        if segs:
            return segs
    md = patient_dir / "source_notes.md"
    if md.exists():
        return segment_text(md.read_text(encoding="utf-8"))
    if pdfs:
        # Read ALL PDFs (not just the first) so a multi-document upload isn't dropped.
        combined = "\n\n".join(t for t in (_read_pdf(p) for p in pdfs) if t.strip())
        if len(combined) >= _MIN_PDF_CHARS:
            return segment_text(combined)
    return {}
