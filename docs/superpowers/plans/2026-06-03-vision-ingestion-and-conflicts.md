# Vision PDF Ingestion + Broader Conflict Detection — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development. TDD, checkbox steps.

**Goal:** Make the agent genuinely "read the PDFs itself" (assignment req #2) when the source is scanned handwriting, by adding a Claude-vision ingestion path; and broaden conflict detection (req #6) to catch the competing diagnoses and history disagreements present in the real patient_2 PDF.

**Why:** Empirically, `pdfplumber` extracts only ~70 characters from the 71-page patient_2 PDF (it is scanned images of handwriting + photographed lab reports — no text layer). The agent must transcribe these pages. Claude is multimodal, so we render each page to an image and have Claude vision transcribe it into text that the existing agent consumes unchanged. The markdown/pdfplumber path is kept as an offline fallback.

**Safety note:** Transcription becomes the "source text." The Part 1 no-fabrication verifier still checks every extracted field's quote against this transcription, so the guarantee holds. The transcription prompt forbids inference and marks unreadable text `[illegible]` — it never invents values.

**Tech Stack:** PyMuPDF (`pymupdf`) for page rendering (self-contained, no poppler), Anthropic vision via the existing `LLMClient`, pytest. New deps: `pymupdf`.

---

## Conventions
- Work on branch `feat/part2-learning-loop` (current) — these are follow-ups to the same body of work. Commit per task.
- Use `.venv/Scripts/python.exe` for all python/pytest.
- Reuse existing `call_with_resilience`, `segment_text`, flag constants.
- Real Anthropic vision calls need `ANTHROPIC_API_KEY`; ALL unit tests use a mock vision backend (no key, deterministic). Do NOT call the real API in tests.

## File Structure
| File | Change |
|---|---|
| `requirements.txt` | add `pymupdf>=1.24.0` |
| `app/llm.py` | add `register_vision_mock`, `has_vision_mock`, `complete_vision`, `_anthropic_vision` |
| `app/vision_ingest.py` | NEW: `render_pdf_to_images`, `transcribe_pdf` (with on-disk cache) |
| `app/ingest.py` | `extract_segments(patient_dir, client=None, use_vision=True, cache_path=None)` — vision first when an anthropic client is present, else markdown, else pdfplumber |
| `app/nodes/verifier.py` | add `_detect_diagnosis_conflict`, `_detect_history_conflict`; call both in `verifier_node` |
| `app/run.py` | pass `client` into `extract_segments`; add `--no-vision` and `--max-pages` flags |
| `tests/test_vision_ingest.py` | NEW |
| `tests/test_llm.py`, `tests/test_ingest.py`, `tests/nodes/test_verifier.py` | extend |

---

## Task 1: LLM vision method (Anthropic + mock)

**Files:** `app/llm.py`. Test: `tests/test_llm.py`.

- [ ] **Step 1: Failing test** (append to `tests/test_llm.py`):

```python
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
```

- [ ] **Step 2:** Run → FAIL.

- [ ] **Step 3: Edit `app/llm.py`** — add to `LLMClient.__init__`: `self._vision_mocks: dict[str, Callable] = {}`. Add methods:

```python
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
```

- [ ] **Step 4:** Run `tests/test_llm.py` → PASS. **Step 5: Commit** `feat(vision): LLMClient.complete_vision with Anthropic + mock backends`.

---

## Task 2: Vision PDF ingestion module

**Files:** `requirements.txt` (+`pymupdf>=1.24.0`, install it), `app/vision_ingest.py`. Test: `tests/test_vision_ingest.py`.

- [ ] **Step 1: Failing test** (`tests/test_vision_ingest.py`):

```python
import json
import app.vision_ingest as vi
from app.llm import LLMClient


def test_transcribe_pdf_builds_segments_and_caches(tmp_path, monkeypatch):
    # Avoid needing a real PDF/renderer: monkeypatch the renderer.
    monkeypatch.setattr(vi, "render_pdf_to_images", lambda p, dpi=150, max_pages=None: [b"i1", b"i2"])
    client = LLMClient(backend="mock")
    pages = {"n": 0}
    def handler(prompt, images):
        pages["n"] += 1
        return f"DOCUMENT TYPE: page\nvalue {pages['n']}"
    client.register_vision_mock("transcribe", handler)
    cache = tmp_path / "cache.json"
    segs = vi.transcribe_pdf(tmp_path / "x.pdf", client, cache_path=cache)
    assert len(segs) == 2
    assert any("value 1" in v for v in segs.values())
    assert cache.exists()
    # second call uses cache (handler not invoked again)
    before = pages["n"]
    segs2 = vi.transcribe_pdf(tmp_path / "x.pdf", client, cache_path=cache)
    assert pages["n"] == before        # served from cache
    assert segs2 == segs


def test_transcribe_skips_empty_pages(tmp_path, monkeypatch):
    monkeypatch.setattr(vi, "render_pdf_to_images", lambda p, dpi=150, max_pages=None: [b"a", b"b"])
    client = LLMClient(backend="mock")
    client.register_vision_mock("transcribe", lambda prompt, images: "   " if id(images) else "")
    segs = vi.transcribe_pdf(tmp_path / "x.pdf", client, cache_path=tmp_path / "c.json")
    assert segs == {}                  # blank transcriptions are dropped, never fabricated
```

- [ ] **Step 2:** Run → FAIL (module missing). Also `pip install pymupdf`.

- [ ] **Step 3: Write `app/vision_ingest.py`:**

```python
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
        return json.loads(cache_path.read_text(encoding="utf-8"))
    images = render_pdf_to_images(pdf_path, dpi=dpi, max_pages=max_pages)
    segments: dict[str, str] = {}
    for i, img in enumerate(images):
        text = client.complete_vision("transcribe", _TRANSCRIBE_PROMPT, [img])
        if text and text.strip():
            segments[f"page_{i + 1}"] = text.strip()
    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(segments, indent=2), encoding="utf-8")
    return segments
```

- [ ] **Step 4:** Run `tests/test_vision_ingest.py` → PASS. **Step 5: Commit** `feat(vision): render PDF pages and transcribe via Claude vision with caching`.

---

## Task 3: Wire vision into ingestion + CLI

**Files:** `app/ingest.py`, `app/run.py`. Test: `tests/test_ingest.py`.

- [ ] **Step 1: Failing test** (append to `tests/test_ingest.py`):

```python
import app.ingest as ingest
from app.llm import LLMClient


def test_extract_segments_prefers_vision_for_anthropic_client(tmp_path, monkeypatch):
    (tmp_path / "source.pdf").write_bytes(b"%PDF-1.4 fake")
    (tmp_path / "source_notes.md").write_text("## S\nfallback text\n", encoding="utf-8")
    monkeypatch.setattr(ingest, "_vision_available", lambda c: True)
    monkeypatch.setattr("app.vision_ingest.transcribe_pdf",
                        lambda pdf, client, cache_path=None, **k: {"page_1": "VISION sodium 127"})
    segs = ingest.extract_segments(tmp_path, client=LLMClient(backend="anthropic"))
    assert any("VISION" in v for v in segs.values())   # used vision, not the markdown


def test_extract_segments_falls_back_to_markdown_without_vision(tmp_path):
    (tmp_path / "source_notes.md").write_text("## S\nfallback text\n", encoding="utf-8")
    segs = ingest.extract_segments(tmp_path, client=None)
    assert any("fallback text" in v for v in segs.values())
```

- [ ] **Step 2:** Run → FAIL.

- [ ] **Step 3: Edit `app/ingest.py`** — add a helper and update `extract_segments`:

```python
def _vision_available(client) -> bool:
    return client is not None and getattr(client, "backend", None) == "anthropic"


def extract_segments(patient_dir, client=None, use_vision: bool = True,
                     cache_path=None) -> dict[str, str]:
    patient_dir = Path(patient_dir)
    pdf = patient_dir / "source.pdf"
    if use_vision and _vision_available(client) and pdf.exists():
        from app.vision_ingest import transcribe_pdf
        cache = cache_path or (patient_dir / "_vision_cache.json")
        segs = transcribe_pdf(pdf, client, cache_path=cache)
        if segs:
            return segs
    md = patient_dir / "source_notes.md"
    if md.exists():
        return segment_text(md.read_text(encoding="utf-8"))
    if pdf.exists():
        text = _read_pdf(pdf)
        if len(text) >= _MIN_PDF_CHARS:
            return segment_text(text)
    return {}
```

(Keep the existing `segment_text`, `_read_pdf`, `_MIN_PDF_CHARS` unchanged.)

- [ ] **Step 4: Edit `app/run.py`** — pass the client and flags into ingestion. In `run_patient`, change the segments line to:

```python
    segments = extract_segments(patient_dir, client=client,
                                use_vision=not no_vision)
```
Add `no_vision: bool = False` param to `run_patient`. In `main`, add:
```python
    ap.add_argument("--no-vision", action="store_true",
                    help="disable Claude-vision PDF reading (use markdown/pdfplumber)")
    ap.add_argument("--max-pages", type=int, default=None,
                    help="(reserved) cap pages sent to vision")
```
and thread `no_vision=args.no_vision` into the `run_patient` calls. (The `--max-pages` plumbing into `transcribe_pdf` is optional; wiring the flag is enough for now.)

Note: `run_patient` builds `client = client or LLMClient()` BEFORE the offline-mock safety net. Ensure `extract_segments` is called with that resolved `client` so vision triggers only when the resolved backend is `anthropic` (i.e. a key is present). The offline mock net (no key) keeps text extraction working via markdown fallback.

- [ ] **Step 5:** Run full suite → PASS (no regressions). **Step 6: Commit** `feat(vision): use Claude vision for PDF ingestion with offline fallback + CLI flags`.

---

## Task 4: Broader conflict detection (diagnoses + history)

**Files:** `app/nodes/verifier.py`. Test: `tests/nodes/test_verifier.py`.

- [ ] **Step 1: Failing tests** (append):

```python
def test_detects_competing_principal_diagnoses():
    st = AgentState(patient_id="p2", source_segments={
        "summary": "Diagnosis: ACUTE GASTROENTERITIS; URINARY TRACT INFECTION",
        "er": "Diagnosis: DKA",
        "ct": "Impression: acute pyelonephritis",
        "sero": "Widal: Salmonella typhi O positive"})
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    c = next(c for c in out.summary.conflicts if c.field == "principal_diagnosis_disagreement")
    labels = {s.value for s in c.sources}
    assert len(labels) >= 3        # gastroenteritis, DKA, pyelonephritis, enteric fever


def test_detects_history_thyroid_vs_diabetes_conflict():
    st = AgentState(patient_id="p2", source_segments={
        "summary": "Past History: Thyroid disorder on treatment.",
        "adm": "K/C/O Uncontrolled T2DM on medication."})
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    assert any(c.field == "history_disagreement" for c in out.summary.conflicts)


def test_no_diagnosis_conflict_when_single_diagnosis():
    st = AgentState(patient_id="p2", source_segments={"s": "Diagnosis: acute gastroenteritis"})
    st.plan = [Objective(kind=ObjectiveKind.VERIFY)]
    out = verifier_node(st)
    assert not any(c.field == "principal_diagnosis_disagreement" for c in out.summary.conflicts)
```

- [ ] **Step 2:** Run → FAIL.

- [ ] **Step 3: Edit `app/nodes/verifier.py`** — add detectors and call them in `verifier_node` (guard against duplicates by field name, like the sodium one):

```python
# Competing PRINCIPAL/acute diagnoses. Comorbidities (e.g. T2DM) are intentionally
# excluded; these are mutually-notable acute diagnoses that should be reconciled.
_DIAGNOSIS_TERMS = {
    "acute gastroenteritis": r"gastroenteritis",
    "urinary tract infection": r"urinary tract infection|\bUTI\b",
    "diabetic ketoacidosis": r"diabetic ketoacidosis|\bDKA\b",
    "acute pyelonephritis": r"pyelonephritis",
    "enteric fever (typhoid)": r"enteric fever|typhoid|salmonella typhi",
}

def _detect_diagnosis_conflict(segments: dict[str, str]):
    found = []
    seen = set()
    for label, pat in _DIAGNOSIS_TERMS.items():
        rx = re.compile(pat, re.IGNORECASE)
        for loc, text in segments.items():
            m = rx.search(text)
            if m and label not in seen:
                seen.add(label)
                found.append(ConflictSource(value=label, source_quote=m.group(0),
                                            location=loc))
                break
    if len(found) >= 2:
        return Conflict(field="principal_diagnosis_disagreement", sources=found,
                        note="Competing principal diagnoses across notes; reconcile, do not pick one.")
    return None

_THYROID_RE = re.compile(r"thyroid disorder|hypothyroid|hyperthyroid", re.IGNORECASE)
_DIABETES_RE = re.compile(r"\bT2DM\b|type 2 diabetes|diabetes mellitus|diabetic ketoacidosis|\bDKA\b", re.IGNORECASE)

def _detect_history_conflict(segments: dict[str, str]):
    th = di = None
    for loc, text in segments.items():
        if th is None and _THYROID_RE.search(text):
            th = ConflictSource(value="thyroid disorder", source_quote=_THYROID_RE.search(text).group(0), location=loc)
        if di is None and _DIABETES_RE.search(text):
            di = ConflictSource(value="diabetes / T2DM", source_quote=_DIABETES_RE.search(text).group(0), location=loc)
    if th and di:
        return Conflict(field="history_disagreement", sources=[th, di],
                        note="Documented chronic condition differs across notes (thyroid disorder vs diabetes); reconcile.")
    return None
```

In `verifier_node`, after the sodium and UTI detectors, add (mirroring the existing guard pattern):

```python
    for detector, field in ((_detect_diagnosis_conflict, "principal_diagnosis_disagreement"),
                            (_detect_history_conflict, "history_disagreement")):
        conflict = detector(state.source_segments)
        if conflict and not any(c.field == field for c in state.summary.conflicts):
            state.summary.conflicts.append(conflict)
            conflicts_found += 1
```

(`conflicts_found` already exists in `verifier_node`; ensure these increment it so the trace count stays accurate.)

- [ ] **Step 4:** Run `tests/nodes/test_verifier.py` + full suite → PASS. **Step 5: Commit** `feat: detect competing principal diagnoses + history disagreement conflicts`.

---

## Task 5: README + live-run docs + end-to-end mock check

**Files:** `README.md`. Test: existing suite.

- [ ] **Step 1: End-to-end mock check** — write/extend a test (or run a one-off) proving the whole pipeline works with a MOCK vision client end to end: register `transcribe` vision mock returning text containing `Sodium 128 ... Sodium 114 ... NO SIGNIFICANT BACTERIURIA ... URINARY TRACT INFECTION ... DKA ... pyelonephritis`, run `extract_segments` (anthropic-mock won't trigger vision; instead call `transcribe_pdf` directly with the mock and feed its output into the graph) and assert the draft surfaces multiple conflicts. Keep deterministic; no real API.

- [ ] **Step 2: Update `README.md`:**
  - Under "PDF ingestion": describe the **Claude-vision path** (render → transcribe → agent), why it's needed (scanned handwriting; pdfplumber yields ~70 chars on the real PDF), the on-disk transcription cache, and that the markdown/pdfplumber path remains as an offline fallback. State the safety framing: transcription is the source text and the verifier still proves every field against it; the prompt forbids inference and marks `[illegible]`.
  - Under "Conflicts": add the new detectors (competing principal diagnoses: gastroenteritis/UTI vs DKA vs pyelonephritis vs enteric fever; history disagreement: thyroid vs diabetes).
  - Add a **"Running on the real PDF (live)"** section:
    ```
    setx ANTHROPIC_API_KEY "sk-ant-..."   # or put it in .env
    python -m app.run --patient patient_2          # uses Claude vision to read the PDF
    # transcriptions cache to data/patients/patient_2/_vision_cache.json (delete to re-run)
    # offline / no key:
    python -m app.run --patient patient_2 --no-vision   # markdown/pdfplumber fallback
    ```
  - Update the Limitations: vision transcription can misread handwriting (mitigated by [illegible] + downstream verification); cost scales with page count (cache mitigates); conflict detectors are still pattern-specific.
  - Add `pymupdf` to any dependency notes.

- [ ] **Step 3:** Full suite green. **Step 4: Commit** `docs: document Claude-vision PDF ingestion and broadened conflict detection`.

---

## Self-Review (planning)
- Closes req #2 (genuine PDF reading via vision) while preserving offline runnability.
- Strengthens req #6 (diagnosis + history conflicts) for the real data.
- No-fabrication preserved: transcription forbids inference + marks illegible; verifier still gates every field against the transcription.
- All new behavior unit-tested with a deterministic mock vision backend; real API gated behind the key.
- Types/names consistent: `complete_vision`, `register_vision_mock`, `transcribe_pdf`, `render_pdf_to_images`, `_vision_available`, conflict fields `principal_diagnosis_disagreement` / `history_disagreement`.
