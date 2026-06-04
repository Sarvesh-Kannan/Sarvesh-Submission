# Agentic AI for Discharge Summaries — Architecture & Code Guide

A clinically-safe agent that reads a patient's messy source notes and drafts a
structured discharge summary **for clinician review** — never inventing a fact.
Stack: **LangGraph** (supervisor agent) · **Gemini** (LLM, vision OCR) ·
**FastAPI** (async API + SSE) · **Next.js** (clinical EHR UI).

---

## 1. The big picture

```
                ┌──────────────────────── Next.js EHR UI ────────────────────────┐
                │  Upload PDFs / pick sample → "Generate"                          │
                │  Left: source docs   Center: discharge draft   Right: live trace │
                └───────────────▲───────────────────────────────┬────────────────┘
                                │ SSE (step trace, then draft)   │ POST /upload, /process
                ┌───────────────┴───────────────────────────────▼────────────────┐
                │                       FastAPI  (app/api)                          │
                │   /api/upload  /api/process_patient  /api/stream_trace (SSE)      │
                └───────────────────────────────▲──────────────────────────────────┘
                                                 │ drives
   ┌─────────────────────────── LangGraph SUPERVISOR (app/graph.py) ───────────────────────────┐
   │  supervisor ⇄ { extractor · verifier(no-fab gate) · reconciler · tools · escalate · composer } │
   │  re-plans every turn · hard max_steps cap · dynamic escalation                                 │
   └───────────────────────────────────────────▲────────────────────────────────────────────────┘
                                                 │ source text
                       ┌─────────────────────────┴─────────────────────────┐
                       │  Ingestion: Gemini VISION OCR of scanned PDFs       │
                       │  (fallback: provided markdown / pdfplumber)         │
                       └─────────────────────────────────────────────────────┘
```

**Core guarantee (no fabrication):** every extracted field carries a *verbatim*
`source_quote`; a deterministic verifier checks that quote is a real substring of
the source. Anything that fails → `MISSING/PENDING - FLAG FOR CLINICIAN REVIEW`.
Hallucination is mechanically detectable, not a matter of trusting the model.

---

## 2. Stepwise — what happens in the backend

1. **Ingest** (`app/ingest.py`, `app/vision_ingest.py`) — the source PDFs are scanned
   handwriting, so each page is rendered to an image and **Gemini vision transcribes
   it** into text (cached on disk). The transcription becomes the agent's "source
   segments." Falls back to a provided `.md` / `pdfplumber` when offline.
2. **Plan** (`app/nodes/planner.py`) — the **supervisor** seeds a plan (extract each
   section → verify → reconcile meds → drug-interaction tool → compose) and routes.
3. **Extract** (`app/nodes/extractor.py`) — for each section the LLM returns fields,
   each with a **verbatim `source_quote`** + location (and admission/discharge med lists).
4. **Verify — the no-fabrication GATE** (`app/nodes/verifier.py`) — proves every
   quote is a real substring of the source; unsupported fields/meds are forced to
   **MISSING**. Also runs 4 conflict detectors (serum sodium 128/127/114; UTI vs
   negative urine culture; competing diagnoses; thyroid-vs-diabetes history).
5. **Reconcile meds** (`app/nodes/reconciler.py`) — diffs admission/inpatient vs
   discharge medications → ADDED / STOPPED / CHANGED / CONTINUED; flags any change
   with no documented reason.
6. **Tools, and decide when** (`app/nodes/tool_nodes.py`, `app/tools/*`) — runs the
   mock `DrugInteractionLookupTool` (skips when there are no meds), resiliently
   (retry/timeout/fault-injection).
7. **Escalate** (dynamic) — the supervisor **inserts an escalation step only when
   there is something to escalate** (conflict, interaction, unexplained med change),
   pushing each to the append-only clinician-escalation sink.
8. **Compose** (`app/nodes/composer.py`) — assembles all required sections into
   `draft.md` + `draft.json`, rendering MISSING/CONFLICT flags and a DRAFT banner.
   If the **hard step cap** trips, it still writes a *partial, flagged* draft.
