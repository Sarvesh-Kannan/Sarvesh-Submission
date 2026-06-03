# app/api/main.py
"""FastAPI layer exposing the LangGraph supervisor.

Endpoints
  GET  /api/health           backend/model status
  GET  /api/patients         available patient folders
  POST /api/process_patient  run the agent to completion, return the full result
  GET  /api/stream_trace     CRITICAL: Server-Sent Events streaming the live step
                             trace (reasoning -> action -> result) as each sub-agent
                             executes, ending with a `complete` event carrying the
                             draft. This is the observability the assignment requires.

Run:  uvicorn app.api.main:app --reload --port 8000
CORS is open to the Next.js dev server (localhost:3000)."""
from __future__ import annotations

import asyncio
import json
import shutil
import threading
import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api import service
from app.llm import LLMClient

app = FastAPI(title="Discharge Summary Agent API", version="1.0")

# Allow the Next.js dev server (and common local hosts) to call us.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000", "http://127.0.0.1:3000",
        "http://localhost:3001", "http://127.0.0.1:3001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_llm_client() -> LLMClient:
    """Per-request LLM client. Auto-selects gemini/anthropic/mock from env.
    Overridable in tests via app.dependency_overrides."""
    return LLMClient()


class ProcessRequest(BaseModel):
    patient_id: str
    use_vision: bool = False   # default off: fast text extraction for snappy demos
    max_pages: Optional[int] = None
    max_steps: int = 15


@app.get("/api/health")
def health(client: LLMClient = Depends(get_llm_client)):
    return {"status": "ok", "backend": client.backend, "model": client.model}


@app.get("/api/patients")
def patients():
    return {"patients": service.list_patients()}


@app.post("/api/upload")
async def upload(files: List[UploadFile] = File(...)):
    """Accept one or more uploaded PDFs, store them as a new patient folder, and
    return its id. The agent then reads them (vision) via /api/stream_trace."""
    patient_id = f"upload-{uuid.uuid4().hex[:8]}"
    patient_dir = service.DATA_DIR / patient_id
    patient_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    for f in files:
        name = Path(f.filename or "document.pdf").name
        if not name.lower().endswith(".pdf"):
            continue
        # de-duplicate names so two files called the same thing don't overwrite
        unique, n = name, 2
        while unique in saved:
            unique = f"{name[:-4]}_{n}.pdf"
            n += 1
        try:
            with (patient_dir / unique).open("wb") as out:
                shutil.copyfileobj(f.file, out)
        finally:
            f.file.close()
        saved.append(unique)
    if not saved:
        shutil.rmtree(patient_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail="no PDF files in the upload")
    return {"patient_id": patient_id, "files": saved}


@app.post("/api/process_patient")
def process_patient(req: ProcessRequest, client: LLMClient = Depends(get_llm_client)):
    if req.patient_id not in service.list_patients():
        raise HTTPException(status_code=404, detail=f"unknown patient '{req.patient_id}'")
    return service.run_to_completion(
        req.patient_id, client, no_vision=not req.use_vision,
        max_pages=req.max_pages, max_steps=req.max_steps)


@app.get("/api/stream_trace")
async def stream_trace(
    patient_id: str = Query(...),
    use_vision: bool = False,
    max_pages: Optional[int] = None,
    max_steps: int = 15,
    client: LLMClient = Depends(get_llm_client),
):
    """SSE: stream each trace step live, then a final `complete` event with the draft.

    The agent run is synchronous/blocking (LangGraph + LLM network calls), so we run
    it in a worker thread and bridge events to the async response via a thread-safe
    queue — the event loop never blocks on a slow Gemini call."""
    if patient_id not in service.list_patients():
        raise HTTPException(status_code=404, detail=f"unknown patient '{patient_id}'")

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    _DONE = object()

    def produce():
        try:
            for event in service.iter_run(
                patient_id, client, no_vision=not use_vision,
                max_pages=max_pages, max_steps=max_steps):
                loop.call_soon_threadsafe(queue.put_nowait, event)
        except Exception as exc:  # surface as an error event, never a silent hang
            loop.call_soon_threadsafe(
                queue.put_nowait, {"type": "error", "message": f"{type(exc).__name__}: {exc}"})
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, _DONE)

    threading.Thread(target=produce, daemon=True).start()

    async def event_stream():
        # Tell the client which backend/model is running, immediately.
        yield f"data: {json.dumps({'type': 'start', 'patient_id': patient_id, 'backend': client.backend, 'model': client.model})}\n\n"
        while True:
            event = await queue.get()
            if event is _DONE:
                break
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(
        event_stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive",
                 "X-Accel-Buffering": "no"})