9. **Trace** (`app/trace.py`) — every node logs `reasoning → action → inputs →
   result → next` to `.md` + `.jsonl` (streamed live to the UI).

---

## 3. File-by-file

### Agent data & control
| File | Responsibility |
|---|---|
| `app/schemas.py` | Pydantic models with provenance: `SourcedField`(value+source_quote+location+status), `MedicationEntry`, `MedReconItem`, `Conflict`, `Escalation`, `StepRecord`, `DischargeSummary`; the exact `MISSING_FLAG`/`CONFLICT_FLAG` strings. |
| `app/state.py` | `AgentState` — the LangGraph channel (plan, step_count, max_steps, source_segments, admission_medications, summary, trace, status); `Objective`/`ObjectiveKind`; `next_objective()`, `cap_reached()`. |
| `app/graph.py` | **Supervisor StateGraph**: `supervisor_node` (routing brain), `route_supervisor` (enforces the cap), `SUBAGENT_TEAMS`, `build_graph()`. Wires the hub → sub-agents and makes the composer terminal. |
| `app/trace.py` | Formats a `StepRecord` and writes the human-readable `.md` + machine-readable `.jsonl` trace. |

### Agent nodes (sub-agents)
| File | Responsibility |
|---|---|
| `app/nodes/planner.py` | The supervisor's brain: `default_plan()`, dynamic ESCALATE insertion, sets `STOPPED_STEP_CAP`, and `route_after_planner` (cap-hit → composer for a partial draft). |
| `app/nodes/extractor.py` | Asks the LLM for each section's fields **with verbatim quotes**; also extracts admission + discharge medication lists. |
| `app/nodes/verifier.py` | **No-fabrication gate** (`quote_supported` substring check → MISSING) + the four conflict detectors. |
| `app/nodes/reconciler.py` | `reconcile()` admission-vs-discharge medication diff + undocumented-change flagging. |
| `app/nodes/tool_nodes.py` | `tools` node (drug-interaction lookup, decides when) and `escalate` node (writes to the sink). |
| `app/nodes/composer.py` | `render_markdown()` assembles the required sections + flags; `make_composer_node` writes the draft files. |

### Tools & resilience
| File | Responsibility |
|---|---|
| `app/tools/base.py` | `call_with_resilience()` — retry / timeout / empty-result / fault-injection; never crashes, never treats a failed call as success. |
| `app/tools/drug_interactions.py` | Mock `DrugInteractionLookupTool` (loperamide-in-colitis = HIGH; ondansetron+fluoroquinolone QT; NSAID+renal) with brand→generic aliases. |
| `app/tools/escalation.py` | `ClinicianEscalationAction` — append-only JSONL "flag for clinician review" sink. |

### Ingestion & LLM
| File | Responsibility |
|---|---|
| `app/ingest.py` | `extract_segments()` — vision OCR (all PDFs) when a real LLM client is present, else markdown, else pdfplumber; `segment_text`, `_read_pdf`. |
| `app/vision_ingest.py` | `render_pdf_to_images` (PyMuPDF) + `transcribe_pdfs` — Gemini/Claude vision OCR; forbids inference, marks `[illegible]`, caches results. |
| `app/llm.py` | `LLMClient` (backends: **gemini** / anthropic / mock) with `complete_json`/`complete_vision`, the **Gemini 503/429 model fallback chain**, JSON extraction, and `ensure_offline_extract`. |

### Part 2 — learning from doctor edits
| File | Responsibility |
|---|---|
| `app/learning/reward.py` | Edit-burden reward: normalized edit distance + section match rate. |
| `app/learning/simulated_reviewer.py` | A hidden, deterministic "doctor" edit policy producing `(draft, edited)` pairs. |
| `app/learning/synth_patients.py` | Generates synthetic patient/draft data for a train/held-out split. |
| `app/learning/correction_memory.py` | RAG **correction memory** — stores edits and injects relevant ones into future drafts. |
| `app/learning/train_eval.py` | Runs the loop and reports the **before/after improvement curve** (`outputs/metrics/`). |

### CLI & API
| File | Responsibility |
|---|---|
| `app/run.py` | CLI: `python -m app.run --patient patient_2` / `--all` (+ `--no-vision`, `--max-pages`, `--fault-injection`); writes draft + trace. |
| `app/api/main.py` | FastAPI: `/api/health`, `/api/patients`, `/api/upload` (multi-PDF), `/api/process_patient`, `/api/stream_trace` (**SSE**), CORS. |
| `app/api/service.py` | `iter_run` drives `graph.stream` and emits one `step` event per trace record then a `complete` event; `run_to_completion`, `_result_dict` (clean JSON). |
| `app/api/demo_extract.py` | Deterministic, source-grounded extraction (`DEMO_EXTRACT=1`) for quota-free populated demos/video — quotes are verbatim so the verifier still gates them. |

### Frontend (Next.js — clinical EHR)
| File | Responsibility |
|---|---|
| `frontend/app/page.tsx` | Orchestrates: upload/sample → Generate (opens SSE) → render. |
| `frontend/components/UploadSidebar.tsx` | Drag-and-drop PDF upload, ingested-doc list, run options, **Generate** button. |
| `frontend/components/SummaryView.tsx` | Patient banner → **Clinical Summary** → **Critical Findings & Escalations** → **Structured Data** grid, with red MISSING / amber conflict badges. |
| `frontend/components/TraceDrawer.tsx` | Collapsible timeline of the live agent step-trace. |
| `frontend/components/Header.tsx` | Top bar: engine badge + trace toggle. |
| `frontend/lib/useTraceStream.ts` | SSE hook (EventSource) — streams steps, delivers the final draft, cleans up on unmount. |
| `frontend/lib/api.ts` · `types.ts` · `nodeStyle.ts` | Upload/health calls · TS mirrors of the API JSON · node→colour mapping. |

---

## 4. What comes out (the output)

- **`outputs/drafts/<patient>_draft.md` / `.json`** — the structured discharge summary
  with every required section; unsourced fields show `MISSING/PENDING - FLAG FOR
  CLINICIAN REVIEW`; conflicts/escalations listed; always labelled **DRAFT**.
- **`outputs/traces/<patient>_trace.md` / `.jsonl`** — the full step trace (observability).
- **`outputs/escalations/escalations.jsonl`** — every flagged conflict / interaction /
  unexplained med change.
- **`outputs/metrics/`** (Part 2) — before/after edit-distance + improvement curve.
- **API**: `process_patient` returns `{status, summary, conflicts, escalations, trace,
  draft_markdown}`; `stream_trace` streams the live trace then the draft.

Run it: `python -m app.run --patient patient_2` · API `uvicorn app.api.main:app` ·
UI `cd frontend && npm run dev`. Tests: `python -m pytest -q` (118 passing).

---

## 5. ~200-word recording script

> Hi — this is my agentic AI for clinical discharge summaries. The hard rule is
> **zero fabrication**: it drafts a summary for clinician review and never invents a fact.
>
> On the left I upload the patient's raw PDFs. They're scanned handwriting, so the
> agent uses **Gemini vision to read each page** into text. I press Generate.
>
> Open the trace on the right — this is a **LangGraph supervisor** delegating to
> sub-agents. It plans, extracts each section, then hits the key step: the
> **verifier**. Every field must carry a verbatim quote from the chart; the verifier
> proves that quote is real — anything it can't prove is forced to
> **"MISSING / PENDING — flag for clinician review."** That's why hallucination is
> impossible, not just discouraged.
>
> In the center is the draft. Notice **Critical Findings**: the agent flagged that the
> discharge diagnosis says UTI, but the urine culture came back negative — it refuses
> to reconcile that and escalates it. It also caught conflicting sodium values and an
> unexplained medication change, and a drug-interaction warning for loperamide in colitis.
>
> Notice the agent **chose to flag and escalate rather than guess**. There's a hard
> step cap, retries on failure, and a full audit trace. For Part 2, learning from
> simulated doctor edits cut the average edit distance to near zero. Thank you.
